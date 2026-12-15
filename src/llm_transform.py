import json
import os
from typing import Any, Dict

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

ALLOWED_TOPICS = [
    "network_outage",
    "billing",
    "contract_cancellation",
    "roaming_data",
    "other",
]
ALLOWED_SENTIMENTS = ["positive", "neutral", "negative"]

SYSTEM_PROMPT = """You are a strict telecommunications customer feedback classifier and summarizer.
Rules:
- Use ONLY the provided feedback text (and rating if given).
- Do NOT invent IDs, timestamps, URLs, customer names, prices, or facts not present in the text.
- Choose exactly one allowed topic and one allowed sentiment.
- Write a concise summary (1-2 sentences) describing WHAT the customer said, asked, experienced, or praised in plain terms.
- Do NOT mention or restate the classification labels, topic names, or sentiment words in the summary (for example, never write "This is negative feedback" or "Classified as billing").
- Only fall back to topic="other" and sentiment="neutral" if the text genuinely lacks clear content or intent; otherwise classify clear praise, questions, or issues accurately.
"""

FEEDBACK_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "feedback_analysis",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "enum": ALLOWED_TOPICS},
                "sentiment": {"type": "string", "enum": ALLOWED_SENTIMENTS},
                "summary": {"type": "string", "minLength": 1},
            },
            "required": ["topic", "sentiment", "summary"],
            "additionalProperties": False,
        },
    },
}


class LLMTransformError(Exception):
    """Raised when the LLM call fails or returns unusable output."""


def transform_feedback(
    validated_input: Dict[str, Any],
    client: OpenAI | None = None,
    model: str | None = None,
    response_format_override: Dict[str, Any] | None = None,
) -> str:
    """Call OpenAI once and return the raw JSON string response."""
    api_key = os.getenv("OPENAI_API_KEY")
    if client is None and not api_key:
        raise LLMTransformError("Missing OPENAI_API_KEY in environment variables.")

    active_client = client or OpenAI(api_key=api_key)
    active_model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    active_response_format = (
        response_format_override if response_format_override is not None else FEEDBACK_SCHEMA
    )

    llm_payload = {
        "text": validated_input["text"],
        "rating": validated_input.get("rating"),
    }

    try:
        completion = active_client.chat.completions.create(
            model=active_model,
            temperature=0,
            response_format=active_response_format,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(llm_payload)},
            ],
        )
    except Exception as exc:
        raise LLMTransformError(f"OpenAI API request failed: {exc}") from exc

    content = completion.choices[0].message.content
    if not content:
        raise LLMTransformError("OpenAI returned an empty response.")

    return content