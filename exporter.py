"""데이터 내보내기 모듈: CSV, JSONL, Excel 지원 (요구사항: 최소 2개 이상)"""
import csv
import json
import logging
from datetime import datetime

from openpyxl import Workbook

logger = logging.getLogger("news_pipeline")

FIELDS = ["id", "title", "link", "category", "published_date", "sentiment", "summary"]


def _rows_to_dicts(rows):
    return [{k: row[k] for k in FIELDS if k in row.keys()} for row in rows]


def export_csv(rows, out_dir="exports") -> str:
    path = f"{out_dir}/news_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    dicts = _rows_to_dicts(rows)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(dicts)
    logger.info(f"CSV 내보내기 완료: {path} ({len(dicts)}건)")
    return path


def export_jsonl(rows, out_dir="exports") -> str:
    path = f"{out_dir}/news_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
    dicts = _rows_to_dicts(rows)
    with open(path, "w", encoding="utf-8") as f:
        for d in dicts:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    logger.info(f"JSONL 내보내기 완료: {path} ({len(dicts)}건)")
    return path


def export_excel(rows, out_dir="exports") -> str:
    path = f"{out_dir}/news_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    dicts = _rows_to_dicts(rows)

    wb = Workbook()
    ws = wb.active
    ws.title = "news"
    ws.append(FIELDS)
    for d in dicts:
        ws.append([d.get(f, "") for f in FIELDS])
    wb.save(path)
    logger.info(f"Excel 내보내기 완료: {path} ({len(dicts)}건)")
    return path


EXPORTERS = {
    "csv": export_csv,
    "jsonl": export_jsonl,
    "excel": export_excel,
}
