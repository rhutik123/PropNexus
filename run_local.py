"""Launch the loopback-only CRM with expiry and daily backups."""

import logging
import os
import threading

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from django.conf import settings
from django.core.management import call_command
from django.db import close_old_connections
from django.utils import timezone


def maintain():
    while True:
        try:
            call_command("expire_reservations")
            today = timezone.localdate().strftime("%Y%m%d")
            if not any(
                (settings.BASE_DIR / "backups").glob(f"propnexus-{today}-*.zip")
            ):
                call_command("snapshot_crm")
        except Exception:
            logging.exception("Local maintenance failed")
        finally:
            close_old_connections()
        threading.Event().wait(60)


def process_bills():
    while True:
        try:
            call_command("process_ocr")
        except Exception:
            logging.exception("Bill extraction failed")
        finally:
            close_old_connections()
        threading.Event().wait(10)


if __name__ == "__main__":
    call_command("migrate", interactive=False)
    threading.Thread(target=process_bills, daemon=True).start()
    threading.Thread(target=maintain, daemon=True).start()
    call_command("runserver", "127.0.0.1:8000", use_reloader=False)
