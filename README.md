# Customer Feedback AI Pipeline

A compact, contract-driven AI integration pipeline that validates customer feedback (from local JSON files or Hugging Face), classifies and summarizes it with **OpenAI (`gpt-4o-mini`)**, enforces strict output contracts and duplicate protection, and delivers structured records to **Google Sheets** (or a mock destination) with full evidence logging.

## Quick Start

1. **Install dependencies & configure `.env`:**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```
   (Fill in `OPENAI_API_KEY` and, if using Google Sheets, `GOOGLE_SHEETS_CREDENTIALS_FILE` and `GOOGLE_SHEETS_SPREADSHEET_ID`.)

2. **Run a sample record (mock or Google Sheets):**
   ```bash
   python -m src.integration --input examples/input_valid.json --destination mock
   ```

3. **Run the automated test suite:**
   ```bash
   pytest -v
   ```

4. **Launch the optional Streamlit Triage UI:**
   ```bash
   python -m streamlit run app.py
   ```

## Architecture & Flow

1. **Input Validation (`src/input_validation.py`)**: Validates required fields, data types, and allowed values before any API call is made.
2. **Duplicate Check (`src/integration.py`)**: Checks `feedback_id` against `evidence/processed_ids.json` and blocks records that have already been processed.
3. **LLM Transformation (`src/llm_transform.py`)**: Calls OpenAI with Structured Outputs (`json_schema`) to generate `topic`, `sentiment`, and `summary`.
4. **Output Validation (`src/output_validation.py`)**: Validates JSON, required fields, and enum values, then deterministically builds the output record.
5. **Destination Delivery (`src/integration.py`)**: Sends validated records to `MockDestinationClient` or `GoogleSheetsDestinationClient` (selectable via `--destination` or `DESTINATION_PROVIDER`), including error and failure handling.
6. **Evidence Logging (`evidence/`)**: Stores processed IDs in `evidence/processed_ids.json` and logs every run (success or failure) in `evidence/run_evidence.jsonl`.

## Project Structure

- `src/hf_loader.py` – Hugging Face dataset loading and record normalization
- `src/input_validation.py` – Input contract validation
- `src/llm_transform.py` – OpenAI integration using `json_schema`
- `src/output_validation.py` – Output contract validation and output record construction
- `src/integration.py` – End-to-end pipeline, destination client selection (mock or Google Sheets), duplicate handling, and evidence logging
- `tests/test_integration.py` – Automated test suite (happy path + failure cases)
- `examples/` – Sample payloads for valid input, invalid input, LLM response, and output record
- `contracts.md` & `agents.md` – Contract and workflow documentation

## Data Source & License

- **Dataset:** [`akshayjambhulkar/customer-support-telecom-alpaca`](https://huggingface.co/datasets/akshayjambhulkar/customer-support-telecom-alpaca) on Hugging Face
- **License:** Not specified by the dataset author on Hugging Face (no license tag or `LICENSE` file in the repository; used strictly for local educational/testing purposes).
- **Usage in Pipeline:** Sampled and normalized via `src/hf_loader.py` when running with `--from-hf`.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Configure environment variables (see `.env.example` and keep `.env` / `secrets/` out of Git):
   ```env
   OPENAI_API_KEY=your_api_key
   OPENAI_MODEL=gpt-4o-mini
   DESTINATION_PROVIDER=mock
   GOOGLE_SHEETS_CREDENTIALS_FILE=secrets/your-service-account.json
   GOOGLE_SHEETS_SPREADSHEET_ID=your_spreadsheet_id
   GOOGLE_SHEETS_WORKSHEET_NAME=Tabellenblatt1
   ```

## Running Tests
```bash
pytest
```

## Live Execution
```bash
python -m src.integration --input examples/input_valid.json --destination mock
```
Or send records from Hugging Face directly to Google Sheets:
```bash
python -m src.integration --from-hf --hf-limit 1 --hf-shuffle --destination sheets
```
After running, artifacts are written to `evidence/processed_ids.json` and `evidence/run_evidence.jsonl`.

## Optional Streamlit Demo UI

A lightweight local UI (`app.py`) wraps `run_integration(...)` for interactive demos with `mock` or `sheets` destinations and displays recent entries from `evidence/run_evidence.jsonl`.

```bash
python -m streamlit run app.py
```
This UI does not alter the core pipeline contracts, validation rules, or destination logic.