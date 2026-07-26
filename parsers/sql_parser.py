"""
Parses .sql files using sqlparse.
Extracts: individual statements, keyword counts (SELECT, JOIN, WHERE, etc.),
line counts, and text chunks for retrieval.
"""
import sqlparse

KEYWORDS_OF_INTEREST = [
    "SELECT", "INSERT", "UPDATE", "DELETE", "JOIN", "LEFT JOIN", "RIGHT JOIN",
    "INNER JOIN", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "UNION",
    "CREATE TABLE", "ALTER TABLE", "DROP TABLE", "WITH",
]


def parse_sql_file(filepath: str, source: str) -> dict:
    result = {
        "filepath": filepath,
        "stats": {
            "line_count": len(source.splitlines()),
            "statement_count": 0,
            "keyword_counts": {k: 0 for k in KEYWORDS_OF_INTEREST},
        },
        "statements": [],
        "chunks": [],
    }

    statements = sqlparse.split(source)
    statements = [s for s in statements if s.strip()]
    result["stats"]["statement_count"] = len(statements)

    upper_source = source.upper()
    for kw in KEYWORDS_OF_INTEREST:
        result["stats"]["keyword_counts"][kw] = upper_source.count(kw)

    for i, stmt in enumerate(statements):
        parsed = sqlparse.parse(stmt)[0]
        stmt_type = parsed.get_type()
        result["statements"].append({
            "index": i,
            "type": stmt_type,
            "text": stmt.strip(),
        })
        result["chunks"].append({
            "text": f"SQL statement #{i+1} ({stmt_type}) in {filepath}:\n{stmt.strip()[:2000]}",
            "metadata": {"filepath": filepath, "type": "sql_statement", "stmt_index": i},
        })

    return result