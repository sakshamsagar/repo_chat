"""
Parses .ipynb files using nbformat.
Separates code cells from markdown cells, and reuses the python parser
on the concatenated code so functions/classes inside notebooks are
still searchable.
"""
import nbformat
from .python_parser import parse_python_file


def parse_notebook_file(filepath: str, source: str) -> dict:
    result = {
        "filepath": filepath,
        "stats": {"code_cell_count": 0, "markdown_cell_count": 0, "total_code_lines": 0},
        "chunks": [],
        "parse_error": None,
    }

    try:
        nb = nbformat.reads(source, as_version=4)
    except Exception as e:
        result["parse_error"] = str(e)
        return result

    code_blocks = []
    for i, cell in enumerate(nb.cells):
        if cell.cell_type == "code":
            result["stats"]["code_cell_count"] += 1
            result["stats"]["total_code_lines"] += len(cell.source.splitlines())
            code_blocks.append(cell.source)
            if cell.source.strip():
                result["chunks"].append({
                    "text": f"Code cell {i} in {filepath}:\n{cell.source[:2000]}",
                    "metadata": {"filepath": filepath, "type": "notebook_code_cell", "cell_index": i},
                })
        elif cell.cell_type == "markdown":
            result["stats"]["markdown_cell_count"] += 1
            if cell.source.strip():
                result["chunks"].append({
                    "text": f"Markdown cell {i} in {filepath}:\n{cell.source[:2000]}",
                    "metadata": {"filepath": filepath, "type": "notebook_markdown_cell", "cell_index": i},
                })

    combined_code = "\n\n".join(code_blocks)
    if combined_code.strip():
        py_result = parse_python_file(filepath, combined_code)
        result["functions"] = py_result["functions"]
        result["classes"] = py_result["classes"]
        result["imports"] = py_result["imports"]
        for chunk in py_result["chunks"]:
            if chunk["metadata"]["type"] in ("function", "class"):
                result["chunks"].append(chunk)

    return result