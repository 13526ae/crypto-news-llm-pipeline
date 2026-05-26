# Crypto News RSS + LLM Pipeline

![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A 24/7 automated pipeline that scrapes crypto news from **any standard RSS feed**, extracts full article text, and runs LLM-powered logic auditing — stripping emotional manipulation, identifying logical fallacies, and extracting objective facts.

## Architecture

```
RSS Sources (configurable)
        │
        ▼
  ┌─────────────┐    Full-text    ┌──────────────┐
  │ rss_scraper │ ──── extract ──►│    SQLite     │
  │    .py      │  (BeautifulSoup)│   database    │
  └─────────────┘                 └──────┬───────┘
                                         │
                                         ▼
                                  ┌──────────────┐
                                  │ logic_agent  │
                                  │     .py      │
                                  │  (LLM API)   │
                                  └──────┬───────┘
                                         │
                                         ▼
                                  Structured JSON
                                  (fomo_index, fallacies,
                                   objective_facts, action_advice)
```

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

Copy the example config and fill in your API credentials:

```bash
cp .env.example .env
```

Edit `.env` with your LLM API key. Compatible with **any OpenAI-format API**:

| Provider | BASE_URL |
|---|---|
| OpenAI | `https://api.openai.com/v1` |
| DeepSeek | `https://api.deepseek.com/v1` |
| OpenRouter | `https://openrouter.ai/api/v1` |
| Ollama (local) | `http://localhost:11434/v1` |

### 3. Configure RSS feeds

Edit the `RSS_FEEDS` list in `rss_scraper.py` to add any standard RSS sources:

```python
RSS_FEEDS = [
    "https://your-feed-url.com/rss",
    "https://another-feed.com/rss",
]
```

Supports any valid RSS 2.0 / Atom feed. No code changes required beyond the URL list.

### 4. Run

```bash
# 24/7 pipeline (runs every 60 minutes)
python main.py

# Single pass (for debugging)
python main.py --once
```

## Project Structure

| File | Role |
|---|---|
| `main.py` | Pipeline orchestrator — schedules RSS scrape + LLM audit loop |
| `rss_scraper.py` | RSS parsing + full-text extraction (feedparser + BeautifulSoup) |
| `logic_agent.py` | LLM logic auditor — outputs structured JSON per article |
| `db_manager.py` | SQLite database layer (articles table) |
| `.env.example` | Environment config template |
| `requirements.txt` | Python dependencies |

> **Generated at runtime** (not tracked in git): `crypto_news.db`, `system.log`, `.env`

## Database Schema

`articles` table:

| Field | Type | Description |
|---|---|---|
| `id` | INTEGER | Auto-increment primary key |
| `title` | TEXT | Article title |
| `link` | TEXT UNIQUE | Article URL (dedup key) |
| `published_date` | TEXT | Publish timestamp |
| `content` | TEXT | Full article text |
| `processed` | INTEGER | 0 = pending, 1 = audited |
| `llm_analysis` | TEXT | LLM JSON output |

## LLM Output Format

Each article is analyzed and stored as structured JSON in `llm_analysis`:

```json
{
  "fomo_index": 0.75,
  "fallacies": ["appeal to authority", "bandwagon"],
  "objective_facts": [
    "Bitcoin ETF recorded $500M net outflows over 6 days",
    "ETF launch was in January 2024"
  ],
  "action_advice": "No actionable insight until outflow trend reverses."
}
```

| Field | Type | Description |
|---|---|---|
| `fomo_index` | float 0.0-1.0 | Emotional manipulation score. 0 = pure facts, 1 = pure hype |
| `fallacies` | list[str] | Logical fallacies detected in the article |
| `objective_facts` | list[str] | Verifiable facts stripped of opinion/emotion |
| `action_advice` | str | One-sentence rational action recommendation |

## How It Works

Each 60-minute cycle:

1. **RSS Scrape** — Fetches all configured feeds, extracts full article text via BeautifulSoup, stores in SQLite (`INSERT OR IGNORE` for dedup)
2. **LLM Audit** — Pulls 5 unprocessed articles per batch, sends to LLM, writes structured analysis back to DB, sleeps 5s to respect rate limits, repeats until queue is empty
3. **Fault Isolation** — RSS failures don't block LLM processing; single article failures don't block the next; the main loop never dies

## License

[MIT](LICENSE)
