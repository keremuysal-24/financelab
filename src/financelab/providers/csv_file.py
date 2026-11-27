import csv
from pathlib import Path


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Return (header columns, rows as raw strings). No validation here."""
    with path.open(newline="", encoding="utf-8-sig") as f:  # -sig strips Excel's BOM
        reader = csv.DictReader(f)
        rows = list(reader)
        return list(reader.fieldnames or []), rows
