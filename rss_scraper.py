"""
rss_scraper.py — Crypto market RSS scraper + full-text extractor
Dependencies: feedparser, requests, beautifulsoup4
"""

import feedparser
import requests
import logging
import sys
from bs4 import BeautifulSoup

from db_manager import init_db, insert_article

LOG_PATH = "system.log"

logger = logging.getLogger("rss_scraper")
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

RSS_FEEDS = [
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://cointelegraph.com/rss",
]

REQUEST_TIMEOUT = 15

REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_full_content(url: str) -> str | None:
    try:
        response = requests.get(
            url,
            headers=REQUEST_HEADERS,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding

        soup = BeautifulSoup(response.text, "html.parser")

        article_tag = soup.find("article")
        if article_tag:
            text = article_tag.get_text(separator="\n", strip=True)
            if len(text) > 100:
                logger.info("Full-text extracted (article tag): %s", url)
                return text

        main_tag = soup.find("main")
        if main_tag:
            text = main_tag.get_text(separator="\n", strip=True)
            if len(text) > 100:
                logger.info("Full-text extracted (main tag): %s", url)
                return text

        body_tag = soup.find("body")
        if body_tag:
            for tag in body_tag.find_all(["script", "style", "nav", "header", "footer", "aside"]):
                tag.decompose()
            text = body_tag.get_text(separator="\n", strip=True)
            if len(text) > 100:
                logger.info("Full-text extracted (body tag): %s", url)
                return text

        logger.warning("Full-text too short, failed: %s", url)
        return None

    except requests.Timeout:
        logger.warning("Full-text timeout: %s", url)
        return None
    except requests.HTTPError as e:
        logger.warning("Full-text HTTP error [%s]: %s", url, e)
        return None
    except requests.RequestException as e:
        logger.warning("Full-text network error [%s]: %s", url, e)
        return None
    except Exception as e:
        logger.warning("Full-text unknown error [%s]: %s", url, e)
        return None


def parse_entry(entry) -> dict:
    title = entry.get("title", "Untitled")
    link = entry.get("link", "")
    published_date = entry.get("published", "")
    summary = entry.get("summary", "")
    if summary:
        summary_soup = BeautifulSoup(summary, "html.parser")
        summary = summary_soup.get_text(separator="\n", strip=True)
    return {
        "title": title,
        "link": link,
        "published_date": published_date,
        "summary": summary,
    }


def fetch_feed(url: str) -> list:
    try:
        feed = feedparser.parse(url)
        if feed.bozo and feed.bozo_exception:
            logger.warning("RSS feed parse warning [%s]: %s", url, feed.bozo_exception)
        entries = feed.entries
        logger.info("RSS feed parsed: %s, %d entries", url, len(entries))
        return entries
    except Exception as e:
        logger.error("RSS feed parse failed [%s]: %s", url, e)
        return []


def scrape_all():
    logger.info("=" * 50 + " Scrape task started " + "=" * 50)

    total_fetched = 0
    total_new = 0
    total_skipped = 0
    total_failed = 0

    for feed_url in RSS_FEEDS:
        logger.info("Fetching feed: %s", feed_url)
        entries = fetch_feed(feed_url)

        for entry in entries:
            total_fetched += 1
            try:
                article = parse_entry(entry)

                if not article["link"]:
                    logger.warning("Article has no link, skipping: %s", article["title"])
                    total_failed += 1
                    continue

                full_content = fetch_full_content(article["link"])
                content = full_content if full_content else article["summary"]

                if full_content:
                    logger.info("Stored with full text: %s", article["title"])
                else:
                    logger.info("Full text unavailable, stored with summary: %s", article["title"])

                result = insert_article(
                    article["title"],
                    article["link"],
                    article["published_date"],
                    content,
                )

                if result > 0:
                    total_new += 1
                else:
                    total_skipped += 1

            except Exception as e:
                logger.error("Unknown error processing article: %s", e)
                total_failed += 1

    logger.info(
        "Scrape complete | fetched:%d inserted:%d skipped(dup):%d failed:%d",
        total_fetched, total_new, total_skipped, total_failed,
    )


if __name__ == "__main__":
    init_db()
    scrape_all()
