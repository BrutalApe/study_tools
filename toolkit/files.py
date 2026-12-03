"""
files.py - reading and writing files safely (any program).

    text, encoding = read_text("notes.txt")   # UTF-8, or an older Windows file
    write_text("notes.txt", text)              # never leaves a half-written file
    write_json("settings.json", data)
    data = read_json("settings.json", default={})

Why bother:
  * Files written by older Windows programs aren't UTF-8. Reading them as
    UTF-8 (or as plain ASCII) turns letters like ’ or – into "�", and saving
    then destroys the original characters for good.
  * open(path, "w") empties the file first. If the program stops halfway
    through writing (a crash, power cut, OneDrive locking it), the file is left
    cut short. write_text() writes a temporary file next to it and swaps it in
    only when it's complete, so the file is always either old or new.
"""

import json
import os
import tempfile

# Tried in order. latin-1 can read any bytes at all, so reading never fails.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def read_text(path):
    """Read a text file whatever its encoding. Returns (text, encoding), where
    encoding is "utf-8", "cp1252" (older Windows) or "latin-1"."""
    with open(path, "rb") as f:
        raw = f.read()
    for encoding in ENCODINGS:
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # The same line endings open(path) would give: "\n" only.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, "utf-8" if encoding == "utf-8-sig" else encoding


def write_text(path, text, encoding="utf-8"):
    """Write a whole text file safely (see the notes at the top)."""
    folder = os.path.dirname(os.path.abspath(path))
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".~", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)          # the swap: old file or new, never half
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise


def write_json(path, data, **options):
    """Save data as JSON safely. options go to json.dumps (e.g. indent=2)."""
    write_text(path, json.dumps(data, **options))


def read_json(path, default=None):
    """Load a JSON file, or return default if it's missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default
