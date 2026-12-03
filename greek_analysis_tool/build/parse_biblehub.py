"""Parse saved BibleHub interlinear pages into a CSV (one row per Greek word).

Usage: python parse_biblehub.py OUT.csv PAGE.htm [PAGE.htm ...]
"""
import csv
import re
import sys
from html.parser import HTMLParser

FIELDS = ["book", "chapter", "verse", "word_num", "strongs", "strongs_gloss",
          "translit", "greek", "english", "grammar", "grammar_full"]


class InterlinearParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.words = []
        self.verse = None
        self.word = None          # dict for the word currently being read
        self.span_stack = []      # classes of open <span>s
        self.capture = None       # field whose text we are collecting
        self.depth = 0            # nesting depth of tablefloat tables

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "") or ""
        if tag == "table":
            if cls == "tablefloat":
                self.depth = 1
                self.word = {k: "" for k in FIELDS}
            elif self.depth:
                self.depth += 1
        elif tag == "span":
            self.span_stack.append(cls)
            if self.word is not None:
                if cls.startswith("reftop3"):
                    self.capture = "_verse"
                elif cls == "greek":
                    self.capture = "greek"
                elif cls == "eng":
                    self.capture = "english"
        elif tag == "a":
            href = a.get("href", "") or ""
            title = a.get("title", "") or ""
            if self.word is None:
                return
            inside = self.span_stack[-1] if self.span_stack else ""
            if inside == "pos" and title.startswith("Strong's Greek"):
                self.word["strongs"] = re.search(r"(\d+)", title).group(1)
                self.word["strongs_gloss"] = title.split(":", 1)[1].strip()
            elif inside == "translit":
                self.capture = "translit"
            elif "/grammar/" in href:
                self.capture = "grammar"
                self.word["grammar_full"] = title

    def handle_endtag(self, tag):
        if tag == "span":
            if self.span_stack:
                self.span_stack.pop()
            if self.capture in ("_verse", "greek", "english"):
                self.capture = None
        elif tag == "a":
            if self.capture in ("translit", "grammar"):
                self.capture = None
        elif tag == "table" and self.depth:
            self.depth -= 1
            if self.depth == 0:
                if self.word.get("strongs"):
                    self.word["verse"] = self.verse
                    self.words.append(self.word)
                self.word = None

    def handle_data(self, data):
        if self.capture == "_verse":
            v = data.strip().replace("\xa0", "")
            if v.isdigit():
                self.verse = int(v)
        elif self.capture and self.word is not None:
            self.word[self.capture] += data.replace("\xa0", " ")


def parse_page(path):
    html = open(path, encoding="utf-8").read()
    # Book/chapter from the page heading, e.g. "1 Thessalonians 1"
    m = re.search(r'<div id="topheading">.*?</a>\s*(.+?)\s+(\d+)\s*<a', html, re.S)
    book, chapter = m.group(1).strip(), int(m.group(2))
    p = InterlinearParser()
    p.feed(html)
    rows, last_verse, n = [], None, 0
    for w in p.words:
        n = n + 1 if w["verse"] == last_verse else 1
        last_verse = w["verse"]
        w.update(book=book, chapter=chapter, word_num=n)
        w = {k: (v.strip() if isinstance(v, str) else v) for k, v in w.items()}
        rows.append(w)
    return rows


def main():
    out, pages = sys.argv[1], sys.argv[2:]
    rows = []
    for page in pages:
        r = parse_page(page)
        print(f"{page}: {len(r)} words")
        rows += r
    rows.sort(key=lambda r: (r["chapter"], r["verse"], r["word_num"]))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    missing = {k: sum(1 for r in rows if not r[k]) for k in FIELDS}
    print("total", len(rows), "| empty fields:", {k: v for k, v in missing.items() if v})


if __name__ == "__main__":
    main()
