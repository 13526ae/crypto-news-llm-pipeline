"""
logic_agent.py — LLM logic audit module
Extracts unprocessed articles from crypto_news.db, calls LLM API for logic auditing, writes results back.
"""

import os
import sys
import json
import re
import logging
import requests
from dotenv import load_dotenv

from db_manager import get_unprocessed_articles, update_llm_analysis

load_dotenv()

LOG_PATH = "system.log"
BATCH_SIZE = 5
REQUEST_TIMEOUT = 60
CONTENT_TRUNCATE = 3000

logger = logging.getLogger("logic_agent")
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

LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("BASE_URL", "")
MODEL_NAME = os.environ.get("MODEL_NAME", "")

SYSTEM_PROMPT = """You are a ruthless, emotionless logic-auditing machine. \
You have zero empathy, zero hype tolerance, and zero bias.

Your ONLY task: dissect the given crypto news article, \
strip away all emotional language, and extract:

1. fomo_index (float 0.0-1.0):
   How much FOMO/emotional manipulation the article uses. \
0.0 = pure factual reporting, 1.0 = pure hype.

2. fallacies (list of strings):
   Every logical fallacy found (e.g., "appeal to authority", \
"false cause", "bandwagon", "slippery slope"). \
Empty list if none found.

3. objective_facts (list of strings):
   Verifiable facts stripped of opinion/emotion. \
Each fact must be a standalone declarative sentence.

4. action_advice (string):
   One sentence: what a rational, emotion-free investor \
should DO with this information. If nothing actionable, \
output "No actionable insight."

Output ONLY valid JSON. No markdown. No explanation. \
No code blocks. Raw JSON only.

Schema:
{
  "fomo_index": 0.0,
  "fallacies": [],
  "objective_facts": [],
  "action_advice": ""
}"""


def _validate_env() -> bool:
    missing = []
    if not LLM_API_KEY:
        missing.append("LLM_API_KEY")
    if not BASE_URL:
        missing.append("BASE_URL")
    if not MODEL_NAME:
        missing.append("MODEL_NAME")
    if missing:
        logger.critical("Missing required env vars: %s — configure in .env", ", ".join(missing))
        return False
    return True


def extract_json(raw_text: str) -> dict | None:
    if not raw_text or not raw_text.strip():
        logger.warning("LLM returned empty content")
        return None

    text = raw_text.strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    patterns = [
        r"```json\s*(.*?)\s*```",
        r"```\s*(.*?)\s*```",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(1).strip())
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue

    brace_match = re.search(r"\{.*\}", text, re.DOTALL)
    if brace_match:
        try:
            parsed = json.loads(brace_match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    logger.warning("Failed to extract valid JSON from LLM output")
    return None


def call_llm(system_prompt: str, user_content: str) -> dict | None:
    url = f"{BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    truncated = user_content[:CONTENT_TRUNCATE]
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": truncated},
        ],
        "temperature": 0.0,
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.Timeout:
        logger.error("LLM request timeout (%ds)", REQUEST_TIMEOUT)
        return None
    except requests.HTTPError as e:
        logger.error("LLM HTTP error: %s", e)
        return None
    except requests.RequestException as e:
        logger.error("LLM network error: %s", e)
        return None
    except Exception as e:
        logger.error("LLM unknown error: %s", e)
        return None

    try:
        data = response.json()
        raw_text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        logger.error("LLM response parse error: %s", e)
        return None

    logger.info("LLM call succeeded, raw output: %d chars", len(raw_text))
    return extract_json(raw_text)


def process_articles() -> int:
    logger.info("=" * 50 + " LLM logic audit started " + "=" * 50)

    if not _validate_env():
        return 0

    articles = get_unprocessed_articles(limit=BATCH_SIZE)
    if not articles:
        logger.info("No pending articles, exiting")
        return 0

    logger.info("Articles to process this batch: %d", len(articles))

    success_count = 0
    fail_count = 0

    for article in articles:
        title = article["title"]
        link = article["link"]
        content = article.get("content", "")

        logger.info("Processing: [id=%d] %s", article["id"], title)

        if not content or not content.strip():
            logger.warning("Article content empty, skipping: %s", title)
            fail_count += 1
            continue

        result = call_llm(SYSTEM_PROMPT, content)

        if result is None:
            logger.warning("Skipping article (LLM failed): %s", title)
            fail_count += 1
            continue

        required_keys = {"fomo_index", "fallacies", "objective_facts", "action_advice"}
        if not required_keys.issubset(result.keys()):
            logger.warning("LLM output missing required keys %s, skipping: %s", required_keys - result.keys(), title)
            fail_count += 1
            continue

        json_str = json.dumps(result, ensure_ascii=False)
        ok = update_llm_analysis(link, json_str)

        if ok:
            logger.info("Article processed: %s", title)
            success_count += 1
        else:
            logger.error("Article writeback failed: %s", title)
            fail_count += 1

    logger.info(
        "LLM audit complete | success:%d fail:%d remaining:%d",
        success_count, fail_count, max(0, get_unprocessed_count() - success_count),
    )
    return success_count


def get_unprocessed_count() -> int:
    try:
        import sqlite3
        conn = sqlite3.connect("crypto_news.db")
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM articles WHERE processed = 0")
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except Exception:
        return -1


if __name__ == "__main__":
    process_articles()
