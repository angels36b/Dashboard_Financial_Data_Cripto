import os
import feedparser
import email.utils
from datetime import datetime
from pathlib import Path
from app.database.db_manager import save_news

RSS_FEEDS = {
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Yahoo_Macro": "https://finance.yahoo.com/news/rssindex"
}

def _get_fixture_path(filename: str) -> Path:
    """Localiza automáticamente la carpeta backend/data/fixtures/ sin importar la profundidad."""
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "data" / "fixtures" / filename
        if candidate.exists():
            return candidate
    return Path(__file__).resolve().parents[2] / "data" / "fixtures" / filename

FIXTURE_PATH = _get_fixture_path("news_sample.xml")

KEYWORDS = ["solana", "bitcoin", "crypto", "fed", "inflation", "rate", "sec", "war", "etf"]
HIGH_IMPACT_WORDS = ["war", "crash", "sec", "fed", "inflation", "hack"]

def evaluate_impact(headline):
    headline_lower = headline.lower()
    if any(word in headline_lower for word in HIGH_IMPACT_WORDS):
        return "high"
    elif any(word in headline_lower for word in KEYWORDS):
        return "medium"
    return "low"

def format_rss_date(rss_date_string):
    """Converts messy RSS dates into a clean 'YYYY-MM-DD HH:MM UTC' format"""
    try:
        parsed_tuple = email.utils.parsedate_tz(rss_date_string)
        if parsed_tuple:
            dt = datetime.fromtimestamp(email.utils.mktime_tz(parsed_tuple))
            return dt.strftime("%Y-%m-%d %H:%M UTC")
        return rss_date_string
    except Exception:
        return "Recent"

def fetch_and_filter_news(persist: bool = True):
    data_mode = os.getenv("DATA_MODE", "online").lower()
    relevant_news = []

    sources = {"CoinDesk_Offline": str(FIXTURE_PATH)} if data_mode == "offline" else RSS_FEEDS

    for source_name, target in sources.items():
        try:
            feed = feedparser.parse(target)
            for entry in feed.entries[:20]:
                title = entry.title

                if any(keyword in title.lower() for keyword in KEYWORDS):
                    impact = evaluate_impact(title)
                    raw_date = entry.get('published', entry.get('updated', 'Unknown Date'))
                    clean_date = format_rss_date(raw_date)

                    relevant_news.append({
                        "source": source_name,
                        "headline": title,
                        "impact": impact,
                        "date": clean_date
                    })
        except Exception as e:
            print(f" Error with {source_name}: {e}")

    if relevant_news and persist:
        saved_count = save_news(relevant_news)
        print(f"Saved {saved_count} new articles to the database")

    return relevant_news

if __name__ == "__main__":
    print("🚀 Init SCRIPT: Data Agent Online.")
    news = fetch_and_filter_news(persist=True)
    for item in news:
        impact_icon = "🔴" if item['impact'] == 'high' else "🟡" if item['impact'] == 'medium' else "🔵"
        print(f"  {impact_icon} [{item['date']}] [{item['source']}] {item['headline']}")
    print("\n PRUEBA TERMINADA.")
