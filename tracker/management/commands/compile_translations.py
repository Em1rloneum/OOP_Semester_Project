"""``manage.py compile_translations`` - build ``.mo`` files from ``.po`` files.

A pure-Python stand-in for Django's ``compilemessages`` (which needs GNU
gettext's ``msgfmt``). Run it after editing ``locale/*/LC_MESSAGES/django.po``.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from tracker.translations import MoWriter, PoCatalog, PoSyntaxError, mo_path_for


def find_po_files() -> list[Path]:
    files = []
    for folder in settings.LOCALE_PATHS:
        files.extend(sorted(Path(folder).glob("*/LC_MESSAGES/*.po")))
    return files


class Command(BaseCommand):
    help = "Compile the project's .po translation files into .mo files (no GNU gettext needed)."

    def handle(self, *args, **options):
        po_files = find_po_files()
        if not po_files:
            raise CommandError("No .po files found in LOCALE_PATHS.")
        for po_path in po_files:
            try:
                catalog = PoCatalog.from_file(po_path)
            except PoSyntaxError as exc:
                raise CommandError(str(exc)) from exc
            duplicates = catalog.duplicates()
            if duplicates:
                raise CommandError(f"{po_path}: duplicate messages: {', '.join(map(repr, duplicates))}")
            mo_path = MoWriter(catalog).write(mo_path_for(po_path))
            done = len(catalog.compilable()) - (1 if catalog.header else 0)
            total = len(catalog.messages())
            self.stdout.write(f"{mo_path.relative_to(settings.BASE_DIR)}: {done} of {total} messages translated")
