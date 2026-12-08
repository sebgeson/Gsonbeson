"""Transport-independent Sheets export. Destination and credentials stay outside the repository."""
from src.export import FIELDS, sheet_rows

HEADERS = tuple(FIELDS) + ("delivery_method",)

def export_observations(rows, read_header, append_raw):
    if tuple(read_header()) != HEADERS:
        raise ValueError("Unexpected observation schema")
    rows = list(rows)
    if not rows:
        return 0
    values = sheet_rows(rows)
    # sheet_rows includes the header; preserve identifiers as strings.
    if tuple(values[0]) != tuple(FIELDS):
        raise ValueError("Unexpected export schema")
    payload = [list(v) + [str(r.get("delivery_method") or "")] for v,r in zip(values[1:],rows)]
    append_raw(payload)
    return len(payload)
