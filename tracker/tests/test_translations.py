import gettext
import io

from django.test import SimpleTestCase

from tracker.translations import MoWriter, PoCatalog, PoSyntaxError

SAMPLE_PO = r'''
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\n"
"Plural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && "
"n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\n"

# A comment is ignored.
msgid "Dashboard"
msgstr "Обзор"

msgid "Say \"hi\""
msgstr "Скажи "
"\"привет\""

#, fuzzy
msgid "Not ready"
msgstr "Не готово"

msgid "Untranslated"
msgstr ""

msgctxt "month"
msgid "May"
msgstr "Май"

msgid "%(count)s transaction"
msgid_plural "%(count)s transactions"
msgstr[0] "%(count)s операция"
msgstr[1] "%(count)s операции"
msgstr[2] "%(count)s операций"
'''


def load(po_text):
    catalog = PoCatalog.parse(po_text)
    return catalog, gettext.GNUTranslations(io.BytesIO(MoWriter(catalog).to_bytes()))


class PoCatalogTests(SimpleTestCase):
    def test_parses_entries_and_header(self):
        catalog = PoCatalog.parse(SAMPLE_PO)
        self.assertIn("Plural-Forms", catalog.header.msgstr)
        self.assertEqual(len(catalog.messages()), 6)
        self.assertEqual(catalog.lookup('Say "hi"').msgstr, 'Скажи "привет"')
        self.assertEqual(catalog.lookup("May", msgctxt="month").msgstr, "Май")

    def test_only_finished_translations_are_compiled(self):
        catalog = PoCatalog.parse(SAMPLE_PO)
        compiled = {entry.msgid for entry in catalog.compilable()}
        self.assertNotIn("Not ready", compiled)
        self.assertNotIn("Untranslated", compiled)
        self.assertIn("Dashboard", compiled)

    def test_detects_duplicates(self):
        catalog = PoCatalog.parse('msgid "A"\nmsgstr "1"\n\nmsgid "A"\nmsgstr "2"\n')
        self.assertEqual(catalog.duplicates(), ["A"])

    def test_rejects_broken_lines(self):
        with self.assertRaises(PoSyntaxError) as ctx:
            PoCatalog.parse('msgid "A"\nmsgstr nonsense\n')
        self.assertEqual(ctx.exception.line_number, 2)


class MoWriterTests(SimpleTestCase):
    """The compiled bytes must be readable by Python's own gettext module."""

    def test_singular_and_context_messages(self):
        _, translations = load(SAMPLE_PO)
        self.assertEqual(translations.gettext("Dashboard"), "Обзор")
        self.assertEqual(translations.pgettext("month", "May"), "Май")
        self.assertEqual(translations.gettext("Not ready"), "Not ready")

    def test_russian_plural_forms(self):
        _, translations = load(SAMPLE_PO)
        forms = {
            n: translations.ngettext("%(count)s transaction", "%(count)s transactions", n) % {"count": n}
            for n in (1, 3, 5, 11, 21, 22)
        }
        self.assertEqual(forms[1], "1 операция")
        self.assertEqual(forms[3], "3 операции")
        self.assertEqual(forms[5], "5 операций")
        self.assertEqual(forms[11], "11 операций")
        self.assertEqual(forms[21], "21 операция")
        self.assertEqual(forms[22], "22 операции")
