import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Protocol, Set

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv
load_dotenv()

from src.hf_loader import load_hf_feedback_records
from src.input_validation import InputValidationError, validate_input
from src.llm_transform import LLMTransformError, transform_feedback
from src.output_validation import OutputValidationError, validate_and_build_output


SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class DuplicateRecordError(Exception):
    """Raised when a feedback_id has already been processed."""


class DestinationAPIError(Exception):
    """Raised when the destination API rejects or fails the request."""


class DestinationClient(Protocol):
    """Protocol for destination clients (mock or real external sinks)."""

    def send_feedback_report(self, record: Dict[str, Any]) -> Dict[str, Any]:
        ...


class MockDestinationClient:
    """Simulated destination reporting API client."""

    def __init__(self, api_key: str | None = None, fail_next: bool = False) -> None:
        self.api_key = api_key or os.getenv("DESTINATION_API_KEY", "mock_destination_token_123")
        self.fail_next = fail_next
        self.received_records: list[Dict[str, Any]] = []

    def send_feedback_report(self, record: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            raise DestinationAPIError("Missing DESTINATION_API_KEY (HTTP 401 Unauthorized).")

        if self.fail_next:
            raise DestinationAPIError("Destination API unavailable (HTTP 503 Service Unavailable).")

        stored_record = {
            **record,
            "destination_record_id": f"dest-{record['feedback_id']}",
            "status": "accepted",
        }
        self.received_records.append(stored_record)
        return {
            "http_status": 201,
            "status": "created",
            "record": stored_record,
        }


class GoogleSheetsDestinationClient:
    """Appends validated feedback records to a Google Sheet via Service Account."""

    def __init__(
        self,
        credentials_file: str | Path | None = None,
        spreadsheet_id: str | None = None,
        worksheet_name: str | None = None,
    ) -> None:
        raw_creds = credentials_file or os.getenv("GOOGLE_SHEETS_CREDENTIALS_FILE")
        self.spreadsheet_id = (spreadsheet_id or os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "")).strip()
        self.worksheet_name = (
            worksheet_name or os.getenv("GOOGLE_SHEETS_WORKSHEET_NAME", "Tabellenblatt1")
        ).strip()

        if not raw_creds:
            raise DestinationAPIError("Missing GOOGLE_SHEETS_CREDENTIALS_FILE.")
        if not self.spreadsheet_id:
            raise DestinationAPIError("Missing GOOGLE_SHEETS_SPREADSHEET_ID.")

        creds_path = Path(raw_creds)
        if not creds_path.is_file():
            raise DestinationAPIError(f"Credentials file not found: {creds_path}")

        try:
            credentials = service_account.Credentials.from_service_account_file(
                str(creds_path),
                scopes=SHEETS_SCOPES,
            )
            self._service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
            self._values_api = self._service.spreadsheets().values()
        except Exception as exc:
            raise DestinationAPIError(f"Failed to initialize Google Sheets client: {exc}") from exc

        self._header_ensured = False

    @staticmethod
    def _serialize_cell(value: Any) -> Any:
        if value is None:
            return ""
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value

    def _quote_sheet_range(self, a1_range: str) -> str:
        escaped_name = self.worksheet_name.replace("'", "''")
        return f"'{escaped_name}'!{a1_range}"

    def _ensure_header(self, columns: List[str]) -> None:
        if self._header_ensured:
            return

        read_range = self._quote_sheet_range("A1:Z1")
        try:
            existing = self._values_api.get(
                spreadsheetId=self.spreadsheet_id,
                range=read_range,
            ).execute()
            first_row = existing.get("values", [])
            if not first_row:
                self._values_api.update(
                    spreadsheetId=self.spreadsheet_id,
                    range=self._quote_sheet_range("A1"),
                    valueInputOption="USER_ENTERED",
                    body={"values": [columns]},
                ).execute()
            self._header_ensured = True
        except HttpError as exc:
            raise DestinationAPIError(
                f"Google Sheets API error while checking/writing header: {exc}"
            ) from exc
        except Exception as exc:
            raise DestinationAPIError(f"Unexpected error preparing Google Sheet header: {exc}") from exc

    def send_feedback_report(self, record: Dict[str, Any]) -> Dict[str, Any]:
        feedback_id = record.get("feedback_id", "unknown")
        delivered_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        row_payload: Dict[str, Any] = {
            "delivered_at_utc": delivered_at,
            "destination_record_id": f"sheets-{feedback_id}",
            **record,
        }
        columns = list(row_payload.keys())
        row_values = [self._serialize_cell(row_payload[col]) for col in columns]

        self._ensure_header(columns)

        try:
            append_response = self._values_api.append(
                spreadsheetId=self.spreadsheet_id,
                range=self._quote_sheet_range("A:Z"),
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [row_values]},
            ).execute()
        except HttpError as exc:
            raise DestinationAPIError(f"Google Sheets append failed: {exc}") from exc
        except Exception as exc:
            raise DestinationAPIError(f"Unexpected Google Sheets error: {exc}") from exc

        updated_range = append_response.get("updates", {}).get("updatedRange")
        return {
            "http_status": 200,
            "status": "appended",
            "destination": "google_sheets",
            "spreadsheet_id": self.spreadsheet_id,
            "updated_range": updated_range,
            "destination_record_id": row_payload["destination_record_id"],
        }


def build_destination_client(provider: str | None = None) -> DestinationClient:
    """Select destination client via explicit provider, DESTINATION_PROVIDER, or env fallback."""
    chosen = (provider or os.getenv("DESTINATION_PROVIDER") or "").strip().lower()
    if not chosen:
        chosen = "sheets" if os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID") else "mock"

    if chosen in {"sheets", "google_sheets", "gsheets"}:
        return GoogleSheetsDestinationClient()
    if chosen in {"mock", "dry_run"}:
        return MockDestinationClient()

    raise ValueError(f"Unsupported destination provider '{chosen}'. Use 'mock' or 'sheets'.")


def _load_processed_ids(ids_path: Path) -> Set[str]:
    if not ids_path.exists():
        return set()
    data = json.loads(ids_path.read_text(encoding="utf-8"))
    return set(data.get("processed_ids", []))


def _save_processed_ids(ids_path: Path, processed_ids: Set[str]) -> None:
    ids_path.parent.mkdir(parents=True, exist_ok=True)
    ids_path.write_text(
        json.dumps({"processed_ids": sorted(processed_ids)}, indent=2),
        encoding="utf-8",
    )


def _append_evidence(evidence_path: Path, entry: Dict[str, Any]) -> None:
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    with evidence_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def run_integration(
    raw_input: Any,
    destination_client: DestinationClient | None = None,
    evidence_dir: Path | str = "evidence",
    llm_client: Any = None,
    llm_model: str | None = None,
    response_format_override: Dict[str, Any] | None = None,
    destination_provider: str | None = None,
) -> Dict[str, Any]:
    """Execute the full validation -> LLM transform -> output validation -> destination pipeline."""
    ev_dir = Path(evidence_dir)
    ids_path = ev_dir / "processed_ids.json"
    evidence_path = ev_dir / "run_evidence.jsonl"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    feedback_id = raw_input.get("feedback_id") if isinstance(raw_input, dict) else None
    raw_llm_output: str | None = None

    def record_failure(stage: str, error_type: str, message: str) -> Dict[str, Any]:
        evidence_entry = {
            "timestamp": now_iso,
            "status": "failed",
            "stage": stage,
            "error_type": error_type,
            "error_message": message,
            "feedback_id": feedback_id,
            "input_payload": raw_input,
            "raw_llm_output": raw_llm_output,
        }
        _append_evidence(evidence_path, evidence_entry)
        return {"ok": False, "error_type": error_type, "message": message}

    # Resolve destination client cleanly (surfaces config errors as DestinationAPIError)
    try:
        dest_client = destination_client or build_destination_client(destination_provider)
    except (DestinationAPIError, ValueError) as exc:
        return record_failure("destination_api", "DestinationAPIError", str(exc))

    # 1. Input validation
    try:
        validated_input = validate_input(raw_input)
        feedback_id = validated_input["feedback_id"]
    except InputValidationError as exc:
        return record_failure("input_validation", "InputValidationError", str(exc))

    # 2. Duplicate check
    processed_ids = _load_processed_ids(ids_path)
    if feedback_id in processed_ids:
        msg = f"Duplicate feedback_id '{feedback_id}' detected; skipping destination delivery."
        return record_failure("duplicate_check", "DuplicateRecordError", msg)

    # 3. LLM transformation
    try:
        raw_llm_output = transform_feedback(
            validated_input=validated_input,
            client=llm_client,
            model=llm_model,
            response_format_override=response_format_override,
        )
    except LLMTransformError as exc:
        return record_failure("llm_transform", "LLMTransformError", str(exc))

    # 4. Output validation & deterministic output build
    try:
        output_record = validate_and_build_output(
            raw_llm_output=raw_llm_output,
            validated_input=validated_input,
        )
    except OutputValidationError as exc:
        return record_failure("output_validation", "OutputValidationError", str(exc))

    # 5. Send to destination API
    try:
        dest_response = dest_client.send_feedback_report(output_record)
    except DestinationAPIError as exc:
        return record_failure("destination_api", "DestinationAPIError", str(exc))

    # 6. Persist duplicate marker & success evidence
    processed_ids.add(feedback_id)
    _save_processed_ids(ids_path, processed_ids)

    success_evidence = {
        "timestamp": now_iso,
        "status": "success",
        "feedback_id": feedback_id,
        "input_payload": validated_input,
        "raw_llm_output": raw_llm_output,
        "output_record": output_record,
        "destination_response": dest_response,
    }
    _append_evidence(evidence_path, success_evidence)

    return {
        "ok": True,
        "output_record": output_record,
        "destination_response": dest_response,
    }


def run_hf_batch(
    limit: int | None = 5,
    split: str = "train",
    shuffle: bool = False,
    seed: int | None = None,
    destination_client: DestinationClient | None = None,
    evidence_dir: Path | str = "evidence",
    llm_client: Any = None,
    llm_model: str | None = None,
    destination_provider: str | None = None,
) -> List[Dict[str, Any]]:
    """Fetch records from Hugging Face and run each through run_integration."""
    records = load_hf_feedback_records(
        split=split,
        limit=limit,
        shuffle=shuffle,
        seed=seed,
    )
    resolved_client = destination_client or build_destination_client(destination_provider)
    return [
        run_integration(
            raw_input=record,
            destination_client=resolved_client,
            evidence_dir=evidence_dir,
            llm_client=llm_client,
            llm_model=llm_model,
        )
        for record in records
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run customer feedback integration.")
    parser.add_argument("--input", help="Path to input JSON file.")
    parser.add_argument(
        "--destination",
        choices=["mock", "sheets"],
        default=None,
        help="Destination backend ('mock' or 'sheets'). Overrides DESTINATION_PROVIDER.",
    )
    parser.add_argument(
        "--from-hf",
        action="store_true",
        help="Load telecom feedback records from Hugging Face.",
    )
    parser.add_argument(
        "--hf-limit",
        type=int,
        default=5,
        help="Maximum number of Hugging Face records to process.",
    )
    parser.add_argument(
        "--hf-split",
        type=str,
        default="train",
        help="Dataset split to load from Hugging Face.",
    )
    parser.add_argument(
        "--hf-shuffle",
        action="store_true",
        help="Shuffle Hugging Face records before applying --hf-limit.",
    )
    parser.add_argument(
        "--hf-seed",
        type=int,
        default=None,
        help="Optional random seed used when --hf-shuffle is enabled.",
    )

    args = parser.parse_args()

    if args.from_hf:
        results = run_hf_batch(
            limit=args.hf_limit,
            split=args.hf_split,
            shuffle=args.hf_shuffle,
            seed=args.hf_seed,
            destination_provider=args.destination,
        )
        print(json.dumps(results, indent=2, ensure_ascii=False))
        if not results or not all(item.get("ok") for item in results):
            raise SystemExit(1)
        return

    if not args.input:
        parser.error("Provide either --input or --from-hf.")

    input_path = Path(args.input)
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    result = run_integration(payload, destination_provider=args.destination)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()