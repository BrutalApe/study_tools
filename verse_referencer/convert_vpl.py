"""
convert_vpl.py - turn an ebible.org "_vpl.xml" file into the JSON format
bible_refs.py reads: {"Book": {"chapter": {"verse": "text"}}}.

Usage:
    py convert_vpl.py bibles/asv_src/eng-asv_vpl.xml bibles/asv.json
"""

import json
import sys
import xml.etree.ElementTree as ET

from bible_refs import BOOKS

CODE_TO_NAME = {code: name for name, code, _ch, _al in BOOKS}


def main():
    src, dst = sys.argv[1], sys.argv[2]
    bible, skipped, count = {}, set(), 0
    for el in ET.parse(src).getroot().iter("v"):
        code, ch, v = el.get("b"), el.get("c"), el.get("v")
        name = CODE_TO_NAME.get(code)
        if name is None:
            skipped.add(code)
            continue
        text = " ".join((el.text or "").split())
        bible.setdefault(name, {}).setdefault(ch, {})[v] = text
        count += 1
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(bible, f, ensure_ascii=False, indent=0)
    print(f"{count} verses in {len(bible)} books -> {dst}")
    if skipped:
        print(f"Skipped unknown book codes: {sorted(skipped)}")


if __name__ == "__main__":
    main()
