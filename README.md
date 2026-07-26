# Repo Chat — Conversational Intelligence for Any GitHub Repository

## Problem Statement

When you land on an unfamiliar GitHub repository — someone else's data science project, a legacy codebase, a portfolio submission — answering simple questions takes real effort. How many SQL queries does it run? Where exactly is a given metric calculated? What does that dashboard screenshot actually show? What are the columns in the raw dataset?

Normally, answering these means manually opening dozens of files, reading code line by line, and cross-referencing documentation. **Repo Chat** removes that friction: point it at any public GitHub repository, and it reads every file — Python, SQL, Jupyter notebooks, README/docs, images, Power BI files, and CSV/Excel data — then lets you ask it questions in plain English and get grounded, cited answers back.

It's built to answer two fundamentally different kinds of questions correctly:
- **Factual/quantitative questions** ("how many SQL files are there," "how many times is SELECT used") — answered from exact, pre-computed counts, never guessed by an AI model.
- **Semantic/explanatory questions** ("where is revenue calculated," "what does this screenshot show," "explain this function") — answered using retrieval-augmented generation (RAG), grounded in the real file content, with sources cited.

---

## Data Source

| Attribute | Details |
|---|---|
| **Input** | Any public GitHub repository URL, supplied by the user at runtime |
| **Scope** | Every file in the repo, walked recursively (excluding `.git`, `node_modules`, `venv`, cache folders) |
| **File types covered** | `.py`, `.sql`, `.ipynb`, `.md`/`.txt`/`.rst`, images (`.png`/`.jpg`/etc.), `.pbix`, `.csv`/`.xlsx` |
| **File size limit** | Files over 2 MB are skipped by default (configurable in `ingest.py`) to avoid choking on large data dumps |

### Important Notes

- Only **public** repositories are supported out of the box (cloning is unauthenticated). Private repos would require adding a Git token to the clone step.
- Files outside the supported extensions (e.g. `.js`, `.html`, `Dockerfile`) are catalogued by name but not deeply parsed — they appear in the file list but don't contribute searchable content.
- Image captioning and embedding generation run **locally on CPU** — there is no guarantee of perfect accuracy, especially for complex charts or dense screenshots.

---

## Tools & Technologies

- **Python 3.13**
- **Streamlit** (chat interface)
- **GitPython** (repository cloning)
- **ast** (Python static analysis — built into Python, no install needed)
- **sqlparse** (SQL statement/keyword parsing)
- **nbformat** (Jupyter notebook parsing)
- **pandas / openpyxl** (CSV/Excel schema extraction)
- **pbixray** (Power BI `.pbix` extraction — tables, DAX, Power Query)
- **transformers / BLIP** (local image captioning)
- **sentence-transformers** (`all-MiniLM-L6-v2` — text embeddings)
- **ChromaDB** (local vector database)
- **Groq API / Llama 3.3 70B** (free-tier LLM inference)
- **python-dotenv** (local secrets management)

---

## Project Architecture

```text
GitHub Repo URL
      │
      ▼
  clone_repo()  ── GitPython clones the repo locally
      │
      ▼
  ingest_repo()  ── walks every file, dispatches by extension
      │
      ├── .py       → python_parser.py    (ast: functions, classes, imports)
      ├── .sql      → sql_parser.py       (sqlparse: statements, keyword counts)
      ├── .ipynb    → notebook_parser.py  (nbformat + reuses python_parser)
      ├── .md/.txt  → doc_parser.py       (regex section splitting)
      ├── images    → image_parser.py     (BLIP captioning)
      ├── .pbix     → pbix_parser.py      (pbixray: tables, DAX, Power Query)
      └── .csv/.xlsx→ data_file_parser.py (pandas: schema, row/column counts)
      │
      ▼
   Two outputs:
      ├── stats dict     (exact, deterministic counts)
      └── chunks list     (text + metadata, one per unit of content)
      │
      ▼
  vector_store.py  ── embeds every chunk (sentence-transformers)
                       and stores it in ChromaDB
      │
      ▼
  router.py  ── classifies each incoming question:
      ├── "stats"      → llm_client.answer_stats_question()   (reads exact numbers)
      ├── "semantic"   → vector search + llm_client.answer_with_context()
      └── "full_file"  → retrieves the complete raw file text
      │
      ▼
  app.py  ── Streamlit chat interface, ties everything together
```

---

## File-by-File Breakdown

### `requirements.txt`
Lists every Python package the project depends on.

### `parsers/python_parser.py`
Uses Python's built-in `ast` (Abstract Syntax Tree) module to statically analyze `.py` files **without executing them**. Extracts every function (name, arguments, docstring, line range, source code), every class (name, methods, docstring), every import, and exact line/function/class counts. Produces one searchable "chunk" per function and per class, each tagged with its exact file and line number.

### `parsers/sql_parser.py`
Uses `sqlparse` to split a `.sql` file into individual statements and classify each one's type (SELECT, INSERT, UPDATE, etc.). Counts exact occurrences of key SQL keywords (SELECT, JOIN, WHERE, GROUP BY, and more) across the whole file. Produces one chunk per statement.

### `parsers/notebook_parser.py`
Reads `.ipynb` files (which are structured JSON, not plain Python) using `nbformat`. Separates code cells from markdown cells, counts each type, and feeds all the code cells back through `python_parser.py` so functions/classes defined inside notebooks are just as searchable as standalone `.py` files.

### `parsers/doc_parser.py`
Splits README/markdown/text files into sections by heading (`#`, `##`, `###`), so retrieval can return one focused section instead of an entire document. Falls back to fixed-size paragraph chunking for files with no headings.

### `parsers/image_parser.py`
Runs each image through a locally-hosted **BLIP** vision-language model to generate a one-line natural-language caption describing its contents. This is what makes screenshots and diagrams searchable, since the chatbot cannot literally "see" images at chat time — it reads the caption instead.

### `parsers/pbix_parser.py`
Uses the `pbixray` library to open `.pbix` (Power BI) files directly and extract table names, DAX measures (with their full formulas), and Power Query (M) transformation code — all without needing Power BI Desktop installed.

### `parsers/data_file_parser.py`
Reads `.csv` and `.xlsx` files with `pandas` and extracts only the **schema** — column names, inferred data types, row/column counts, and null counts per column — deliberately avoiding loading full raw data values into the pipeline.

### `parsers/__init__.py`
Empty file that marks the `parsers` folder as a proper Python package, enabling cross-imports between parser modules.

### `ingest.py`
The orchestration layer. `clone_repo()` downloads the target repository. `ingest_repo()` walks every file in it, routes each one to its matching parser above, and merges every result into two outputs: an exact `stats` dictionary and a flat `chunks` list. It also stores one extra "full raw content" chunk per text-based file, guaranteeing that "give me the complete file" questions always have the exact, unmodified original text available.

### `vector_store.py`
Wraps ChromaDB (local vector database) and `sentence-transformers` (local embedding model). Converts every chunk's text into a numeric vector representing its meaning, and exposes semantic search — finding chunks closest in *meaning* to a query, not just matching keywords. Also exposes `get_all_chunks()` for retrieving every chunk belonging to one specific file.

### `llm_client.py`
The only file that communicates with the LLM (Llama 3.3 via Groq's free API). Provides three functions: `classify_question()` (decides if a question needs exact stats or an explanation), `answer_stats_question()` (feeds the LLM pre-computed numbers and asks it to phrase an answer — never to calculate), and `answer_with_context()` (feeds the LLM retrieved chunks and asks it to answer using only that content, citing file paths).

### `router.py`
Decides, per question, which path to take: exact stats, full-file retrieval, or semantic search + LLM. Detects when a question mentions a specific filename combined with words like "full," "complete," or "entire," and in that case retrieves the guaranteed-complete raw file chunk rather than a handful of semantic matches.

### `app.py`
The Streamlit chat interface. Accepts a repo URL in the sidebar, triggers the full ingestion pipeline, displays live stats once ingestion completes, and provides a chat box where every question flows through `router.py` to produce a grounded, source-cited answer.

### `.env` *(not committed to version control)*
Holds the Groq API key locally, loaded automatically via `python-dotenv` so it never needs to be typed into the app or exposed in the code.

### `.gitignore`
Excludes `.env` (and other local-only files) from ever being pushed to GitHub, protecting the API key.

---

## Data Advantages

- **Exactness where it matters**: counts (files, functions, SQL keywords, lines) are computed by deterministic code, never estimated or hallucinated by the LLM.
- **Grounded explanations**: semantic answers are generated only from retrieved real content, with the specific source file cited every time.
- **Broad file-type coverage**: a single tool spans code, notebooks, documentation, images, BI dashboards, and tabular data — no need for separate tools per file type.
- **No paid API required**: every AI component (embeddings, captioning, and the LLM itself) runs on free tiers or local, open-source models.
- **Full-file guarantee**: a dedicated raw-content chunk ensures "show me the whole file" questions return the complete, unaltered original — not a lossy reconstruction from parsed fragments.

## Data Limitations & Restrictions

### 1. Public Repositories Only
The current cloning step is unauthenticated. Private repositories are not supported without adding a personal access token to `clone_repo()`.

### 2. Image Captioning Is Approximate
BLIP captions are generated by a small, general-purpose vision model. Dense charts, small text within screenshots, or highly technical diagrams may be captioned imprecisely.

### 3. Large or Binary Files Are Skipped
Files over 2 MB are excluded from parsing to keep ingestion fast and avoid overwhelming the vector store with non-text data.

### 4. CSV/Excel Content Is Schema-Only
Data files are analyzed for structure (columns, types, row counts) — not for their actual values. Questions requiring specific cell values or row-level data cannot be answered from this pipeline alone.

### 5. Non-Deterministic LLM Phrasing
While the **numbers** used in stats answers are always exact, the LLM's *wording* of any answer (stats or semantic) can vary slightly between runs, as is inherent to language model generation.

### 6. Single-Session Vector Store
The vector database is rebuilt fresh on every ingestion (`EphemeralClient`) rather than persisted to disk. Re-running the app requires re-ingesting the repository.

### 7. Free-Tier Rate Limits
The Groq API's free tier has request-rate limits. Very rapid or very large batches of questions may occasionally be throttled.

---

## Concepts Demonstrated

- Abstract Syntax Tree (AST) parsing and static code analysis
- Rule-based structured parsing (SQL, notebooks, spreadsheets, proprietary BI formats)
- Text embeddings and vector similarity search (semantic search)
- Vision-language models for image captioning
- Retrieval-Augmented Generation (RAG)
- Large language model prompt engineering and zero-shot classification
- Separation of deterministic computation from probabilistic (AI-generated) reasoning
- ETL-style data pipeline design
- Router/dispatcher software architecture pattern

---

## How to Run This Project

### Prerequisites

- Python 3.10+
- Git (installed and available on your system PATH)
- A free Groq API key (https://console.groq.com)

### Step 1 — Clone or Download This Project

```powershell
git clone <this-repo-url>
cd repo_chat
```

### Step 2 — Install Dependencies

```powershell
pip install -r requirements.txt
```

### Step 3 — Add Your API Key

Create a `.env` file in the project root:

```
GROQ_API_KEY=your_key_here
```

### Step 4 — Run the App

```powershell
streamlit run app.py
```

### Step 5 — Use It

1. Paste a public GitHub repo URL in the sidebar
2. Click **Ingest repo** and wait for parsing to complete
3. Ask anything in the chat box — factual, semantic, or "full file" questions all work

---

## Project Structure

```text
repo_chat/
│
├── app.py
├── ingest.py
├── vector_store.py
├── llm_client.py
├── router.py
├── requirements.txt
├── .env                 (not committed)
├── .gitignore
│
└── parsers/
    ├── __init__.py
    ├── python_parser.py
    ├── sql_parser.py
    ├── notebook_parser.py
    ├── doc_parser.py
    ├── image_parser.py
    ├── pbix_parser.py
    └── data_file_parser.py
```

---

## Skills Demonstrated

- Static Code Analysis
- Natural Language Processing
- Retrieval-Augmented Generation (RAG)
- Vector Databases & Semantic Search
- Large Language Model Integration
- Computer Vision (Image Captioning)
- Data Engineering / ETL Pipeline Design
- Full-Stack Python Application Development
- Streamlit UI Development

---

## Disclaimer

This project was built as a learning and portfolio exercise in combining deterministic program analysis with generative AI. It is designed for exploring and understanding public code repositories and should not be relied upon as a substitute for careful manual code review, security auditing, or compliance verification of any repository it analyzes.
