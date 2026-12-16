import json
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from src.integration import run_integration

EVIDENCE_FILE = Path("evidence/run_evidence.jsonl")


def _load_success_records(evidence_path: Path) -> List[Dict[str, Any]]:
    if not evidence_path.exists():
        return []

    records: List[Dict[str, Any]] = []
    for line in evidence_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        if entry.get("status") != "success":
            continue

        out = entry.get("output_record") or {}
        inp = entry.get("input_payload") or {}
        records.append(
            {
                "feedback_id": out.get("feedback_id") or entry.get("feedback_id") or "",
                "priority": out.get("priority", ""),
                "topic": out.get("topic", ""),
                "sentiment": out.get("sentiment", ""),
                "source": out.get("source") or inp.get("source", ""),
                "summary": out.get("summary", ""),
                "original_text": inp.get("text", ""),
                "processed_at": out.get("processed_at") or entry.get("timestamp", ""),
            }
        )

    return list(reversed(records))


st.set_page_config(page_title="Customer Service Triage", layout="wide")
st.title("Customer Service Feedback Triage")
st.caption("Support queue & priority view powered by validated pipeline outputs")

all_records = _load_success_records(EVIDENCE_FILE)

# Customer service KPIs
col1, col2, col3 = st.columns(3)
col1.metric("Processed Feedbacks", len(all_records))
col2.metric("High Priority", sum(1 for r in all_records if r["priority"] == "high"))
col3.metric("Negative Sentiment", sum(1 for r in all_records if r["sentiment"] == "negative"))

# Filter bar
f_col1, f_col2, f_col3 = st.columns([1, 1, 2])
priorities = ["all"] + sorted({r["priority"] for r in all_records if r["priority"]})
topics = ["all"] + sorted({r["topic"] for r in all_records if r["topic"]})

selected_priority = f_col1.selectbox("Priority", priorities)
selected_topic = f_col2.selectbox("Topic", topics)
search_query = f_col3.text_input(
    "Search (ID, summary, text)",
    placeholder="e.g. outage, roaming, DEMO-002",
)

filtered = [
    r
    for r in all_records
    if (selected_priority == "all" or r["priority"] == selected_priority)
    and (selected_topic == "all" or r["topic"] == selected_topic)
    and (
        not search_query.strip()
        or search_query.strip().lower()
        in f"{r['feedback_id']} {r['summary']} {r['original_text']} {r['topic']}".lower()
    )
]

st.subheader("Triaged Queue")
if not filtered:
    st.info("No matching feedback records found.")
else:
    table_rows = [
        {
            "Priority": r["priority"],
            "Feedback ID": r["feedback_id"],
            "Topic": r["topic"],
            "Sentiment": r["sentiment"],
            "Source": r["source"],
            "Summary": r["summary"],
            "Processed At": r["processed_at"],
        }
        for r in filtered
    ]
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    with st.expander("Inspect original customer message"):
        for r in filtered:
            st.markdown(f"**{r['feedback_id']}** (`{r['priority']}` | `{r['topic']}` | `{r['sentiment']}`)")
            st.write(f"**Summary:** {r['summary']}")
            st.caption(f"Original feedback: {r['original_text']}")
            st.divider()

# Collapsed simulation trigger for incoming customer feedback
with st.expander("Simulate incoming customer feedback (optional demo trigger)"):
    with st.form("simulate_incoming_form"):
        feedback_id = st.text_input("Feedback ID", value="DEMO-002")
        source = st.selectbox("Source", ["web_form", "app_store", "email", "huggingface"])
        use_rating = st.checkbox("Include rating", value=True)
        rating = st.slider("Rating (1–5)", min_value=1, max_value=5, value=1) if use_rating else None
        text = st.text_area(
            "Incoming Customer Message",
            value="Mobile internet and calls have been completely down for 4 hours in my area.",
            height=90,
        )
        destination = st.selectbox("Destination", ["sheets", "mock"])
        submitted = st.form_submit_button("Ingest & Triage")

    if submitted:
        payload: Dict[str, Any] = {
            "feedback_id": feedback_id.strip(),
            "source": source,
            "text": text,
        }
        if rating is not None:
            payload["rating"] = rating

        result = run_integration(raw_input=payload, destination_provider=destination)
        if result.get("ok"):
            st.success("Feedback ingested, validated, and routed.")
            st.rerun()
        else:
            st.error(f"Error ({result.get('error_type')}): {result.get('message')}")