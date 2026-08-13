"""SQLite 영구 저장소 모듈

raw_news: 수집 직후 원본 데이터 (수집 시각, 소스, 수집 방법 포함)
clean_news: 정제된 데이터 (요약/분석 대상)
insights: analyze 명령 결과 저장
"""
import sqlite3
import os
from contextlib import contextmanager
from datetime import datetime


SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name TEXT NOT NULL,
    fetch_method TEXT NOT NULL,          -- 'rss' or 'crawl'
    title TEXT,
    link TEXT UNIQUE,
    description TEXT,
    published_at TEXT,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clean_news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    link TEXT UNIQUE NOT NULL,
    content TEXT NOT NULL,
    category TEXT,
    published_date TEXT,               -- YYYY-MM-DD 정규화
    sentiment TEXT,                     -- 긍정/부정/중립 (보너스)
    summary TEXT,
    summarized_at TEXT,
    cleaned_at TEXT NOT NULL,
    FOREIGN KEY (raw_id) REFERENCES raw_news(id)
);

CREATE TABLE IF NOT EXISTS insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date_from TEXT,
    date_to TEXT,
    category TEXT,
    news_count INTEGER,
    trends TEXT,
    keywords TEXT,
    common_and_diff TEXT,
    implications TEXT,
    raw_response TEXT,
    created_at TEXT NOT NULL
);
"""


def get_db_path(config: dict) -> str:
    path = config["storage"]["path"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


@contextmanager
def get_connection(config: dict):
    conn = sqlite3.connect(get_db_path(config))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _column_exists(conn, table: str, column: str) -> bool:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return any(row["name"] == column for row in cur.fetchall())


def _migrate(conn):
    """CREATE TABLE IF NOT EXISTS는 기존 테이블의 컬럼을 추가해주지 않으므로,
    이전 스키마로 이미 생성된 DB 파일을 위한 최소한의 마이그레이션.
    """
    if not _column_exists(conn, "insights", "common_and_diff"):
        conn.execute("ALTER TABLE insights ADD COLUMN common_and_diff TEXT")


def init_db(config: dict):
    with get_connection(config) as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


def insert_raw_news(conn, source_name, fetch_method, title, link, description, published_at):
    """중복(link 기준)이면 None 반환, 아니면 새 raw_id 반환"""
    cur = conn.cursor()
    try:
        cur.execute(
            """INSERT INTO raw_news (source_name, fetch_method, title, link, description, published_at, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (source_name, fetch_method, title, link, description, published_at,
             datetime.now().isoformat()),
        )
        return cur.lastrowid
    except sqlite3.IntegrityError:
        return None  # 이미 존재하는 link (skip)


def raw_exists(conn, link) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM raw_news WHERE link = ?", (link,))
    return cur.fetchone() is not None


def upsert_clean_news(conn, raw_id, title, link, content, category, published_date, policy="skip"):
    cur = conn.cursor()
    cur.execute("SELECT id FROM clean_news WHERE link = ?", (link,))
    existing = cur.fetchone()

    if existing and policy == "skip":
        return None
    if existing and policy == "upsert":
        cur.execute(
            """UPDATE clean_news SET title=?, content=?, category=?, published_date=?, cleaned_at=?
               WHERE link=?""",
            (title, content, category, published_date, datetime.now().isoformat(), link),
        )
        return existing["id"]

    cur.execute(
        """INSERT INTO clean_news (raw_id, title, link, content, category, published_date, cleaned_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (raw_id, title, link, content, category, published_date, datetime.now().isoformat()),
    )
    return cur.lastrowid


def fetch_clean_news(conn, status=None, category=None, date_from=None, date_to=None, limit=None):
    query = "SELECT * FROM clean_news WHERE 1=1"
    params = []

    if status == "unsummarized":
        query += " AND (summary IS NULL OR summary = '')"
    elif status == "summarized":
        query += " AND summary IS NOT NULL AND summary != ''"

    if category:
        query += " AND category = ?"
        params.append(category)
    if date_from:
        query += " AND published_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND published_date <= ?"
        params.append(date_to)

    query += " ORDER BY published_date DESC"
    if limit:
        query += " LIMIT ?"
        params.append(limit)

    cur = conn.cursor()
    cur.execute(query, params)
    return cur.fetchall()


def update_summary(conn, news_id, summary):
    conn.execute(
        "UPDATE clean_news SET summary=?, summarized_at=? WHERE id=?",
        (summary, datetime.now().isoformat(), news_id),
    )


def update_sentiment(conn, news_id, sentiment):
    conn.execute("UPDATE clean_news SET sentiment=? WHERE id=?", (sentiment, news_id))


def insert_insight(conn, date_from, date_to, category, news_count, trends, keywords,
                    common_and_diff, implications, raw_response):
    conn.execute(
        """INSERT INTO insights
           (date_from, date_to, category, news_count, trends, keywords,
            common_and_diff, implications, raw_response, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (date_from, date_to, category, news_count, trends, keywords,
         common_and_diff, implications, raw_response, datetime.now().isoformat()),
    )