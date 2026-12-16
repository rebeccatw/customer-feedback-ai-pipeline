# agents.md

## Project Purpose
Build a small, reliable Python integration that receives customer feedback (from JSON files or Hugging Face), validates input, uses a single OpenAI API call to classify topic and sentiment plus summarize the text, validates the LLM output against strict contracts, delivers valid records to a configured destination client (mock API or Google Sheets), handles failures and duplicates, and saves execution evidence.

## Active Scope
- Validated feedback input (JSON file or Hugging Face dataset records).
- One LLM transformation (`topic`, `sentiment`, `summary`) via OpenAI.
- Destination delivery via configurable clients (`MockDestinationClient` and `GoogleSheetsDestinationClient`).
- Deterministic handling of IDs, timestamps, duplicate detection, rejection, and evidence logging.

## System Contracts
See `contracts.md` for full input, LLM, and output contracts, allowed enums, examples, and failure rules.

## Repository Map
- `README.md` — Project overview, setup, run instructions, and file map.
- `agents.md` — Instructions and guardrails for coding agents.
- `contracts.md` — Input, LLM, and output contracts.
- `src/hf_loader.py` — Loads and normalizes customer feedback records from the Hugging Face dataset.
- `src/input_validation.py` — Input schema and type validation.
- `src/llm_transform.py` — Single LLM call returning structured JSON.
- `src/output_validation.py` — LLM output validation and deterministic output assembly.
- `src/integration.py` — End-to-end orchestration, duplicate check, destination selection (mock or Google Sheets), delivery, and evidence logging.
- `examples/` — Sample valid/invalid inputs, LLM response, and output record.
- `tests/` — Automated tests for happy path and failure cases.
- `requirements.txt` — Python dependencies.
- `.env.example` — Required environment variable names (no secrets).
- `app.py` — Optional Streamlit customer service triage queue and simulation UI wrapping `run_integration(...)`.
- `evidence/` — Execution logs (`run_evidence.jsonl`) and processed ID registry (`processed_ids.json`).

## Commands to Run and Test
- Install dependencies: `pip install -r requirements.txt`
- Run happy path example (mock): `python -m src.integration --input examples/input_valid.json --destination mock`
- Run live example (Google Sheets): `python -m src.integration --from-hf --hf-limit 1 --hf-shuffle --destination sheets`
- Run test suite: `pytest`
- Run optional Streamlit UI: `python -m streamlit run app.py`

## Definition of Done
- Input, LLM, and output contracts documented in `contracts.md`.
- Happy path runs end-to-end and writes evidence.
- Handles at least 6 failure cases cleanly without sending invalid data:
  1. Missing required input field
  2. Invalid input field type/value
  3. LLM output is not valid JSON
  4. LLM output missing required field or invalid enum
  5. Destination API failure
  6. Duplicate `feedback_id`
- `README.md`, `agents.md`, `examples/`, and `tests/` are complete and up to date.

## Rules for Handling Secrets
- Never hardcode API keys, tokens, or service account credentials in source files, tests, examples, or docs.
- Read secrets and configuration strictly from environment variables (e.g., `os.getenv(...)`).
- Keep `.env` and local credential files/folders (such as `secrets/*.json`) gitignored, and document variable names only in `.env.example`.

## Rules for Changing Files
- Keep changes focused on the active scope and contracts.
- Do not change contract field names or allowed enums without updating `contracts.md` and `tests/` together.
- Do not modify unrelated files outside the repository.
- Keep `app.py` as a thin UI wrapper around `run_integration(...)`; never duplicate validation, LLM, or destination logic in the UI layer.

## Out of Scope
- Autonomous agents or multi-agent loops.
- MCP (Model Context Protocol).
- RAG / vector databases.
- Multi-tenant architecture or user authentication systems.
- Adding extra external systems before the core happy path and failure tests work.