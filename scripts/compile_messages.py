"""Compile project gettext catalogs without the gettext tools installed."""

from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALE = ROOT / "locale"


def unescape(value: str) -> str:
    return (
        value.replace(r"\\", "\x00")
        .replace(r"\n", "\n")
        .replace(r"\t", "\t")
        .replace(r"\"", '"')
        .replace("\x00", "\\")
    )


def parse_quoted(line: str) -> str | None:
    stripped = line.strip()
    if len(stripped) < 2 or not stripped.startswith('"') or not stripped.endswith('"'):
        return None
    return unescape(stripped[1:-1])


def parse_po(path: Path) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    msgid: list[str] | None = None
    msgstr: list[str] | None = None
    mode: str | None = None

    def finish() -> None:
        nonlocal msgid, msgstr, mode
        if msgid is not None and msgstr is not None:
            entries.append(("".join(msgid), "".join(msgstr)))
        msgid = None
        msgstr = None
        mode = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            if not line:
                finish()
            continue
        if line.startswith("msgid "):
            finish()
            msgid = [parse_quoted(line[6:]) or ""]
            mode = "id"
            continue
        if line.startswith("msgstr "):
            msgstr = [parse_quoted(line[7:]) or ""]
            mode = "str"
            continue
        quoted = parse_quoted(line)
        if quoted is None:
            continue
        if mode == "id" and msgid is not None:
            msgid.append(quoted)
        elif mode == "str" and msgstr is not None:
            msgstr.append(quoted)
    finish()
    return entries


def write_mo(path: Path, entries: list[tuple[str, str]]) -> None:
    catalog = dict(entries)
    items = sorted(catalog.items(), key=lambda item: item[0].encode("utf-8"))
    originals = [key.encode("utf-8") + b"\x00" for key, _value in items]
    translations = [value.encode("utf-8") + b"\x00" for _key, value in items]
    count = len(items)
    header_size = 28
    offset_table = header_size
    translation_table = offset_table + 8 * count
    cursor = translation_table + 8 * count
    original_meta: list[tuple[int, int]] = []
    translated_meta: list[tuple[int, int]] = []
    for blob in originals:
        original_meta.append((len(blob) - 1, cursor))
        cursor += len(blob)
    for blob in translations:
        translated_meta.append((len(blob) - 1, cursor))
        cursor += len(blob)

    output = bytearray()
    output += struct.pack(
        "<7I", 0x950412DE, 0, count, offset_table, translation_table, 0, 0
    )
    for length, offset in original_meta:
        output += struct.pack("<II", length, offset)
    for length, offset in translated_meta:
        output += struct.pack("<II", length, offset)
    for blob in originals:
        output += blob
    for blob in translations:
        output += blob
    path.write_bytes(output)


def main() -> None:
    catalogs = sorted(LOCALE.glob("*/LC_MESSAGES/django.po"))
    if not catalogs:
        raise SystemExit(f"No catalogs found in {LOCALE}")
    for catalog in catalogs:
        entries = parse_po(catalog)
        if not entries or entries[0][0] != "":
            raise SystemExit(f"{catalog} is missing the gettext header entry")
        destination = catalog.with_suffix(".mo")
        write_mo(destination, entries)
        print(f"compiled {destination.relative_to(ROOT)} ({len(entries)} entries)")


if __name__ == "__main__":
    main()
