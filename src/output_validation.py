from datetime import datetime, timezone
import json
from typing import Any, Dict

from src.llm_transform import ALLOWED_SENTIMENTS, ALLOWED_TOPICS


class OutputValidationError(Exception):
    """Raised when LLM output violates the LLM or Output Contract."""


def validate_and_build_output(
    raw_llm_output: str,
    validated_input: Dict[str, Any],
) -> Dict[str, Any]:
    """Parse and validate LLM output, then assemble the destination Output Contract record."""
    if not isinstance(raw_llm_output, str) or not raw_llm_output.strip():
        raise OutputValidationError("LLM output must be a non-empty JSON string.")

    try:
        parsed = json.loads(raw_llm_output)
    except json.JSONDecodeError as exc:
        raise OutputValidationError(f"LLM output is not valid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise OutputValidationError("Parsed LLM output must be a JSON object.")

    for required_field in ("topic", "sentiment", "summary"):
        if required_field not in parsed or parsed[required_field] is None:
            raise OutputValidationError(f"LLM output missing required field: '{required_field}'.")

    topic = parsed["topic"]
    if not isinstance(topic, str) or topic not in ALLOWED_TOPICS:
        raise OutputValidationError(
            f"Invalid 'topic' from LLM: '{topic}'. Allowed values: {ALLOWED_TOPICS}."
        )

    sentiment = parsed["sentiment"]
    if not isinstance(sentiment, str) or sentiment not in ALLOWED_SENTIMENTS:
        raise OutputValidationError(
            f"Invalid 'sentiment' from LLM: '{sentiment}'. Allowed values: {ALLOWED_SENTIMENTS}."
        )

    summary = parsed["summary"]
    if not isinstance(summary, str) or not summary.strip():
        raise OutputValidationError("LLM 'summary' must be a non-empty string.")

    processed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
        "feedback_id": validated_input["feedback_id"],
        "source": validated_input["source"],
        "topic": topic,
        "sentiment": sentiment,
        "summary": summary.strip(),
        "processed_at": processed_at,
    }