"""데이터 정제 모듈

- 필수 필드 검증 (title, link 없으면 스킵)
- 텍스트 정규화 (HTML 태그 제거, 공백 정리)
- 날짜 형식 통일 (YYYY-MM-DD)
- 결측값 처리
"""
import re
import logging
from datetime import datetime
from email.utils import parsedate_to_datetime

logger = logging.getLogger("news_pipeline")


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)          # HTML 태그 제거
    text = re.sub(r"&nbsp;|&amp;|&lt;|&gt;", " ", text)
    text = re.sub(r"\s+", " ", text).strip()      # 중복 공백 정리
    return text


def normalize_date(raw_date: str) -> str:
    """RFC822 등 다양한 포맷 -> YYYY-MM-DD. 파싱 실패 시 오늘 날짜로 대체."""
    if not raw_date:
        return datetime.now().strftime("%Y-%m-%d")
    try:
        dt = parsedate_to_datetime(raw_date)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw_date[:10], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    logger.warning(f"날짜 파싱 실패, 오늘 날짜로 대체: '{raw_date}'")
    return datetime.now().strftime("%Y-%m-%d")


def clean_item(raw_item: dict) -> dict | None:
    """단일 원본 뉴스 아이템을 정제. 필수 필드 누락 시 None 반환 (스킵)."""
    title = normalize_text(raw_item.get("title", ""))
    link = raw_item.get("link", "").strip()

    if not title or not link:
        logger.warning(f"필수 필드 누락으로 스킵: link={link!r}")
        return None

    description = normalize_text(raw_item.get("description", ""))
    content = description if description else title  # 본문 없으면 제목으로 대체(결측값 처리)

    return {
        "title": title,
        "link": link,
        "content": content,
        "published_date": normalize_date(raw_item.get("published_at", "")),
    }
