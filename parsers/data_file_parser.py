"""
Parses .csv and .xlsx data files using pandas.
Doesn't try to understand every value -- just extracts the SCHEMA
(column names, data types) and basic stats (row/column counts), so the
chatbot can answer things like "what columns does the sales data have"
without loading huge datasets into the LLM's context.
"""
import os
import pandas as pd


def _describe_dataframe(df, filepath: str, sheet_name: str = None) -> dict:
    label = f"{filepath}" + (f" (sheet: {sheet_name})" if sheet_name else "")
    columns_info = [
        {"name": col, "dtype": str(df[col].dtype), "null_count": int(df[col].isnull().sum())}
        for col in df.columns
    ]
    stats = {
        "row_count": len(df),
        "column_count": len(df.columns),
        "columns": columns_info,
    }
    column_summary = ", ".join(f"{c['name']} ({c['dtype']})" for c in columns_info)
    chunk = {
        "text": f"Data file {label} has {stats['row_count']} rows and "
                f"{stats['column_count']} columns. Columns: {column_summary}",
        "metadata": {"filepath": filepath, "type": "data_schema", "sheet": sheet_name or "(csv)"},
    }
    return stats, chunk


def parse_data_file(filepath: str) -> dict:
    result = {
        "filepath": filepath,
        "stats": {"sheets": {}},
        "chunks": [],
        "parse_error": None,
    }

    ext = os.path.splitext(filepath)[1].lower()

    try:
        if ext == ".csv":
            df = pd.read_csv(filepath, nrows=100000)  # cap rows read for very large files
            stats, chunk = _describe_dataframe(df, filepath)
            result["stats"]["sheets"]["(csv)"] = stats
            result["chunks"].append(chunk)

        elif ext in (".xlsx", ".xls"):
            sheets = pd.read_excel(filepath, sheet_name=None, nrows=100000)
            for sheet_name, df in sheets.items():
                stats, chunk = _describe_dataframe(df, filepath, sheet_name)
                result["stats"]["sheets"][sheet_name] = stats
                result["chunks"].append(chunk)

    except Exception as e:
        result["parse_error"] = str(e)

    return result