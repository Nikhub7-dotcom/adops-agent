import hmac
import os

import requests
import streamlit as st

api = os.getenv("API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="AdOps | Troubleshooting")
password = os.getenv("DEMO_PASSWORD")
if password and not st.session_state.get("authenticated"):
    st.title("AdOps Intelligence Agent")
    with st.form("login"):
        entered = st.text_input("Access password", type="password")
        if st.form_submit_button("Sign in"):
            if hmac.compare_digest(entered.encode(), password.encode()):
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Incorrect password")
    st.stop()
st.caption("ADOPS   /   DOCUMENTATION SEARCH")
st.title("Troubleshoot ad delivery")
st.write("Include your platform, symptoms and any error code.")
try:
    status = requests.get(api + "/health", timeout=5)
    status.raise_for_status()
    if not status.json()["indexed"]:
        if st.button("Build documentation index", type="primary"):
            with st.spinner("Reading source documents..."):
                requests.post(api + "/ingest", timeout=1800).raise_for_status()
            st.rerun()
        st.stop()
    examples = ["VAST error 303", "Why is my line item not delivering?", "Prebid no bids"]
    for col, example in zip(st.columns(3), examples):
        if col.button(example, use_container_width=True):
            st.session_state.question = example
    with st.form("search"):
        q = st.text_area("Question", key="question", max_chars=1200)
        submit = st.form_submit_button("Find guidance", type="primary")
    if submit and q.strip():
        with st.spinner("Checking documentation..."):
            response = requests.post(api + "/ask", json={"question": q}, timeout=300)
            response.raise_for_status()
            data = response.json()
        st.caption(data["category"].replace("_", " ").upper())
        st.text(data["answer"])
        if data["sources"]:
            st.subheader("Evidence")
        for i, hit in enumerate(data["sources"], 1):
            chunk = hit["chunk"]
            meta = chunk["metadata"]
            with st.expander(f'[{i}] {meta["doc_name"]}'):
                if meta["section"]:
                    st.caption(meta["section"])
                if meta["page"]:
                    st.caption(f'Page {meta["page"]}')
                st.text(chunk["text"])
                if meta["source_url"]:
                    st.link_button("Open document", meta["source_url"])
except requests.RequestException as exc:
    st.error(f"Check the API service. {exc}")
