"""
Parses .py files using Python's built-in `ast` module.
Extracts: functions, classes, imports, docstrings, line counts, and
line-numbered source chunks for retrieval.
"""
import ast


def parse_python_file(filepath: str, source: str) -> dict:
    """
    Returns a dict with:
      - stats: line_count, function_count, class_count, import_count
      - functions: [{name, lineno, end_lineno, docstring, args, source}]
      - classes: [{name, lineno, docstring, methods}]
      - imports: [module names]
      - chunks: list of text chunks (for embedding) with metadata
    """
    result = {
        "filepath": filepath,
        "stats": {"line_count": len(source.splitlines()), "function_count": 0,
                   "class_count": 0, "import_count": 0},
        "functions": [],
        "classes": [],
        "imports": [],
        "chunks": [],
        "parse_error": None,
    }

    try:
        tree = ast.parse(source, filename=filepath)
    except SyntaxError as e:
        result["parse_error"] = str(e)
        result["chunks"].append({
            "text": source[:4000],
            "metadata": {"filepath": filepath, "type": "raw_python", "lineno": 1},
        })
        return result

    source_lines = source.splitlines()

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno)
            func_source = "\n".join(source_lines[node.lineno - 1:end_line])
            func_info = {
                "name": node.name,
                "lineno": node.lineno,
                "end_lineno": end_line,
                "docstring": ast.get_docstring(node),
                "args": [a.arg for a in node.args.args],
                "source": func_source,
            }
            result["functions"].append(func_info)
            result["stats"]["function_count"] += 1
            result["chunks"].append({
                "text": f"Function `{node.name}` in {filepath} (lines {node.lineno}-{end_line}):\n"
                        f"{func_info['docstring'] or ''}\n{func_source}",
                "metadata": {"filepath": filepath, "type": "function",
                             "name": node.name, "lineno": node.lineno},
            })

        elif isinstance(node, ast.ClassDef):
            end_line = getattr(node, "end_lineno", node.lineno)
            methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            class_info = {
                "name": node.name,
                "lineno": node.lineno,
                "docstring": ast.get_docstring(node),
                "methods": methods,
            }
            result["classes"].append(class_info)
            result["stats"]["class_count"] += 1
            class_source = "\n".join(source_lines[node.lineno - 1:end_line])
            result["chunks"].append({
                "text": f"Class `{node.name}` in {filepath} (lines {node.lineno}-{end_line}), "
                        f"methods: {', '.join(methods)}:\n{class_info['docstring'] or ''}\n{class_source[:3000]}",
                "metadata": {"filepath": filepath, "type": "class",
                             "name": node.name, "lineno": node.lineno},
            })

        elif isinstance(node, ast.Import):
            for alias in node.names:
                result["imports"].append(alias.name)
                result["stats"]["import_count"] += 1

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                result["imports"].append(f"{module}.{alias.name}")
                result["stats"]["import_count"] += 1

    module_doc = ast.get_docstring(tree)
    if module_doc:
        result["chunks"].append({
            "text": f"Module docstring for {filepath}:\n{module_doc}",
            "metadata": {"filepath": filepath, "type": "module_docstring", "lineno": 1},
        })

    return result