from typing import Any, Dict


class InputValidationError(Exception):
    """Raised when incoming source data violates the input contract."""


def validate_input(payload: Any) -> Dict[str, Any]:
    """Validate incoming customer feedback against the Input Contract."""
    if not isinstance(payload, dict):
        raise InputValidationError("Input payload must be a JSON object.")

    required_str_fields = ("feedback_id", "source", "text")
    for field in required_str_fields:
        if field not in payload or payload[field] is None:
            raise InputValidationError(f"Missing required input field: '{field}'.")
        if not isinstance(payload[field], str):
            raise InputValidationError(
                f"Invalid type for '{field}': expected string, got {type(payload[field]).__name__}."
            )
        if not payload[field].strip():
            raise InputValidationError(f"Field '{field}' must not be empty.")

    rating = payload.get("rating")
    if rating is not None:
        # In Python bool is a subclass of int, so reject booleans explicitly
        if isinstance(rating, bool) or not isinstance(rating, int):
            raise InputValidationError(
                f"Invalid type for 'rating': expected integer (1-5) or null, got {type(rating).__name__}."
            )
        if not (1 <= rating <= 5):
            raise InputValidationError(f"Field 'rating' must be between 1 and 5, got {rating}.")

    return {
        "feedback_id": payload["feedback_id"].strip(),
        "source": payload["source"].strip(),
        "text": payload["text"].strip(),
        "rating": rating,
    }