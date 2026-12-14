import io
import zipfile
from django.utils import timezone

from django.conf import settings
from django.core.management import BaseCommand, call_command
from django.db import connection, transaction
from crm.models import Document, Punch


class Command(BaseCommand):
    help = "Create a private portable archive of CRM data and original files."

    def handle(self, **options):
        folder = settings.BASE_DIR / "backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        target = folder / timezone.localtime().strftime(
            "propnexus-%Y%m%d-%H%M%S-%f.zip"
        )
        temp = target.with_suffix(".partial")
        try:
            with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED) as archive:
                with transaction.atomic():
                    if connection.vendor == "postgresql":
                        with connection.cursor() as cursor:
                            cursor.execute(
                                "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"
                            )
                    data = io.StringIO()
                    call_command(
                        "dumpdata", "crm", "otp_totp", natural_foreign=True, stdout=data
                    )
                    archive.writestr("propnexus.json", data.getvalue())
                    names = list(Document.objects.values_list("file", flat=True))
                    names.extend(Punch.objects.values_list("photo", flat=True))
                for name in set(names):
                    source = (settings.MEDIA_ROOT / name).resolve()
                    source.relative_to(settings.MEDIA_ROOT.resolve())
                    archive.write(source, "private/" + name)
            with zipfile.ZipFile(temp) as archive:
                if archive.testzip():
                    raise OSError("Backup integrity check failed.")
            temp.rename(target)
        finally:
            temp.unlink(missing_ok=True)
        self.stdout.write(str(target))
