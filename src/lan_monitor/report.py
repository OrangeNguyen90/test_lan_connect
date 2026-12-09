"""UTF-8 CSV readable in Excel, with formula-injection protection."""
import csv
from pathlib import Path


def export_csv(path: Path, rows) -> None:
    def safe(value):
        text = "" if value is None else str(value)
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text

    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["IP", "Tên PC", "Địa chỉ MAC", "Trạng thái", "Lần cuối online (giờ PC)", "Cập nhật (giờ PC)"])
        writer.writerows([[safe(value) for value in row] for row in rows])
