"""Reading and compiling gettext translation catalogues without GNU gettext.

Django's ``compilemessages`` command needs the external ``msgfmt`` program,
which is not installed on most Windows machines. These small classes do the
same job in pure Python so the project can be set up with ``pip`` alone:

* ``PoEntry``   - one translatable message (singular or plural).
* ``PoCatalog`` - parses a ``.po`` file into entries.
* ``MoWriter``  - turns a catalogue into the binary ``.mo`` format that
                  Python's ``gettext`` module (and therefore Django) reads.
"""

from __future__ import annotations

import array
import ast
import struct
from dataclasses import dataclass, field
from pathlib import Path

MO_MAGIC = 0x950412DE
CONTEXT_SEPARATOR = "\x04"


class PoSyntaxError(ValueError):
    """The ``.po`` file is not valid."""

    def __init__(self, path, line_number: int, problem: str):
        super().__init__(f"{path}:{line_number}: {problem}")
        self.line_number = line_number


@dataclass
class PoEntry:
    msgid: str
    msgid_plural: str | None = None
    msgctxt: str | None = None
    msgstr: str = ""
    msgstr_plural: dict[int, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)

    @property
    def is_header(self) -> bool:
        return self.msgid == "" and self.msgctxt is None

    @property
    def is_fuzzy(self) -> bool:
        return "fuzzy" in self.flags

    @property
    def is_translated(self) -> bool:
        if self.msgid_plural is not None:
            return bool(self.msgstr_plural) and all(self.msgstr_plural.values())
        return bool(self.msgstr)

    @property
    def key(self) -> str:
        """The lookup key used inside a ``.mo`` file."""
        if self.msgctxt is not None:
            return f"{self.msgctxt}{CONTEXT_SEPARATOR}{self.msgid}"
        return self.msgid

    def mo_pair(self) -> tuple[bytes, bytes]:
        if self.msgid_plural is not None:
            original = f"{self.key}\0{self.msgid_plural}"
            translated = "\0".join(self.msgstr_plural[i] for i in sorted(self.msgstr_plural))
        else:
            original, translated = self.key, self.msgstr
        return original.encode("utf-8"), translated.encode("utf-8")


def _unquote(text: str, path, line_number: int) -> str:
    text = text.strip()
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        raise PoSyntaxError(path, line_number, f"expected a quoted string, got {text!r}")
    try:
        # A .po string uses the same escapes as a Python string literal.
        return ast.literal_eval(text)
    except (SyntaxError, ValueError) as exc:
        raise PoSyntaxError(path, line_number, f"bad string {text!r}") from exc


class PoCatalog:
    """All entries of one ``.po`` file."""

    def __init__(self, entries: list[PoEntry], path=None):
        self.entries = entries
        self.path = path

    @classmethod
    def from_file(cls, path) -> "PoCatalog":
        path = Path(path)
        return cls.parse(path.read_text(encoding="utf-8"), path=path)

    @classmethod
    def parse(cls, text: str, path=None) -> "PoCatalog":
        entries: list[PoEntry] = []
        current: PoEntry | None = None
        flags: set[str] = set()
        target: tuple[str, int | None] | None = None  # which field a "..." line continues

        def finish():
            nonlocal current
            if current is not None:
                entries.append(current)
            current = None

        for number, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#,"):
                flags |= {flag.strip() for flag in line[2:].split(",") if flag.strip()}
                continue
            if line.startswith("#"):
                continue
            keyword, _, rest = line.partition(" ")
            if line.startswith('"'):
                if current is None or target is None:
                    raise PoSyntaxError(path, number, "string continuation without a keyword")
                value = _unquote(line, path, number)
                name, index = target
                if name == "msgstr_plural":
                    current.msgstr_plural[index] += value
                else:
                    setattr(current, name, getattr(current, name) + value)
            elif keyword == "msgctxt":
                finish()
                current = PoEntry(msgid="", msgctxt=_unquote(rest, path, number), flags=flags)
                flags, target = set(), ("msgctxt", None)
            elif keyword == "msgid":
                if current is None or current.msgid or target != ("msgctxt", None):
                    finish()
                    current = PoEntry(msgid="", flags=flags)
                    flags = set()
                current.msgid = _unquote(rest, path, number)
                target = ("msgid", None)
            elif keyword == "msgid_plural" and current is not None:
                current.msgid_plural = _unquote(rest, path, number)
                target = ("msgid_plural", None)
            elif keyword == "msgstr" and current is not None:
                current.msgstr = _unquote(rest, path, number)
                target = ("msgstr", None)
            elif keyword.startswith("msgstr[") and keyword.endswith("]") and current is not None:
                try:
                    index = int(keyword[7:-1])
                except ValueError as exc:
                    raise PoSyntaxError(path, number, f"bad plural index in {keyword!r}") from exc
                current.msgstr_plural[index] = _unquote(rest, path, number)
                target = ("msgstr_plural", index)
            else:
                raise PoSyntaxError(path, number, f"unexpected line {raw!r}")
        finish()
        return cls(entries, path=path)

    @property
    def header(self) -> PoEntry | None:
        return next((entry for entry in self.entries if entry.is_header), None)

    def messages(self) -> list[PoEntry]:
        """Entries that are real messages (not the header)."""
        return [entry for entry in self.entries if not entry.is_header]

    def compilable(self) -> list[PoEntry]:
        """Entries that belong in the ``.mo`` file: the header plus finished translations."""
        return [
            entry
            for entry in self.entries
            if entry.is_header or (entry.is_translated and not entry.is_fuzzy)
        ]

    def lookup(self, msgid: str, msgctxt: str | None = None) -> PoEntry | None:
        for entry in self.entries:
            if entry.msgid == msgid and entry.msgctxt == msgctxt:
                return entry
        return None

    def duplicates(self) -> list[str]:
        seen, repeated = set(), []
        for entry in self.entries:
            if entry.key in seen:
                repeated.append(entry.key)
            seen.add(entry.key)
        return repeated


class MoWriter:
    """Writes a catalogue in the GNU ``.mo`` format (little-endian, no hash table)."""

    HEADER_SIZE = 7 * 4

    def __init__(self, catalog: PoCatalog):
        self.catalog = catalog

    def to_bytes(self) -> bytes:
        pairs = sorted(entry.mo_pair() for entry in self.catalog.compilable())
        originals = translations = b""
        positions = []
        for original, translated in pairs:
            positions.append((len(originals), len(original), len(translations), len(translated)))
            originals += original + b"\0"
            translations += translated + b"\0"

        count = len(pairs)
        originals_start = self.HEADER_SIZE + 16 * count
        translations_start = originals_start + len(originals)
        original_table, translation_table = [], []
        for orig_offset, orig_len, trans_offset, trans_len in positions:
            original_table += [orig_len, originals_start + orig_offset]
            translation_table += [trans_len, translations_start + trans_offset]

        header = struct.pack(
            "<Iiiiiii",
            MO_MAGIC,
            0,  # file format revision
            count,
            self.HEADER_SIZE,  # where the table of originals starts
            self.HEADER_SIZE + 8 * count,  # where the table of translations starts
            0,  # hash table size (not used)
            0,  # hash table offset
        )
        tables = array.array("i", original_table + translation_table)
        if struct.pack("=i", 1) != struct.pack("<i", 1):
            tables.byteswap()
        return header + tables.tobytes() + originals + translations

    def write(self, path) -> Path:
        path = Path(path)
        path.write_bytes(self.to_bytes())
        return path


def mo_path_for(po_path) -> Path:
    return Path(po_path).with_suffix(".mo")
