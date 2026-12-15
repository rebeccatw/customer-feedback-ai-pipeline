import hashlib
from typing import Any

from datasets import load_dataset

DATASET_NAME = "akshayjambhulkar/customer-support-telecom-alpaca_format"
HF_PARQUET_URL = (
    "https://huggingface.co/datasets/"
    "akshayjambhulkar/customer-support-telecom-alpaca_format/resolve/main/data/train-00000-of-00001.parquet"
)


def _build_feedback_id(text: str, fallback_index: int) -> str:
    """Create a deterministic feedback ID so already processed items stay deduplicated."""
    if not text:
        return f"HF-{fallback_index + 1:04d}"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12].upper()
    return f"HF-{digest}"


def _extract_text(row: dict[str, Any]) -> str:
    """Build a clean feedback text string from the dataset row fields."""
    instruction = str(row.get("instruction") or "").strip()
    extra_input = str(row.get("input") or "").strip()
    text_col = str(row.get("text") or "").strip()

    if instruction and extra_input:
        return f"{instruction} - {extra_input}"
    if instruction:
        return instruction
    if text_col:
        return text_col
    return extra_input


def load_hf_feedback_records(
    dataset_name: str = DATASET_NAME,
    split: str = "train",
    limit: int | None = 5,
    default_rating: int = 3,
    shuffle: bool = False,
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """Load dataset rows, optionally shuffle them, and map them to the pipeline schema."""
    data_files = HF_PARQUET_URL if dataset_name == DATASET_NAME else dataset_name
    dataset = load_dataset("parquet", data_files=data_files, split=split)

    if shuffle:
        dataset = dataset.shuffle(seed=seed)

    records: list[dict[str, Any]] = []
    for idx, row in enumerate(dataset):
        if limit is not None and idx >= limit:
            break

        text = _extract_text(dict(row))
        records.append(
            {
                "feedback_id": _build_feedback_id(text, idx),
                "source": "huggingface",
                "text": text,
                "rating": default_rating,
            }
        )

    return records