"""
Parses .pbix (Power BI) files using the PBIXRay library.
Extracts: table names, DAX measures, Power Query (M) code, and basic
metadata -- all without needing Power BI installed.
"""


def parse_pbix_file(filepath: str) -> dict:
    result = {
        "filepath": filepath,
        "stats": {"table_count": 0, "measure_count": 0, "power_query_count": 0},
        "chunks": [],
        "parse_error": None,
    }

    try:
        from pbixray import PBIXRay
        model = PBIXRay(filepath)
    except Exception as e:
        result["parse_error"] = str(e)
        return result

    # Tables in the data model
    try:
        tables = list(model.tables)
        result["stats"]["table_count"] = len(tables)
        result["chunks"].append({
            "text": f"Power BI file {filepath} contains these tables: {', '.join(tables)}",
            "metadata": {"filepath": filepath, "type": "pbix_tables"},
        })
    except Exception:
        pass

    # DAX measures (the calculated metrics -- e.g. "Total Sales = SUM(...)")
    try:
        measures_df = model.dax_measures
        result["stats"]["measure_count"] = len(measures_df)
        for _, row in measures_df.iterrows():
            name = row.get("Name", "unknown")
            table = row.get("TableName", "unknown")
            expression = row.get("Expression", "")
            result["chunks"].append({
                "text": f"DAX measure `{name}` (table: {table}) in {filepath}:\n{expression}",
                "metadata": {"filepath": filepath, "type": "dax_measure", "name": name},
            })
    except Exception:
        pass

    # Power Query (M) code -- the data transformation steps
    try:
        pq_df = model.power_query
        result["stats"]["power_query_count"] = len(pq_df)
        for _, row in pq_df.iterrows():
            table = row.get("TableName", "unknown")
            expression = row.get("Expression", "")
            result["chunks"].append({
                "text": f"Power Query for table `{table}` in {filepath}:\n{expression[:2000]}",
                "metadata": {"filepath": filepath, "type": "power_query", "table": table},
            })
    except Exception:
        pass

    return result