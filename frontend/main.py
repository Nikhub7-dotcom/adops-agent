import hmac
import os

from pathlib import Path

from dotenv import load_dotenv
import requests
import streamlit as st

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
key = os.getenv("ADOPS_API_KEY", "")
api = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
st.set_page_config(page_title="AdOps | Troubleshooting")
password = os.getenv("DEMO_PASSWORD")
intro = (
    "Describe an ad delivery issue in plain language. This assistant searches technical "
    "documentation for guidance and shows the source passages so you can check the details."
)
if password and not st.session_state.get("authenticated"):
    st.title("AdOps Intelligence Agent")
    st.write(intro)
    with st.form("login"):
        entered = st.text_input("Access password", type="password")
        if st.form_submit_button("Sign in"):
            if hmac.compare_digest(entered.encode(), password.encode()):
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("Incorrect password")
    st.stop()
st.caption("ADOPS INTELLIGENCE AGENT   /   DOCUMENTATION SEARCH")
st.title("Troubleshoot ad delivery")
st.write(intro)
with st.expander("What can I troubleshoot?"):
    st.markdown(
        "**Video ads** · Look up VAST error codes when a video ad fails to play.\n\n"
        "**Campaign delivery** · Find checks for a line item that gets no impressions.\n\n"
        "**Header bidding** · Investigate why Prebid receives no bids.\n\n"
        "The assistant cannot inspect your live account or change campaign settings. "
        "Leave out credentials and private customer data."
    )
try:
    with st.spinner("Starting the server. Please wait up to 90 seconds..."):
        status = requests.get(api + "/health", timeout=90)
    status.raise_for_status()
    if not status.json()["indexed"]:
        st.info("Ask an administrator to build the documentation index.")
        st.stop()
    st.subheader("Ask a question")
    st.caption("Choose an example to edit, or describe your own issue below.")
    examples = ["VAST error 303", "Line item not delivering", "Prebid no bids"]
    for col, example in zip(st.columns(3), examples):
        if col.button(example, use_container_width=True):
            st.session_state.question = example
    with st.form("search"):
        q = st.text_area("Include your platform, symptoms and any error code", key="question",
                         placeholder="Our pre-roll ads fail with VAST error 303. What should I check first?",
                         max_chars=1200)
        submit = st.form_submit_button("Find guidance", type="primary")
    if submit and not q.strip():
        st.warning("Enter a question or choose an example above.")
    if submit and q.strip():
        with st.spinner("Checking documentation..."):
            response = requests.post(api + "/ask", json={"question": q}, timeout=300,
                                     headers={"Authorization": f"Bearer {key}"}, allow_redirects=False)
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
except requests.Timeout:
    st.warning("The request timed out. Refresh the page to check service availability.")
except requests.ConnectionError:
    st.warning("Documentation search is offline. Start the API, then check again.")
    if api == "http://127.0.0.1:8000":
        st.code(".venv/Scripts/python -m uvicorn app.api:app", language="powershell")
    st.button("Check again")
except requests.RequestException as exc:
    st.error(f"Documentation search failed. {exc}")
