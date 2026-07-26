"""
Parses README / markdown / plain text files.
Splits on markdown headers into sections so retrieval returns focused chunks
rather than the whole README.
"""
import re


def parse_doc_file(filepath: str, source: str) -> dict:
    result = {
        "filepath": filepath,
        "stats": {"line_count": len(source.splitlines()), "word_count": len(source.split())},
        "chunks": [],
    }

    sections = re.split(r"(?m)^(#{1,6}\s.+)$", source)

    if len(sections) <= 1:
        words = source.split()
        chunk_size = 500
        for i in range(0, len(words), chunk_size):
            chunk_text = " ".join(words[i:i + chunk_size])
            if chunk_text.strip():
                result["chunks"].append({
                    "text": f"From {filepath}:\n{chunk_text}",
                    "metadata": {"filepath": filepath, "type": "doc_chunk", "chunk_index": i // chunk_size},
                })
        return result

    preamble = sections[0].strip()
    if preamble:
        result["chunks"].append({
            "text": f"From {filepath} (intro):\n{preamble[:2000]}",
            "metadata": {"filepath": filepath, "type": "doc_section", "header": "(intro)"},
        })

    for i in range(1, len(sections), 2):
        header = sections[i].strip()
        body = sections[i + 1].strip() if i + 1 < len(sections) else ""
        if header or body:
            result["chunks"].append({
                "text": f"From {filepath}, section '{header}':\n{body[:2000]}",
                "metadata": {"filepath": filepath, "type": "doc_section", "header": header},
            })

    return result