"""
bible_refs.py - copy a text file and add the verse text under every Bible reference.

Usage:
    py bible_refs.py input.txt [-o output.txt] [--translation NASB95]
                     [--bible-file bible.json] [--bible-id ID]

Each line that contains references is copied unchanged, then followed by one
new line per reference, e.g.

    As John 3:16-17 says, ...
        John 3:16-17 (NASB95): [16] For God so loved ... [17] For God did not ...

Where the verse text comes from (first match wins):
  1. --bible-file PATH   a local JSON file: {"John": {"3": {"16": "text", ...}}}
                         Book keys are the canonical names in BOOKS below.
  2. The translation's "bible_file" in TRANSLATIONS (ASV: bibles/asv.json).
  3. API.Bible           https://api.bible  (free key; set env var APIBIBLE_KEY).
                         The Bible ID comes from --bible-id or the translation's
                         "api_bible_id" in TRANSLATIONS.
                         Whole chapters are fetched and cached in
                         bibles/cache/<bible id>.json, so each chapter costs
                         one API call, once. --no-cache skips the cache.

Reference rules:
  - A book name always starts a new reference: "Gal 1:2-3, 1 Thess 1:1".
  - After a comma, a bare number is another verse in the same chapter:
    "Rom 8:28, 31".  A chapter:verse after a comma stays in the same book.
  - After a semicolon, a bare number is a new chapter of the same book:
    "Ps 23; 24" or "John 3:16; 4:1".
  - Book names may be in any case ("rom 8:28").  Lower-case names of two
    letters or fewer (unless followed by a period: "ps. 23"), names that
    are also common words or first names (Job, Mark, Acts, Phil, Dan, ...),
    and lower-case abbreviations that are also words ("col", "pro", "rev",
    ...) need a chapter:verse colon to count.  So "Phil 2 days ago" and
    "col 2 of the table" are left alone, but "Phil 2:5", "Col 2" and
    "rev 21:4" are references.
  - A verse range is cut off at the end of the chapter ("Ps 1:1-999" gives
    Psalm 1:1-6), and verse or chapter 0 isn't a reference.

To change translation later, add an entry to TRANSLATIONS and pass
--translation NAME (or edit DEFAULT_TRANSLATION).
"""

import argparse
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

try:
    from toolkit.files import read_text, write_json
except ImportError:     # run as a script from its own folder: add the project folder
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from toolkit.files import read_text, write_json

# --------------------------------------------------------------------------
# Translations
# --------------------------------------------------------------------------

DEFAULT_TRANSLATION = "NASB95"   # needs APIBIBLE_KEY; use -t ASV to work offline

# "bible_file" is a local JSON Bible, relative to this script's folder.
# A translation with a bible_file is read locally; otherwise API.Bible is used.
TRANSLATIONS = {
    "ASV": {
        "name": "American Standard Version (1901)",
        # Public domain. From https://ebible.org/Scriptures/eng-asv_vpl.zip,
        # converted with convert_vpl.py.
        "bible_file": "bibles/asv.json",
        "credit": "",
        "verse_limit": None,
    },
    "NASB95": {
        "name": "New American Standard Bible (1995)",
        # API.Bible ID for "NASB1995" (from py bible_refs.py --list-bibles).
        "api_bible_id": "b8ee27bcd1cae43a-01",
        # Lockman lets you quote up to 1,000 verses without written permission,
        # provided this credit line is included.
        "credit": (
            "Scripture quotations taken from the (NASB(R)) New American Standard "
            "Bible(R), Copyright (C) 1960, 1971, 1977, 1995 by The Lockman "
            "Foundation. Used by permission. All rights reserved. lockman.org"
        ),
        "verse_limit": 1000,
    },
    "KJV": {
        "name": "King James Version",
        # Not offered until this is filled in (the GUI only lists translations
        # that have a bible_file or an api_bible_id).
        "api_bible_id": "",  # look up with --list-bibles
        "credit": "",  # public domain
        "verse_limit": None,
    },
}

API_BIBLE_BASE = "https://api.scripture.api.bible/v1"

# --------------------------------------------------------------------------
# Books: canonical name, USFM code (API.Bible uses these), chapters, aliases.
# Numbered books list their aliases without the number; prefixes like
# "1", "1st", "I", "First" are added automatically.
# --------------------------------------------------------------------------

BOOKS = [
    ("Genesis", "GEN", 50, ["Gen", "Ge", "Gn"]),
    ("Exodus", "EXO", 40, ["Exod", "Exo", "Ex"]),
    ("Leviticus", "LEV", 27, ["Lev", "Le", "Lv"]),
    ("Numbers", "NUM", 36, ["Num", "Nu", "Nm", "Nb"]),
    ("Deuteronomy", "DEU", 34, ["Deut", "Deu", "Dt"]),
    ("Joshua", "JOS", 24, ["Josh", "Jos"]),
    ("Judges", "JDG", 21, ["Judg", "Jdg", "Jg"]),
    ("Ruth", "RUT", 4, ["Ru", "Rth"]),
    ("1 Samuel", "1SA", 31, ["Samuel", "Sam", "Sa", "Sm"]),
    ("2 Samuel", "2SA", 24, ["Samuel", "Sam", "Sa", "Sm"]),
    ("1 Kings", "1KI", 22, ["Kings", "Kgs", "Ki", "Kin"]),
    ("2 Kings", "2KI", 25, ["Kings", "Kgs", "Ki", "Kin"]),
    ("1 Chronicles", "1CH", 29, ["Chronicles", "Chron", "Chr", "Ch"]),
    ("2 Chronicles", "2CH", 36, ["Chronicles", "Chron", "Chr", "Ch"]),
    ("Ezra", "EZR", 10, ["Ezr"]),
    ("Nehemiah", "NEH", 13, ["Neh", "Ne"]),
    ("Esther", "EST", 10, ["Esth", "Est", "Es"]),
    ("Job", "JOB", 42, ["Jb"]),
    ("Psalms", "PSA", 150, ["Psalm", "Ps", "Psa", "Pss"]),
    ("Proverbs", "PRO", 31, ["Prov", "Pro", "Prv", "Pr"]),
    ("Ecclesiastes", "ECC", 12, ["Eccles", "Eccl", "Ecc", "Ec", "Qoh"]),
    ("Song of Solomon", "SNG", 8, ["Song of Songs", "Canticles", "SOS", "Sg"]),
    ("Isaiah", "ISA", 66, ["Isa"]),
    ("Jeremiah", "JER", 52, ["Jer", "Je"]),
    ("Lamentations", "LAM", 5, ["Lam", "La"]),
    ("Ezekiel", "EZK", 48, ["Ezek", "Eze", "Ezk"]),
    ("Daniel", "DAN", 12, ["Dan", "Da", "Dn"]),
    ("Hosea", "HOS", 14, ["Hos", "Ho"]),
    ("Joel", "JOL", 3, ["Jl"]),
    ("Amos", "AMO", 9, []),
    ("Obadiah", "OBA", 1, ["Obad", "Ob"]),
    ("Jonah", "JON", 4, ["Jon", "Jnh"]),
    ("Micah", "MIC", 7, ["Mic", "Mc"]),
    ("Nahum", "NAM", 3, ["Nah", "Na"]),
    ("Habakkuk", "HAB", 3, ["Hab", "Hb"]),
    ("Zephaniah", "ZEP", 3, ["Zeph", "Zep", "Zp"]),
    ("Haggai", "HAG", 2, ["Hag", "Hg"]),
    ("Zechariah", "ZEC", 14, ["Zech", "Zec", "Zc"]),
    ("Malachi", "MAL", 4, ["Mal", "Ml"]),
    ("Matthew", "MAT", 28, ["Matt", "Mat", "Mt"]),
    ("Mark", "MRK", 16, ["Mrk", "Mk", "Mar"]),
    ("Luke", "LUK", 24, ["Luk", "Lk"]),
    ("John", "JHN", 21, ["Jhn", "Joh", "Jn"]),
    ("Acts", "ACT", 28, ["Ac"]),
    ("Romans", "ROM", 16, ["Rom", "Ro", "Rm"]),
    ("1 Corinthians", "1CO", 16, ["Corinthians", "Cor", "Co"]),
    ("2 Corinthians", "2CO", 13, ["Corinthians", "Cor", "Co"]),
    ("Galatians", "GAL", 6, ["Gal", "Ga"]),
    ("Ephesians", "EPH", 6, ["Ephes", "Eph"]),
    ("Philippians", "PHP", 4, ["Phil", "Php", "Pp"]),
    ("Colossians", "COL", 4, ["Col"]),
    ("1 Thessalonians", "1TH", 5, ["Thessalonians", "Thess", "Thes", "Th"]),
    ("2 Thessalonians", "2TH", 3, ["Thessalonians", "Thess", "Thes", "Th"]),
    ("1 Timothy", "1TI", 6, ["Timothy", "Tim", "Ti", "Tm"]),
    ("2 Timothy", "2TI", 4, ["Timothy", "Tim", "Ti", "Tm"]),
    ("Titus", "TIT", 3, ["Tit"]),
    ("Philemon", "PHM", 1, ["Philem", "Phlm", "Phm"]),
    ("Hebrews", "HEB", 13, ["Heb"]),
    ("James", "JAS", 5, ["Jas", "Jm"]),
    ("1 Peter", "1PE", 5, ["Peter", "Pet", "Pe", "Pt"]),
    ("2 Peter", "2PE", 3, ["Peter", "Pet", "Pe", "Pt"]),
    ("1 John", "1JN", 5, ["John", "Jhn", "Joh", "Jn", "Jo"]),
    ("2 John", "2JN", 1, ["John", "Jhn", "Joh", "Jn", "Jo"]),
    ("3 John", "3JN", 1, ["John", "Jhn", "Joh", "Jn", "Jo"]),
    ("Jude", "JUD", 1, ["Jud"]),
    ("Revelation", "REV", 22, ["Revelations", "Rev", "Re", "Rv"]),
]

# Book names that are also ordinary words or common first names. These only
# count as references when a chapter:verse colon is present ("Mark 2:3"),
# so "Mark 2 of them" is left alone.
NEEDS_COLON = {"Job", "Mark", "Acts", "Numbers", "Ruth", "Ex", "Am", "Song",
               "Ac", "Mar", "Pr", "Ho", "Ge", "Le", "La", "Na", "Re", "Ro",
               "Phil", "Dan", "Jon"}
# Abbreviations that are ordinary words when written in lower case ("col 2 of
# the table", "a pro 2 player", "rev 2 of the plan"). In lower case they need a
# colon; with a capital ("Col 2", "Rev 21") they still count without one.
NEEDS_COLON_IF_LOWER = {"pro", "col", "gal", "mic", "nah", "rev", "num", "est", "sos"}

NUMBER_PREFIXES = {
    "1": ["1", "1st", "I", "First"],
    "2": ["2", "2nd", "II", "Second"],
    "3": ["3", "3rd", "III", "Third"],
}

BOOK_INFO = {name: (code, chapters) for name, code, chapters, _ in BOOKS}

# Chapters where some Bibles have one more verse than the ASV (used below).
EXTRA_VERSES = {("3 John", 1): 15, ("Revelation", 12): 18}
_verse_counts = {}
_verse_counts_lock = threading.Lock()


def verse_count(book, chapter):
    """How many verses a chapter has: 0 if the book has no such chapter,
    None if it isn't known (the bundled ASV file is missing)."""
    if not 1 <= chapter <= BOOK_INFO[book][1]:
        return 0
    with _verse_counts_lock:
        if not _verse_counts:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                TRANSLATIONS["ASV"]["bible_file"])
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                for name, chapters in data.items():
                    for ch, verses in chapters.items():
                        _verse_counts[(name, int(ch))] = max(int(v) for v in verses)
            except (OSError, ValueError):
                _verse_counts[None] = None          # don't try again
    count = _verse_counts.get((book, chapter))
    extra = EXTRA_VERSES.get((book, chapter))
    return max(count, extra) if count and extra else count


NEEDS_COLON_LC = {a.lower() for a in NEEDS_COLON}


def _build_alias_table():
    """Map every spelling (e.g. '1 Cor', 'First Corinthians', '1Jn') to a book."""
    table = {}
    for name, _code, _chapters, aliases in BOOKS:
        if name[0].isdigit():
            num, base = name.split(" ", 1)
            for prefix in NUMBER_PREFIXES[num]:
                for alias in [base] + aliases:
                    table[f"{prefix} {alias}"] = name
                    if prefix[0].isdigit():
                        table[f"{prefix}{alias}"] = name
        else:
            for alias in [name] + aliases:
                table[alias] = name
    return table


ALIASES = _build_alias_table()
ALIASES_LC = {a.lower(): name for a, name in ALIASES.items()}

_NUM = r"\d{1,3}[ab]?"
_ITEM = rf"{_NUM}(?::{_NUM})?(?:\s*[-–]\s*{_NUM}(?::{_NUM})?)?"
_BOOK_ALT = "|".join(re.escape(a).replace(r"\ ", r"\s+")
                     for a in sorted(ALIASES, key=len, reverse=True))
# A continuation item after "," or ";" must not be the start of another book
# name, so the "1" of "Gal 1:2-3, 1 Thess 1:1" is left for 1 Thessalonians.
_NOT_BOOK = rf"(?!(?:{_BOOK_ALT})\.?(?![A-Za-z]))"
REF_RE = re.compile(
    rf"(?<![A-Za-z0-9])(?P<book>{_BOOK_ALT})(?P<dot>\.)?\s*"
    # Not followed by a letter, digit or ":digit" (a plain colon is fine:
    # "1 Thess 1:2-3: work of faith").
    rf"(?P<body>{_ITEM}(?:\s*[,;]\s*{_NOT_BOOK}{_ITEM})*)(?![\dA-Za-z]|:\d)",
    re.IGNORECASE,
)
ITEM_RE = re.compile(r"(\d+)[ab]?(?::(\d+)[ab]?)?(?:\s*[-–]\s*(\d+)[ab]?(?::(\d+)[ab]?)?)?")


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

class Segment:
    """One contiguous passage. v1/v2 of None mean start/end of the chapter."""

    def __init__(self, book, ch1, v1, ch2, v2):
        self.book, self.ch1, self.v1, self.ch2, self.v2 = book, ch1, v1, ch2, v2

    def key(self):
        return (self.book, self.ch1, self.v1, self.ch2, self.v2)

    def label(self):
        single_chapter = BOOK_INFO[self.book][1] == 1
        start = (f"{self.v1}" if single_chapter and self.v1 else
                 f"{self.ch1}:{self.v1}" if self.v1 else f"{self.ch1}")
        if (self.ch2, self.v2) == (self.ch1, self.v1):
            return f"{self.book} {start}"
        if self.v1 is None and self.v2 is None:
            end = "" if self.ch2 == self.ch1 else f"-{self.ch2}"
            return f"{self.book} {start}{end}"
        if self.ch2 == self.ch1 and self.v1 is not None:
            return f"{self.book} {start}-{self.v2}"
        return f"{self.book} {start}-{self.ch2}:{self.v2}"


def parse_body(book, body):
    """Turn '3:16-18, 20; 4:1' into Segments, carrying chapter context along."""
    single_chapter = BOOK_INFO[book][1] == 1
    segments = []
    cur_ch, verse_mode = None, False
    # Split on separators but remember which separator came before each item.
    parts = re.split(r"\s*([,;])\s*", body)
    sep = None
    for part in parts:
        if part in (",", ";"):
            sep = part
            continue
        m = ITEM_RE.fullmatch(part.strip())
        if not m:
            continue
        a, b, c, d = (int(x) if x else None for x in m.groups())
        if 0 in (a, b, c, d):                   # "John 3:0" isn't a reference
            continue
        if b is not None:                       # a:b[-c[:d]]
            ch1, v1 = a, b
            ch2, v2 = (c, d) if d is not None else (a, c if c else b)
            verse_mode = True
        elif single_chapter:                    # Jude 3, Jude 3-5
            ch1, v1 = 1, a
            ch2, v2 = (c, d) if d is not None else (1, c if c else a)
            verse_mode = True
        elif sep == "," and verse_mode:          # Rom 8:28, 31
            ch1, v1 = cur_ch, a
            ch2, v2 = (c, d) if d is not None else (cur_ch, c if c else a)
        else:                                   # Ps 23, Ps 23-24, Gen 1-2:3
            if d is not None:
                ch1, v1, ch2, v2 = a, 1, c, d
                verse_mode = True
            else:
                ch1, v1, ch2, v2 = a, None, (c if c else a), None
                verse_mode = False
        cur_ch = ch2
        segments.append(Segment(book, ch1, v1, ch2, v2))
    return segments


def find_reference_spans(line):
    """Return [(start, end, [Segments])] for every reference in a line.

    start/end are character positions in the line, so a program can tell
    which reference the mouse is on. "Rom 8:28, 31" is one span with two
    Segments.
    """
    spans = []
    for m in REF_RE.finditer(line):
        alias = re.sub(r"\s+", " ", m.group("book"))
        key = alias.lower()
        body = m.group("body")
        lower = alias == key                    # written all in lower case
        if ":" not in body and (
                key in NEEDS_COLON_LC
                or (lower and key in NEEDS_COLON_IF_LOWER)              # "col 2"
                or (lower and len(key) <= 2 and not m.group("dot"))):   # "ne 5"
            continue
        segs = parse_body(ALIASES_LC[key], body)
        if segs:
            spans.append((m.start(), m.end(), segs))
    return spans


def find_references(line):
    """Return Segments for every reference in a line, in order, no duplicates."""
    found, seen = [], set()
    for _start, _end, segs in find_reference_spans(line):
        for seg in segs:
            if seg.key() not in seen:
                seen.add(seg.key())
                found.append(seg)
    return found


# --------------------------------------------------------------------------
# Verse sources
# --------------------------------------------------------------------------

class ChapterSource:
    """Builds passages from whole chapters; subclasses supply chapter()."""

    def chapter(self, book, ch):
        """Return {"verse": "text"} for one chapter, or None if unavailable."""
        raise NotImplementedError

    def fetch(self, seg):
        """Return (text, verse_count) for a Segment. A range is cut off at the
        end of its chapter, and only verses that exist are counted."""
        start = (seg.ch1, seg.v1 if seg.v1 is not None else 0)
        end = (seg.ch2, seg.v2 if seg.v2 is not None else 10**6)
        if end < start:
            return f"[{seg.label()} runs backwards: did you mean the other way round?]", 0
        pieces, notes = [], []
        for ch in range(seg.ch1, seg.ch2 + 1):
            verses = self.chapter(seg.book, ch)
            if verses is None:
                return f"[{seg.book} {ch} not found]", 0
            last = max((int(v) for v in verses), default=0)
            lo = seg.v1 if (ch == seg.ch1 and seg.v1 is not None) else 1
            hi = seg.v2 if (ch == seg.ch2 and seg.v2 is not None) else last
            if hi > last:
                notes.append(f"{seg.book} {ch} ends at verse {last}")
                hi = last
            for v in range(lo, hi + 1):
                text = verses.get(str(v))
                if text is None:
                    continue                    # e.g. a verse this translation omits
                tag = f"{ch}:{v}" if seg.ch1 != seg.ch2 else f"{v}"
                pieces.append((tag, text))
        note = f" [{'; '.join(notes)}]" if notes else ""
        if not pieces:
            return f"[verse not found{': ' + '; '.join(notes) if notes else ''}]", 0
        if len(pieces) == 1:
            return pieces[0][1] + note, 1
        return " ".join(f"[{tag}] {text}" for tag, text in pieces) + note, len(pieces)


class LocalJsonSource(ChapterSource):
    """Reads {"Book": {"chapter": {"verse": "text"}}} from a JSON file."""

    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            self.data = json.load(f)

    def chapter(self, book, ch):
        return self.data.get(book, {}).get(str(ch))


class SourceError(Exception):
    """A verse source can't be used right now (bad key, limit reached, no
    internet...). The message is written for the user."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code            # the HTTP status, if there was one


def _http_message(code):
    if code in (401, 403):
        return (f"API.Bible refused the request (HTTP {code}). Check that the "
                "APIBIBLE_KEY environment variable holds your key, and that your "
                "plan includes this Bible.")
    if code == 429:
        return ("API.Bible says too many requests (HTTP 429): the monthly or "
                "per-minute limit was reached. Chapters already fetched are kept, "
                "so trying again later only fetches the rest.")
    return f"API.Bible had a problem (HTTP {code}). Please try again later."


_cache_lock = threading.Lock()      # one cache file, possibly several tools at once


def _read_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return None


class ApiBibleSource(ChapterSource):
    """Fetches whole chapters from API.Bible (https://api.bible) and caches
    them on disk, so a chapter is only ever requested once."""

    def __init__(self, key, bible_id, cache_path=None):
        self.key, self.bible_id, self.cache_path = key, bible_id, cache_path
        self.calls = 0
        self.cache = {}
        if cache_path and os.path.exists(cache_path):
            with _cache_lock:
                cache = _read_cache(cache_path)
                if cache is None:
                    # Damaged (e.g. cut short by a crash): keep it aside and
                    # start again. It's only a cache, so nothing is lost but
                    # the API calls to fetch those chapters again.
                    try:
                        os.replace(cache_path, cache_path + ".damaged")
                    except OSError:
                        pass
                    print(f"API.Bible cache was damaged; moved to {cache_path}.damaged",
                          file=sys.stderr)
                    cache = {}
            self.cache = cache

    def _get(self, path, params=None):
        url = f"{API_BIBLE_BASE}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"api-key": self.key})
        self.calls += 1
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            raise SourceError(_http_message(e.code), e.code) from None
        except OSError as e:              # no internet, timeout, DNS...
            reason = getattr(e, "reason", e)
            raise SourceError(f"Couldn't reach API.Bible ({reason}). Check the "
                              "internet connection and try again.") from None
        except ValueError:
            raise SourceError("API.Bible sent a reply that couldn't be read. "
                              "Please try again later.") from None

    def list_bibles(self, language="eng"):
        return self._get("/bibles", {"language": language})["data"]

    def chapter(self, book, ch):
        ckey = f"{book} {ch}"
        if ckey in self.cache:
            return self.cache[ckey]
        if not 1 <= ch <= BOOK_INFO[book][1]:
            return None
        chapter_id = f"{BOOK_INFO[book][0]}.{ch}"
        try:
            data = self._get(
                f"/bibles/{self.bible_id}/chapters/{chapter_id}",
                {"content-type": "text", "include-notes": "false",
                 "include-titles": "false", "include-chapter-numbers": "false",
                 "include-verse-numbers": "true", "include-verse-spans": "false"},
            )["data"]
        except SourceError as e:
            if e.code == 404:             # this Bible doesn't have the chapter
                return None
            raise                         # stop: every other chapter would fail too
        # Content looks like "[1] In the beginning ... [2] The earth was ..."
        parts = re.split(r"\[(\d+)\]", data.get("content", ""))
        verses = {}
        lead = " ".join(parts[0].split())
        for num, text in zip(parts[1::2], parts[2::2]):
            verses[num] = " ".join(text.split())
        if lead and "1" in verses:          # anything before [1] belongs to v1
            verses["1"] = f"{lead} {verses['1']}"
        if not verses:
            return None                     # nothing usable: don't cache it
        self.cache[ckey] = verses
        self.save()
        return verses

    def save(self):
        """Write the cache safely, adding any chapters another tool saved
        meanwhile (so two runs at once don't undo each other)."""
        if not self.cache_path:
            return
        with _cache_lock:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            on_disk = _read_cache(self.cache_path) or {}
            on_disk.update(self.cache)
            self.cache = on_disk
            write_json(self.cache_path, on_disk, ensure_ascii=False)


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

ASCII_MAP = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "--", "…": "...", " ": " ",
    "®": "(R)", "©": "(C)",
    "æ": "ae", "Æ": "Ae", "ï": "i", "ü": "u",
})


def process(lines, source, tag, indent="    "):
    """Yield output lines and return the total verse count via a list."""
    cache, total = {}, 0
    out = []
    for line in lines:
        out.append(line)
        for seg in find_references(line):
            if seg.key() not in cache:
                cache[seg.key()] = source.fetch(seg)
                total += cache[seg.key()][1]
            text = cache[seg.key()][0].translate(ASCII_MAP)
            out.append(f"{indent}{seg.label()} ({tag}): {text}")
    return out, len(cache), total



# --------------------------------------------------------------------------
# Functions for other programs (the GUI uses these)
# --------------------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))


def make_source(translation, bible_file=None, bible_id=None, use_cache=True):
    """Return the verse source for a translation.

    Raises ValueError with a readable message if none is available
    (for example NASB95 without the APIBIBLE_KEY environment variable).
    """
    tr = TRANSLATIONS[translation]
    if bible_file:
        return LocalJsonSource(bible_file)
    if tr.get("bible_file"):
        return LocalJsonSource(os.path.join(HERE, tr["bible_file"]))
    key = os.environ.get("APIBIBLE_KEY", "")
    bible_id = bible_id or tr.get("api_bible_id", "")
    if not bible_id:
        raise ValueError(
            f"No verse source for {translation}: it has no Bible file and no "
            "API.Bible ID. Add one to TRANSLATIONS in bible_refs.py "
            "(py bible_refs.py --list-bibles shows the IDs).")
    if not key:
        raise ValueError(
            f"{translation} comes from API.Bible, which needs your key in the "
            "APIBIBLE_KEY environment variable (set it, then restart the program).")
    cache = (os.path.join(HERE, "bibles", "cache", f"{bible_id}.json")
             if use_cache else None)
    return ApiBibleSource(key, bible_id, cache)


def usable_translations():
    """Translations that have a Bible file or an API.Bible ID, sorted."""
    return sorted(name for name, tr in TRANSLATIONS.items()
                  if tr.get("bible_file") or tr.get("api_bible_id"))


def annotate(text, translation, source):
    """Add verse lines under every reference in text.

    Returns (new_text, reference_count, verse_count).
    """
    out, n_refs, n_verses = process(text.splitlines(), source, translation)
    credit = TRANSLATIONS[translation].get("credit")
    if n_refs and credit:
        out += ["", credit]
    return "\n".join(out) + "\n", n_refs, n_verses


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="plain text file with references")
    ap.add_argument("-o", "--output", help="output file (default: <input>_verses.txt)")
    ap.add_argument("-t", "--translation", default=DEFAULT_TRANSLATION,
                    choices=sorted(TRANSLATIONS))
    ap.add_argument("--bible-file", help="local JSON Bible to use instead of API.Bible")
    ap.add_argument("--bible-id", help="API.Bible Bible ID (overrides TRANSLATIONS)")
    ap.add_argument("--list-bibles", action="store_true",
                    help="list English Bibles your API.Bible key can access")
    ap.add_argument("--no-cache", action="store_true",
                    help="don't read or write the API.Bible chapter cache")
    args = ap.parse_args()

    tr = TRANSLATIONS[args.translation]
    key = os.environ.get("APIBIBLE_KEY", "")

    if args.list_bibles:
        if not key:
            sys.exit("Set APIBIBLE_KEY first.")
        try:
            bibles = ApiBibleSource(key, "").list_bibles()
        except SourceError as e:
            sys.exit(str(e))
        for b in bibles:
            print(f"{b['id']}  {b.get('abbreviation', ''):10}  {b['name']}")
        return
    if not args.input:
        ap.error("input file is required")

    try:
        source = make_source(args.translation, args.bible_file, args.bible_id,
                             use_cache=not args.no_cache)
    except ValueError as e:
        sys.exit(str(e))

    text, _encoding = read_text(args.input)

    try:
        result, n_refs, n_verses = annotate(text, args.translation, source)
    except SourceError as e:
        sys.exit(str(e))

    output = args.output or os.path.splitext(args.input)[0] + "_verses.txt"
    with open(output, "w", encoding="utf-8", newline="\n") as f:
        f.write(result)

    print(f"{n_refs} references, {n_verses} verses -> {output}")
    if isinstance(source, ApiBibleSource):
        print(f"API.Bible calls this run: {source.calls}")
    limit = tr.get("verse_limit")
    if limit and n_verses > limit:
        print(f"WARNING: {n_verses} verses exceeds the {limit}-verse quotation "
              f"limit for {args.translation}.", file=sys.stderr)


if __name__ == "__main__":
    main()
