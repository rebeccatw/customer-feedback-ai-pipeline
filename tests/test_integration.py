import json
from pathlib import Path
from types import SimpleNamespace

from src.integration import MockDestinationClient, run_integration


def _fake_llm_client(content: str):
    """Create a minimal mock OpenAI client returning a fixed message content string."""
    message = SimpleNamespace(content=content)
    choice = SimpleNamespace(message=message)
    completion = SimpleNamespace(choices=[choice])
    completions_api = SimpleNamespace(create=lambda **kwargs: completion)
    chat_api = SimpleNamespace(completions=completions_api)
    return SimpleNamespace(chat=chat_api)


def test_happy_path_and_duplicate_rejection(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token")
    valid_input = {
        "feedback_id": "FB-1001",
        "source": "huggingface",
        "text": "Mobile internet connection has been down since this morning.",
        "rating": 2,
    }
    fake_llm = _fake_llm_client(
        json.dumps(
            {
                "topic": "network_outage",
                "sentiment": "negative",
                "summary": "Mobile internet connection has been down since this morning.",
            }
        )
    )

    first_run = run_integration(
        raw_input=valid_input,
        destination_client=dest,
        evidence_dir=tmp_path,
        llm_client=fake_llm,
    )
    assert first_run["ok"] is True
    assert len(dest.received_records) == 1
    assert dest.received_records[0]["feedback_id"] == "FB-1001"
    assert dest.received_records[0]["source"] == "huggingface"
    assert dest.received_records[0]["topic"] == "network_outage"

    # Failure case 6: Duplicate feedback_id
    second_run = run_integration(
        raw_input=valid_input,
        destination_client=dest,
        evidence_dir=tmp_path,
        llm_client=fake_llm,
    )
    assert second_run["ok"] is False
    assert second_run["error_type"] == "DuplicateRecordError"
    assert len(dest.received_records) == 1


def test_missing_required_input_field(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token")
    missing_text = {"feedback_id": "FB-1003", "source": "huggingface"}

    res = run_integration(
        raw_input=missing_text,
        destination_client=dest,
        evidence_dir=tmp_path,
    )
    assert res["ok"] is False
    assert res["error_type"] == "InputValidationError"
    assert len(dest.received_records) == 0


def test_invalid_input_type(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token")
    bad_rating = {
        "feedback_id": "FB-1004",
        "source": "huggingface",
        "text": "Roaming data worked smoothly during my trip abroad.",
        "rating": "bad",
    }

    res = run_integration(
        raw_input=bad_rating,
        destination_client=dest,
        evidence_dir=tmp_path,
    )
    assert res["ok"] is False
    assert res["error_type"] == "InputValidationError"
    assert len(dest.received_records) == 0


def test_llm_invalid_json(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token")
    valid_input = {
        "feedback_id": "FB-1005",
        "source": "huggingface",
        "text": "My monthly bill includes an unexpected extra charge.",
    }
    fake_llm = _fake_llm_client("not valid json {{{")

    res = run_integration(
        raw_input=valid_input,
        destination_client=dest,
        evidence_dir=tmp_path,
        llm_client=fake_llm,
    )
    assert res["ok"] is False
    assert res["error_type"] == "OutputValidationError"
    assert len(dest.received_records) == 0


def test_llm_missing_field_or_invalid_enum(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token")
    valid_input = {
        "feedback_id": "FB-1006",
        "source": "huggingface",
        "text": "I would like to cancel my mobile contract next month.",
    }
    fake_llm = _fake_llm_client(
        json.dumps(
            {
                "topic": "unknown_topic",
                "sentiment": "neutral",
                "summary": "Customer wants to cancel their mobile contract next month.",
            }
        )
    )

    res = run_integration(
        raw_input=valid_input,
        destination_client=dest,
        evidence_dir=tmp_path,
        llm_client=fake_llm,
    )
    assert res["ok"] is False
    assert res["error_type"] == "OutputValidationError"
    assert len(dest.received_records) == 0


def test_destination_api_failure(tmp_path: Path):
    dest = MockDestinationClient(api_key="test_token", fail_next=True)
    valid_input = {
        "feedback_id": "FB-1007",
        "source": "huggingface",
        "text": "Customer support resolved my billing question quickly.",
    }
    fake_llm = _fake_llm_client(
        json.dumps(
            {
                "topic": "billing",
                "sentiment": "positive",
                "summary": "Customer support quickly resolved a billing question.",
            }
        )
    )

    res = run_integration(
        raw_input=valid_input,
        destination_client=dest,
        evidence_dir=tmp_path,
        llm_client=fake_llm,
    )
    assert res["ok"] is False
    assert res["error_type"] == "DestinationAPIError"
    assert len(dest.received_records) == 0