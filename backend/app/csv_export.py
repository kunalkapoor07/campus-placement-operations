import csv
import io
from collections.abc import Iterable, Sequence

# Spreadsheets may run a cell that starts with one of these as a formula.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(value: object) -> object:
    """Neutralise text that a spreadsheet could execute. Numbers pass through untouched."""
    if value is None:
        return ""
    if isinstance(value, str) and (
        value.startswith(_FORMULA_PREFIXES) or value.lstrip().startswith(_FORMULA_PREFIXES)
    ):
        return "'" + value
    return value


def to_csv(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Every export carries a data_label column so a detached file still says it is synthetic."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([*header, "data_label"])
    for row in rows:
        writer.writerow([*(safe_cell(v) for v in row), "synthetic"])
    return buffer.getvalue()
