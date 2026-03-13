# Uptime Monitor

A lightweight standalone script that checks website availability every 5 minutes and sends Telegram alerts when sites go down or recover.

## Features

- Monitors multiple URLs from `config.json`
- Sends Telegram alert when a site **goes down** or **comes back up**
- Tracks downtime duration and reports it on recovery
- Logs all checks with response times to `uptime.log`
- Sends startup summary showing initial status of all sites
- Configurable check interval and request timeout

## Setup

### 1. Create a Telegram Bot

1. Message [@BotFather](https://t.me/BotFather) → `/newbot`
2. Copy the bot token
3. Get your chat ID by messaging [@userinfobot](https://t.me/userinfobot)
4. Start a conversation with your bot first (send `/start`)

### 2. Configure URLs

Edit `config.json`:
```json
[
  {
    "name": "My Website",
    "url": "https://example.com",
    "expected_status": 200
  },
  {
    "name": "API Server",
    "url": "https://api.myapp.com/health",
    "expected_status": 200
  }
]
```

### 3. Install & Run

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with BOT_TOKEN and CHAT_ID
python monitor.py
```

## Alert Examples

**Down alert:**
```
🔴 DOWN: My Website

URL: https://example.com
Error: Connection error: ...
Status: No response
Time: 2024-01-15 14:32:00 UTC
```

**Recovery alert:**
```
🟢 RECOVERED: My Website

URL: https://example.com
Response time: 243ms
Downtime: 5m 12s
```

## Log Format

`uptime.log` entries:
```
2024-01-15 14:30:00,123 - INFO - [UP] My Website | https://example.com | HTTP 200 | 243.1ms
2024-01-15 14:35:00,456 - WARNING - [DOWN] My Website | https://example.com | HTTP N/A | N/A | ERROR: Connection error
```

## Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `BOT_TOKEN` | required | Telegram bot token |
| `CHAT_ID` | required | Your Telegram chat/user ID |
| `CHECK_INTERVAL` | `300` | Seconds between checks |
| `REQUEST_TIMEOUT` | `10` | Seconds before timeout |

## Deployment

Run as a service for 24/7 monitoring:

```bash
# With screen/tmux
screen -S uptime python monitor.py

# Or as systemd service
sudo nano /etc/systemd/system/uptime-monitor.service
```
