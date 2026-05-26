"""
main.py — 24/7 RSS scraping + LLM logic audit pipeline
Usage:
    python main.py          # 24/7 infinite loop
    python main.py --once   # Single pass, for debugging
"""

import sys
import time
import logging
import argparse
import schedule

from db_manager import init_db
from rss_scraper import scrape_all
from logic_agent import process_articles

INTERVAL_MINUTES = 60
BATCH_COOLDOWN = 5
ERROR_COOLDOWN = 10

LOG_PATH = "system.log"

logger = logging.getLogger("main")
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


def run_llm_loop() -> None:
    while True:
        processed = process_articles()
        if processed == 0:
            logger.info("No pending articles, exiting LLM sub-loop")
            break
        logger.info("Processed %d articles, next batch in %ds", processed, BATCH_COOLDOWN)
        time.sleep(BATCH_COOLDOWN)


def run_pipeline() -> None:
    logger.info("=" * 50 + " Pipeline cycle started " + "=" * 50)

    try:
        scrape_all()
    except Exception as e:
        logger.error("RSS scrape phase error: %s", e)

    try:
        run_llm_loop()
    except Exception as e:
        logger.error("LLM audit phase error: %s", e)

    logger.info("=" * 50 + " Pipeline cycle ended " + "=" * 50)


def main():
    parser = argparse.ArgumentParser(description="Crypto News RSS + LLM Pipeline")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    args = parser.parse_args()

    init_db()

    if args.once:
        run_pipeline()
        return

    schedule.every(INTERVAL_MINUTES).minutes.do(run_pipeline)
    run_pipeline()

    logger.info("Pipeline started, running every %d minutes", INTERVAL_MINUTES)

    while True:
        try:
            schedule.run_pending()
            time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Termination signal received (Ctrl+C), shutting down")
            sys.exit(0)
        except Exception as e:
            logger.critical("Critical exception in main loop (process will continue): %s", e)
            time.sleep(ERROR_COOLDOWN)


if __name__ == "__main__":
    main()
