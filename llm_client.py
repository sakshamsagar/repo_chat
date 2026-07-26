"""
Thin wrapper around the Groq API (free tier, no GPU needed).
Get a free key at https://console.groq.com -> API Keys.
Used for: (1) classifying question type, (2) answering semantic questions
with retrieved context.
"""
import os
from groq import Groq

MODEL = "llama-3.3-70b-versatile"


def get_client(api_key: str = None) -> Groq:
    key = api_key or os.environ.get("GROQ_API_KEY")
    if not key:
        raise ValueError(
            "No Groq API key found. Set GROQ_API_KEY env var or pass it in "
            "the Streamlit sidebar. Get a free key at https://console.groq.com"
        )
    return Groq(api_key=key)


def classify_question(client: Groq, question: str) -> str:
    """Returns 'stats' or 'semantic'."""
    prompt = f"""Classify this question about a code repository into exactly one category.

- "stats": the question asks for an exact count, number, or quantity that can be
  computed by parsing files (e.g. "how many SQL files", "how many times is SELECT used",
  "how many functions are in file X", "how many lines of code").
- "semantic": the question asks for an explanation, location of logic, understanding,
  or anything requiring reading/reasoning about code (e.g. "where is feature X derived",
  "explain this function", "what does this screenshot show", "what does this repo do").

Question: "{question}"

Respond with ONLY one word: stats or semantic"""

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=10,
    )
    answer = resp.choices[0].message.content.strip().lower()
    return "stats" if "stats" in answer else "semantic"


def answer_with_context(client: Groq, question: str, context_chunks: list) -> str:
    context_text = "\n\n---\n\n".join(
        f"[{c['metadata'].get('filepath', 'unknown')}]\n{c['text']}" for c in context_chunks
    )
    prompt = f"""You are a technical assistant answering questions about a code repository.
Use ONLY the context below to answer. Always cite the specific filepath (and line
number if given) that supports your answer. If the context doesn't contain the
answer, say so honestly rather than guessing.

CONTEXT:
{context_text}

QUESTION: {question}

ANSWER (cite filepaths):"""

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=800,
    )
    return resp.choices[0].message.content.strip()


def answer_stats_question(client: Groq, question: str, stats: dict) -> str:
    """
    Gives the LLM the precomputed stats JSON and asks it to pull out the
    right number and phrase an answer -- the LLM never computes the count
    itself, it just reads it off the precomputed dict.
    """
    import json
    trimmed = {
        "total_files": stats["total_files"],
        "by_extension": stats["by_extension"],
        "python_summary": {k: v for k, v in stats["python"].items() if k != "per_file"},
        "sql_summary": {k: v for k, v in stats["sql"].items() if k != "per_file"},
        "notebooks_summary": {k: v for k, v in stats["notebooks"].items() if k != "per_file"},
        "docs_summary": {k: v for k, v in stats["docs"].items() if k != "per_file"},
        "images_summary": {k: v for k, v in stats["images"].items() if k != "per_file"},
        "python_per_file": stats["python"]["per_file"],
        "sql_per_file": stats["sql"]["per_file"],
    }

    prompt = f"""Here is precomputed, exact statistical data about a code repository (JSON):

{json.dumps(trimmed, indent=2)[:12000]}

QUESTION: {question}

Answer using ONLY the numbers already present in this JSON -- do not estimate
or recompute. If the exact figure needed isn't in the JSON, say so."""

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=400,
    )
    return resp.choices[0].message.content.strip()