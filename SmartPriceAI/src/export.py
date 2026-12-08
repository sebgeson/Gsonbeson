"""Portable observation export for Sheets import; no remote writes."""
import csv
from io import StringIO

FIELDS = ("observed_at","retailer","product_id","price","currency","shipping","fees","in_stock","vat_included","direct_verified","url")

def safe_cell(value):
    if value is None:
        return ""
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):
        return "'" + value
    return value

def sheet_rows(observations):
    return [list(FIELDS)] + [[safe_cell(row.get(k)) for k in FIELDS] for row in observations]

def export_csv(observations):
    out = StringIO()
    csv.writer(out).writerows(sheet_rows(observations))
    return out.getvalue()
