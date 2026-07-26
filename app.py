"""
Streamlit app: paste a public GitHub repo URL, it ingests every file
(Python, SQL, notebooks, docs, images, Power BI, data files), builds a
stats index + vector store, then lets you chat with it.

Run with:  streamlit run app.py
"""
import os
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from ingest import clone_repo, ingest_repo
from vector_store import RepoVectorStore
from llm_client import get_client
from router import answer_question

st.set_page_config(page_title="Repo Chat", page_icon="🗂️", layout="wide")

# ---------------- Custom styling ----------------
st.markdown("""
<style>
    .stApp {
        background: linear-gradient(180deg, #0d1117 0%, #161b22 100%);
    }
    h1 {
        background: linear-gradient(90deg, #58a6ff, #bc8cff);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800;
    }
    .stButton>button {
        background: linear-gradient(90deg, #58a6ff, #bc8cff);
        color: white;
        border: none;
        border-radius: 8px;
        font-weight: 600;
        padding: 0.5rem 1.5rem;
        transition: transform 0.15s ease;
    }
    .stButton>button:hover {
        transform: scale(1.03);
        box-shadow: 0 0 12px rgba(88, 166, 255, 0.5);
    }
    [data-testid="stMetric"] {
        background-color: #161b22;
        border: 1px solid #30363d;
        border-radius: 10px;
        padding: 10px;
    }
    [data-testid="stChatMessage"] {
        border-radius: 12px;
    }
    [data-testid="InputInstructions"] {
        display: none;
    }
</style>
""", unsafe_allow_html=True)

st.title("🗂️ Repo Chat")
st.caption("Ask anything about a GitHub repository — stats, code, docs, or images.")

# ---------------- Sidebar: setup ----------------
with st.sidebar:
    st.header("⚙️ Setup")

    def _get_api_key():
        key = os.environ.get("GROQ_API_KEY", "")
        if key:
            return key
        try:
            return st.secrets.get("GROQ_API_KEY", "")
        except Exception:
            return ""

    api_key = _get_api_key()
    if not api_key:
        st.error("No GROQ_API_KEY found. Add it to your .env file (local) or Secrets (Streamlit Cloud).")

    # Using a form suppresses Streamlit's "Press Enter to apply" hint,
    # since Enter now submits the form directly instead of just editing
    # an unsubmitted text box.
    with st.form("ingest_form"):
        repo_url = st.text_input("Public GitHub repo URL", placeholder="https://github.com/owner/repo.git")
        caption_images = st.checkbox(
            "Caption images/screenshots (slower, downloads a local model first run)",
            value=True,
        )
        ingest_button = st.form_submit_button("🚀 Ingest repo", type="primary")

# ---------------- Ingestion ----------------
if ingest_button:
    if not api_key:
        st.error("No Groq API key found — check your .env file.")
    elif not repo_url:
        st.error("Please enter a repo URL.")
    else:
        with st.spinner("Cloning repo..."):
            repo_path = clone_repo(repo_url)
        with st.spinner("Parsing every file (Python, SQL, notebooks, docs, images, Power BI, data)... "
                         "this can take a while on first run if captioning images."):
            result = ingest_repo(repo_path, caption_images=caption_images)
        with st.spinner("Building vector index..."):
            vs = RepoVectorStore()
            vs.add_chunks(result["chunks"])

        st.session_state["stats"] = result["stats"]
        st.session_state["vector_store"] = vs
        st.session_state["repo_url"] = repo_url
        st.session_state["messages"] = []
        st.success(f"Ingested {result['stats']['total_files']} files from {repo_url}")
        # Force an immediate rerun so the sidebar's "Quick stats" section
        # (below) shows up right away, instead of waiting for the next
        # interaction (like the first chat question) to trigger a rerun.
        st.rerun()

# ---------------- Sidebar: quick stats (shown only once a repo is loaded) ----------------
if st.session_state.get("stats"):
    with st.sidebar:
        st.divider()
        st.subheader("📊 Quick stats")
        s = st.session_state["stats"]
        col1, col2 = st.columns(2)
        col1.metric("Total files", s["total_files"])
        col2.metric("Python files", s["python"]["file_count"])
        col1.metric("Functions", s["python"]["total_functions"])
        col2.metric("Classes", s["python"]["total_classes"])
        col1.metric("SQL files", s["sql"]["file_count"])
        col2.metric("Notebooks", s["notebooks"]["file_count"])
        col1.metric("Docs", s["docs"]["file_count"])
        col2.metric("Images", s["images"]["file_count"])
        col1.metric("Power BI files", s["pbix"]["file_count"])
        col2.metric("Data files", s["data_files"]["file_count"])

# ---------------- Chat ----------------
if "stats" not in st.session_state:
    st.info("👋 Enter a public repo URL in the sidebar, then click **Ingest repo** to start.")
else:
    st.caption(f"💬 Chatting about: `{st.session_state['repo_url']}`")

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                st.caption("📁 Sources: " + ", ".join(msg["sources"]))

    if question := st.chat_input("Ask anything about this repo..."):
        st.session_state["messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                client = get_client(api_key)
                result = answer_question(
                    client, question, st.session_state["stats"], st.session_state["vector_store"]
                )
                st.markdown(result["answer"])
                if result["sources"]:
                    st.caption("📁 Sources: " + ", ".join(result["sources"]))
                st.session_state["messages"].append({
                    "role": "assistant",
                    "content": result["answer"],
                    "sources": result["sources"],
                })