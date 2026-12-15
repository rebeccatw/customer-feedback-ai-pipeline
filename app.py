import json
from pathlib import Path
import streamlit as st

from src.integration import run_integration

st.set_page_config(page_title="Customer Feedback Triage", layout="centered")
st.title("Customer Feedback Pipeline")
st.caption("Contract-driven classification & priority routing into Google Sheets / Mock")

with st.form("feedback_form"):
    feedback_id = st.text_input("Feedback ID", value="DEMO-001")
    source = st.selectbox("Source", ["web_form", "app_store", "email", "huggingface"])
    use_rating = st.checkbox("Include rating", value=True)
    rating = st.slider("Rating (1–5)", min_value=1, max_value=5, value=1) if use_rating else None
    text = st.text_area(
        "Feedback Text",
        value="Mobile internet and calls have been completely down for 4 hours in my area.",
        height=110,
    )
    destination = st.selectbox("Destination", ["sheets", "mock"])
    submitted = st.form_submit_button("Process Feedback")

if submitted:
    payload = {
        "feedback_id": feedback_id.strip(),
        "source": source,
        "text": text,
    }
    if rating is not None:
        payload["rating"] = rating

    result = run_integration(raw_input=payload, destination_provider=destination)
    if result.get("ok"):
        st.success("Validated and processed successfully!")
        st.json(result)
    else:
        st.error(f"Error ({result.get('error_type')}): {result.get('message')}")

st.divider()
st.subheader("Recent Evidence Entries")
evidence_file = Path("evidence/run_evidence.jsonl")
if evidence_file.exists():
    lines = [line for line in evidence_file.read_text(encoding="utf-8").splitlines() if line.strip()][-5:]
    for line in reversed(lines):
        st.code(json.dumps(json.loads(line), indent=2, ensure_ascii=False), language="json")