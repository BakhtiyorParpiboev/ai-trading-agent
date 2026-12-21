"""Publish due setup review notifications to the database inbox.

With --telegram, each newly published notification is also delivered to the
Telegram chat configured via TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID. The local
inbox and stdout JSON output are unchanged so existing consumers keep working.
Use --test-ping to send a single test message without touching the database.
"""

import json
import time

from django.core.management.base import BaseCommand, CommandError

from market.setup_notifications import publish_due
from market.telegram_notify import TelegramError, deliver_notification, send_message


class Command(BaseCommand):
    help = "Publish due setup review notifications to the local inbox and print each new notification."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Check for due notifications every second.")
        parser.add_argument("--telegram", action="store_true",
                            help="Also deliver each published notification to Telegram.")
        parser.add_argument("--test-ping", action="store_true",
                            help="Send one Telegram test message and exit (no database access).")

    def handle(self, watch, telegram, test_ping, **options):
        if test_ping:
            try:
                result = send_message(
                    "✅ AI Trading Agent — test signal. Setup review bildirishnomalari "
                    "Telegram botga ulandi."
                )
            except TelegramError as exc:
                raise CommandError(f"Telegram test ping failed: {exc}") from exc
            self.stdout.write(json.dumps({"test_ping": "ok", "message_id": result.get("message_id")}))
            return
        try:
            while True:
                for message in publish_due():
                    self.stdout.write(json.dumps(message))
                    self.stdout.flush()
                    if telegram:
                        try:
                            deliver_notification(message)
                        except TelegramError as exc:
                            self.stderr.write(
                                f"Telegram delivery failed for {message.get('notification_id')}: {exc}"
                            )
                if not watch:
                    return
                time.sleep(1)
        except KeyboardInterrupt:
            return
