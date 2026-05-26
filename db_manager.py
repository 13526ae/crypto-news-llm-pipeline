"""
db_manager.py — Crypto news database manager
Database: crypto_news.db (SQLite)
Table: articles
"""

import sqlite3
import logging
import sys
import json

DB_PATH = "crypto_news.db"
LOG_PATH = "system.log"

logger = logging.getLogger("db_manager")
logger.setLevel(logging.INFO)
logger.handlers.clear()

fh = logging.FileHandler(LOG_PATH, mode="a", encoding="utf-8")
fh.setLevel(logging.INFO)

ch = logging.StreamHandler(sys.stdout)
ch.setLevel(logging.INFO)

formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
fh.setFormatter(formatter)
ch.setFormatter(formatter)

logger.addHandler(fh)
logger.addHandler(ch)


def _get_connection():
    return sqlite3.connect(DB_PATH)


def init_db():
    try:
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS articles (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                title           TEXT,
                link            TEXT UNIQUE,
                published_date  TEXT,
                content         TEXT,
                processed       INTEGER DEFAULT 0,
                llm_analysis    TEXT
            )
        """)
        conn.commit()
        conn.close()
        logger.info("Database initialized: %s", DB_PATH)
    except sqlite3.Error as e:
        logger.error("Database init failed: %s", e)


def insert_article(title: str, link: str, published_date: str, content: str) -> int:
    try:
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR IGNORE INTO articles (title, link, published_date, content) VALUES (?, ?, ?, ?)",
            (title, link, published_date, content),
        )
        conn.commit()
        rowcount = cursor.rowcount
        conn.close()
        if rowcount > 0:
            logger.info("New article inserted: %s", title)
        else:
            logger.info("Article exists, skipped: %s", link)
        return rowcount
    except sqlite3.Error as e:
        logger.error("Insert failed [%s]: %s", link, e)
        return 0


def get_unprocessed_articles(limit: int = 0) -> list:
    try:
        conn = _get_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        sql = "SELECT * FROM articles WHERE processed = 0"
        if limit > 0:
            sql += f" LIMIT {int(limit)}"
        cursor.execute(sql)
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        logger.info("Found %d unprocessed articles", len(rows))
        return rows
    except sqlite3.Error as e:
        logger.error("Query unprocessed failed: %s", e)
        return []


def update_llm_analysis(link: str, analysis_json: str) -> bool:
    try:
        json.loads(analysis_json)
    except (json.JSONDecodeError, TypeError) as e:
        logger.error("llm_analysis is not valid JSON [%s]: %s", link, e)
        return False

    try:
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE articles SET llm_analysis = ?, processed = 1 WHERE link = ?",
            (analysis_json, link),
        )
        conn.commit()
        updated = cursor.rowcount
        conn.close()
        if updated > 0:
            logger.info("LLM analysis updated: %s", link)
        else:
            logger.warning("Article not found, cannot update: %s", link)
        return updated > 0
    except sqlite3.Error as e:
        logger.error("LLM analysis update failed [%s]: %s", link, e)
        return False


if __name__ == "__main__":
    init_db()
    insert_article(
        title="Test Article - Bitcoin Hits New ATH",
        link="https://example.com/test-article-001",
        published_date="2025-05-26T12:00:00Z",
        content="This is a test article body for verifying database write functionality.",
    )
    articles = get_unprocessed_articles()
    for a in articles:
        logger.info("Unprocessed: [id=%d] %s — %s", a["id"], a["title"], a["link"])
