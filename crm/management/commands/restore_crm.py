import tempfile
import shutil
import zipfile
from pathlib import Path
from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from crm.models import Employee, Project, Customer, Category, Stage, Audit, Bill


class Command(BaseCommand):
    help = (
        "Restore a trusted PropNexus archive into a freshly migrated, empty instance."
    )

    def add_arguments(self, parser):
        parser.add_argument("archive")

    def handle(self, archive, **options):
        root = settings.MEDIA_ROOT
        if any(
            m.objects.exists() for m in (Employee, Project, Customer, Audit, Bill)
        ) or (root.exists() and any(root.iterdir())):
            raise CommandError("Restore requires a fresh empty instance.")
        installed = []
        try:
            with (
                zipfile.ZipFile(archive) as source,
                tempfile.TemporaryDirectory() as directory,
                transaction.atomic(),
            ):
                manifest = (
                    "propnexus.json"
                    if "propnexus.json" in source.namelist()
                    else "estate.json"
                )
                fixture = Path(directory) / manifest
                fixture.write_bytes(source.read(manifest))
                for name in source.namelist():
                    if name == manifest:
                        continue
                    if (
                        not name.startswith("private/")
                        or ".." in name
                        or "\\" in name
                        or ":" in name
                    ):
                        raise CommandError("Invalid archive path.")
                    path = (root / name[8:]).resolve()
                    path.relative_to(root.resolve())
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with source.open(name) as reader, path.open("xb") as writer:
                        installed.append(path)
                        shutil.copyfileobj(reader, writer)
                Category.objects.all().delete()
                Stage.objects.all().delete()
                call_command("loaddata", str(fixture))
        except Exception:
            for path in installed:
                path.unlink(missing_ok=True)
            raise
