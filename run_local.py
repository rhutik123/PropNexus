"""Launch the loopback-only CRM with expiry and daily backups."""
import logging
import os
import threading
from pathlib import Path

os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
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
            if not any((settings.BASE_DIR/"backups").glob(f"estate-{today}-*.zip")):
                call_command("snapshot_crm")
        except Exception:
            logging.exception("Local maintenance failed")
        finally:
            close_old_connections()
        threading.Event().wait(60)

if __name__ == "__main__":
    call_command("migrate",interactive=False)
    threading.Thread(target=maintain,daemon=True).start()
    call_command("runserver","127.0.0.1:8000",use_reloader=False)
