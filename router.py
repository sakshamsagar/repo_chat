"""
The router: decides whether a user question should be answered from the
precomputed stats dict (exact numbers), from ALL chunks of a specific file
(full-file questions), or via RAG (semantic search + LLM).
"""
from llm_client import classify_question, answer_with_context, answer_stats_question

# Words that signal "give me everything about this file" rather than
# "find the one relevant snippet"
FULL_FILE_SIGNALS = ["full", "entire", "complete", "whole", "all of", "everything in"]


def _find_mentioned_file(question: str, all_chunks: list) -> str:
    """If the question mentions a filename (e.g. 'readme'), return the
    matching filepath from the stored chunks, else None."""
    q_lower = question.lower()
    filepaths = {c["metadata"].get("filepath", "") for c in all_chunks}
    for fp in filepaths:
        fp_name = fp.lower().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]  # just the filename
        fp_stem = fp_name.rsplit(".", 1)[0]  # e.g. "readme" without ".md"
        if fp_name in q_lower or fp_stem in q_lower:
            return fp
    return None


def answer_question(client, question: str, stats: dict, vector_store, top_k: int = 6) -> dict:
    """Returns {"answer": str, "route": "stats"|"semantic"|"full_file", "sources": [...]}"""
    route = classify_question(client, question)

    if route == "stats":
        answer = answer_stats_question(client, question, stats)
        return {"answer": answer, "route": "stats", "sources": []}

    all_chunks = vector_store.get_all_chunks()
    wants_full_file = any(signal in question.lower() for signal in FULL_FILE_SIGNALS)
    mentioned_file = _find_mentioned_file(question, all_chunks)

    if wants_full_file and mentioned_file:
        # Prefer the single raw full-text chunk if we stored one -- it's
        # guaranteed complete, unlike reassembled function/statement chunks.
        raw_chunk = [c for c in all_chunks
                     if c["metadata"].get("filepath") == mentioned_file
                     and c["metadata"].get("type") == "full_file_raw"]
        file_chunks = raw_chunk if raw_chunk else [
            c for c in all_chunks if c["metadata"].get("filepath") == mentioned_file
        ]
        answer = answer_with_context(client, question, file_chunks)
        return {"answer": answer, "route": "full_file", "sources": [mentioned_file]}

    hits = vector_store.search(question, top_k=top_k)
    answer = answer_with_context(client, question, hits)
    sources = sorted({h["metadata"].get("filepath", "unknown") for h in hits})
    return {"answer": answer, "route": "semantic", "sources": sources}