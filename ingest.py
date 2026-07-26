"""
Ingestion engine: clones a public GitHub repo, walks every file, dispatches
each file to the right parser, and builds:
  1. `stats` - a nested dict of exact, deterministic counts (for factual Q&A)
  2. `chunks` - a flat list of text chunks + metadata (for semantic RAG)
"""
import os
import shutil
import tempfile
from collections import defaultdict

import git

from parsers.python_parser import parse_python_file
from parsers.sql_parser import parse_sql_file
from parsers.notebook_parser import parse_notebook_file
from parsers.doc_parser import parse_doc_file
from parsers.image_parser import parse_image_file
from parsers.pbix_parser import parse_pbix_file
from parsers.data_file_parser import parse_data_file

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
DOC_EXTS = {".md", ".txt", ".rst"}
DATA_EXTS = {".csv", ".xlsx", ".xls"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".idea", ".vscode"}
MAX_FILE_BYTES = 2_000_000


def clone_repo(repo_url: str, dest_dir: str = None) -> str:
    if dest_dir is None:
        dest_dir = tempfile.mkdtemp(prefix="repo_chat_")
    else:
        if os.path.exists(dest_dir):
            shutil.rmtree(dest_dir)
    git.Repo.clone_from(repo_url, dest_dir, depth=1)
    return dest_dir


def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def ingest_repo(repo_path: str, caption_images: bool = True) -> dict:
    stats = {
        "total_files": 0,
        "by_extension": defaultdict(int),
        "python": {"file_count": 0, "total_lines": 0, "total_functions": 0,
                   "total_classes": 0, "per_file": {}},
        "sql": {"file_count": 0, "total_lines": 0, "total_statements": 0,
                "keyword_totals": defaultdict(int), "per_file": {}},
        "notebooks": {"file_count": 0, "total_code_cells": 0,
                      "total_markdown_cells": 0, "per_file": {}},
        "docs": {"file_count": 0, "total_words": 0, "per_file": {}},
        "images": {"file_count": 0, "per_file": {}},
        "pbix": {"file_count": 0, "per_file": {}},
        "data_files": {"file_count": 0, "per_file": {}},
        "other_files": [],
    }
    chunks = []
    file_list = []

    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]

        for fname in files:
            fpath = os.path.join(root, fname)
            rel_path = os.path.relpath(fpath, repo_path)
            ext = os.path.splitext(fname)[1].lower()

            try:
                if os.path.getsize(fpath) > MAX_FILE_BYTES:
                    stats["other_files"].append(rel_path + " (skipped: too large)")
                    continue
            except OSError:
                continue

            stats["total_files"] += 1
            stats["by_extension"][ext or "(no extension)"] += 1
            file_list.append(rel_path)
            # Store the full raw text of every text-based file, so "give me
            # the full content of X" always has the complete original --
            # regardless of how each parser chunks things internally.
            if ext in {".py", ".sql", ".md", ".txt", ".rst"}:
                try:
                    raw_source = _read_text(fpath)
                    chunks.append({
                        "text": f"FULL RAW CONTENT of {rel_path}:\n{raw_source}",
                        "metadata": {"filepath": rel_path, "type": "full_file_raw"},
                    })
                except Exception:
                    pass

            try:
                if ext == ".py":
                    r = parse_python_file(rel_path, _read_text(fpath))
                    stats["python"]["file_count"] += 1
                    stats["python"]["total_lines"] += r["stats"]["line_count"]
                    stats["python"]["total_functions"] += r["stats"]["function_count"]
                    stats["python"]["total_classes"] += r["stats"]["class_count"]
                    stats["python"]["per_file"][rel_path] = r["stats"]
                    chunks.extend(r["chunks"])

                elif ext == ".sql":
                    r = parse_sql_file(rel_path, _read_text(fpath))
                    stats["sql"]["file_count"] += 1
                    stats["sql"]["total_lines"] += r["stats"]["line_count"]
                    stats["sql"]["total_statements"] += r["stats"]["statement_count"]
                    for kw, count in r["stats"]["keyword_counts"].items():
                        stats["sql"]["keyword_totals"][kw] += count
                    stats["sql"]["per_file"][rel_path] = r["stats"]
                    chunks.extend(r["chunks"])

                elif ext == ".ipynb":
                    r = parse_notebook_file(rel_path, _read_text(fpath))
                    stats["notebooks"]["file_count"] += 1
                    stats["notebooks"]["total_code_cells"] += r["stats"]["code_cell_count"]
                    stats["notebooks"]["total_markdown_cells"] += r["stats"]["markdown_cell_count"]
                    stats["notebooks"]["per_file"][rel_path] = r["stats"]
                    chunks.extend(r["chunks"])

                elif ext in DOC_EXTS:
                    r = parse_doc_file(rel_path, _read_text(fpath))
                    stats["docs"]["file_count"] += 1
                    stats["docs"]["total_words"] += r["stats"]["word_count"]
                    stats["docs"]["per_file"][rel_path] = r["stats"]
                    chunks.extend(r["chunks"])

                elif ext in IMAGE_EXTS:
                    r = parse_image_file(fpath, caption_images=caption_images)
                    stats["images"]["file_count"] += 1
                    stats["images"]["per_file"][rel_path] = {
                        "caption": r.get("caption"), **r.get("stats", {})
                    }
                    for c in r["chunks"]:
                        c["metadata"]["filepath"] = rel_path
                    chunks.extend(r["chunks"])

                elif ext == ".pbix":
                    r = parse_pbix_file(fpath)
                    stats["pbix"]["file_count"] += 1
                    stats["pbix"]["per_file"][rel_path] = r["stats"]
                    for c in r["chunks"]:
                        c["metadata"]["filepath"] = rel_path
                    chunks.extend(r["chunks"])

                elif ext in DATA_EXTS:
                    r = parse_data_file(fpath)
                    stats["data_files"]["file_count"] += 1
                    stats["data_files"]["per_file"][rel_path] = r["stats"]
                    for c in r["chunks"]:
                        c["metadata"]["filepath"] = rel_path
                    chunks.extend(r["chunks"])

                else:
                    stats["other_files"].append(rel_path)

            except Exception as e:
                stats["other_files"].append(f"{rel_path} (error: {e})")

    stats["by_extension"] = dict(stats["by_extension"])
    stats["sql"]["keyword_totals"] = dict(stats["sql"]["keyword_totals"])

    return {"stats": stats, "chunks": chunks, "file_list": file_list}