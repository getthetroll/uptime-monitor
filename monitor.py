"""
Uptime Monitor
Checks URLs from config.json every 5 minutes, sends Telegram alerts on status changes.
Logs response times to uptime.log.
"""

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# File logger for uptime.log
file_handler = logging.FileHandler("uptime.log")
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
)
logging.getLogger().addHandler(file_handler)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "300"))  # 5 minutes
REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "10"))

CONFIG_FILE = Path("config.json")
TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"


def load_config() -> list[dict]:
    """Load URL config. Each entry: {name, url, expected_status (optional)}."""
    if not CONFIG_FILE.exists():
        # Create example config
        example = [
            {"name": "Example Site", "url": "https://example.com", "expected_status": 200},
            {"name": "GitHub", "url": "https://github.com", "expected_status": 200},
        ]
        CONFIG_FILE.write_text(json.dumps(example, indent=2))
        logger.info(f"Created example {CONFIG_FILE}. Edit it and restart.")
    return json.loads(CONFIG_FILE.read_text())


def send_telegram_alert(text: str) -> bool:
    """Send alert to configured Telegram chat."""
    if not BOT_TOKEN or not CHAT_ID:
        logger.warning("Telegram not configured — skipping alert")
        return False

    url = f"{TELEGRAM_API}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
    }
    try:
        resp = requests.post(url, json=payload, timeout=10)
        return resp.status_code == 200
    except requests.RequestException as e:
        logger.error(f"Failed to send Telegram message: {e}")
        return False


def check_url(entry: dict) -> dict:
    """
    Check a single URL. Returns result dict with:
    - name, url, up (bool), status_code, response_time_ms, error
    """
    url = entry["url"]
    name = entry.get("name", url)
    expected_status = entry.get("expected_status", 200)
    result = {
        "name": name,
        "url": url,
        "expected_status": expected_status,
        "up": False,
        "status_code": None,
        "response_time_ms": None,
        "error": None,
    }

    start = time.monotonic()
    try:
        resp = requests.get(
            url,
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "UptimeMonitor/1.0"},
            allow_redirects=True,
        )
        elapsed_ms = (time.monotonic() - start) * 1000
        result["status_code"] = resp.status_code
        result["response_time_ms"] = round(elapsed_ms, 1)
        result["up"] = resp.status_code == expected_status
        if not result["up"]:
            result["error"] = f"Expected {expected_status}, got {resp.status_code}"

    except requests.Timeout:
        elapsed_ms = (time.monotonic() - start) * 1000
        result["response_time_ms"] = round(elapsed_ms, 1)
        result["error"] = f"Timeout after {REQUEST_TIMEOUT}s"
    except requests.ConnectionError as e:
        result["error"] = f"Connection error: {str(e)[:100]}"
    except requests.RequestException as e:
        result["error"] = f"Request error: {str(e)[:100]}"

    return result


def log_result(result: dict) -> None:
    """Write result to uptime.log."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    status = "UP" if result["up"] else "DOWN"
    rt = f"{result['response_time_ms']}ms" if result["response_time_ms"] else "N/A"
    sc = result["status_code"] or "N/A"
    err = f" | ERROR: {result['error']}" if result["error"] else ""

    logger.info(
        f"[{status}] {result['name']} | {result['url']} | "
        f"HTTP {sc} | {rt}{err}"
    )


def format_down_alert(result: dict, downtime_start: str) -> str:
    return (
        f"🔴 <b>DOWN: {result['name']}</b>\n\n"
        f"URL: {result['url']}\n"
        f"Error: {result.get('error', 'Unknown')}\n"
        f"Status: {result['status_code'] or 'No response'}\n"
        f"Time: {downtime_start}"
    )


def format_up_alert(result: dict, downtime_duration: str) -> str:
    rt = f"{result['response_time_ms']}ms" if result["response_time_ms"] else "N/A"
    return (
        f"🟢 <b>RECOVERED: {result['name']}</b>\n\n"
        f"URL: {result['url']}\n"
        f"Response time: {rt}\n"
        f"Downtime: {downtime_duration}"
    )


def format_startup_report(results: list[dict]) -> str:
    lines = ["🤖 <b>Uptime Monitor Started</b>\n"]
    for r in results:
        icon = "✅" if r["up"] else "❌"
        rt = f"{r['response_time_ms']}ms" if r["response_time_ms"] else "N/A"
        lines.append(f"{icon} {r['name']} — {rt}")
    return "\n".join(lines)


def run_checks(
    config: list[dict],
    site_status: dict,
    downtime_starts: dict,
) -> None:
    """
    Run checks for all URLs.
    site_status: {url: bool} — last known up/down state
    downtime_starts: {url: datetime str} — when site went down
    """
    for entry in config:
        url = entry["url"]
        result = check_url(entry)
        log_result(result)

        was_up = site_status.get(url)  # None on first run
        is_up = result["up"]
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        if was_up is None:
            # First check — just record state, no alert
            site_status[url] = is_up
            if not is_up:
                downtime_starts[url] = now_str
            continue

        if was_up and not is_up:
            # Site just went down
            site_status[url] = False
            downtime_starts[url] = now_str
            alert = format_down_alert(result, now_str)
            logger.warning(f"ALERT: {entry.get('name', url)} went DOWN")
            send_telegram_alert(alert)

        elif not was_up and is_up:
            # Site recovered
            site_status[url] = True
            down_since = downtime_starts.pop(url, "unknown")
            # Calculate rough duration
            try:
                down_dt = datetime.strptime(down_since, "%Y-%m-%d %H:%M:%S UTC").replace(
                    tzinfo=timezone.utc
                )
                duration_secs = int((datetime.now(timezone.utc) - down_dt).total_seconds())
                if duration_secs < 60:
                    duration = f"{duration_secs}s"
                elif duration_secs < 3600:
                    duration = f"{duration_secs // 60}m {duration_secs % 60}s"
                else:
                    duration = f"{duration_secs // 3600}h {(duration_secs % 3600) // 60}m"
            except ValueError:
                duration = "unknown"

            alert = format_up_alert(result, duration)
            logger.info(f"RECOVERED: {entry.get('name', url)} is back UP (was down {duration})")
            send_telegram_alert(alert)


def main():
    if not BOT_TOKEN:
        logger.warning("BOT_TOKEN not set — Telegram alerts disabled")
    if not CHAT_ID:
        logger.warning("CHAT_ID not set — Telegram alerts disabled")

    config = load_config()
    logger.info(
        f"Uptime monitor starting — {len(config)} URLs, "
        f"checking every {CHECK_INTERVAL}s"
    )

    site_status: dict[str, bool] = {}
    downtime_starts: dict[str, str] = {}

    # Initial check
    results = []
    for entry in config:
        result = check_url(entry)
        log_result(result)
        results.append(result)
        site_status[entry["url"]] = result["up"]
        if not result["up"]:
            downtime_starts[entry["url"]] = datetime.now(timezone.utc).strftime(
                "%Y-%m-%d %H:%M:%S UTC"
            )

    # Send startup summary
    if BOT_TOKEN and CHAT_ID:
        send_telegram_alert(format_startup_report(results))

    # Main loop
    while True:
        time.sleep(CHECK_INTERVAL)
        logger.info(f"Running checks ({len(config)} URLs)...")
        try:
            run_checks(config, site_status, downtime_starts)
        except Exception as e:
            logger.error(f"Error during check cycle: {e}", exc_info=True)


if __name__ == "__main__":
    main()
