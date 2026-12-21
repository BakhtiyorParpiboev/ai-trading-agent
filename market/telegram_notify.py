"""Deliver setup review notifications to Telegram via the Bot API.

Uses only the standard library (urllib) to match the project's dependency set
(Django, psycopg, python-dotenv). Token and chat id come from the environment,
loaded by settings.py through python-dotenv. Delivery failures raise
TelegramError so callers can decide whether to stop or continue.
"""

import json
import os
from urllib import error, parse, request

API_BASE = "https://api.telegram.org"
DEFAULT_TIMEOUT_S = 15

_STAGE_TITLE = {
    "INITIAL": "🔔 Setup ready for review",
    "REMINDER": "⏰ Setup still awaiting review",
    "FINAL": "⌛ Setup expired",
}


class TelegramError(RuntimeError):
    """A Telegram delivery attempt failed (config, transport, or API error)."""


def credentials(token=None, chat_id=None):
    """Resolve the bot token and chat id from arguments or the environment."""
    token = token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")
    token, chat_id = token.strip(), str(chat_id).strip()
    if not token:
        raise TelegramError("TELEGRAM_BOT_TOKEN is not set.")
    if not chat_id:
        raise TelegramError("TELEGRAM_CHAT_ID is not set.")
    return token, chat_id


def format_notification(record):
    """Render a setup_notifications record dict as a human-readable message."""
    title = _STAGE_TITLE.get(record.get("stage"), "🔔 Setup notification")
    percent = record.get("setup_percent")
    lines = [
        title,
        "",
        f"Instrument: {record.get('instrument', '?')}",
        f"Direction: {record.get('direction', '?')}",
        f"Trigger TF: {record.get('trigger_timeframe', '?')}",
    ]
    if percent is not None:
        lines.append(f"Setup quality: {percent}%")
    lines.extend([
        f"Signal (UTC): {record.get('signal_utc', '?')}",
        f"Due (UTC): {record.get('due_utc', '?')}",
        "",
        record.get("message", ""),
        "",
        f"id: {record.get('notification_id', '?')}",
    ])
    return "\n".join(line for line in lines if line is not None)


def send_message(text, *, token=None, chat_id=None, disable_notification=False,
                 timeout_s=DEFAULT_TIMEOUT_S):
    """Send one text message. Returns the parsed Telegram API result on success."""
    token, chat_id = credentials(token, chat_id)
    url = f"{API_BASE}/bot{token}/sendMessage"
    payload = parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "disable_notification": "true" if disable_notification else "false",
    }).encode("utf-8")
    req = request.Request(url, data=payload, method="POST")
    try:
        with request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise TelegramError(f"Telegram HTTP {exc.code}: {detail}") from exc
    except (error.URLError, TimeoutError, OSError) as exc:
        raise TelegramError(f"Telegram transport error: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise TelegramError("Telegram returned a non-JSON response.") from exc
    if not body.get("ok"):
        raise TelegramError(f"Telegram API error: {body.get('description', body)}")
    return body["result"]


def deliver_notification(record, *, token=None, chat_id=None,
                         disable_notification=False, timeout_s=DEFAULT_TIMEOUT_S):
    """Format and send one setup_notifications record. Returns the API result."""
    return send_message(format_notification(record), token=token, chat_id=chat_id,
                        disable_notification=disable_notification, timeout_s=timeout_s)
