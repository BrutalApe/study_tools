"""Align BibleHub and STEPBible word lists chapter by chapter and report field agreement.

Usage: python compare.py biblehub.csv stepbible.csv OUT.json
"""
import csv
import difflib
import json
import re
import sys
import unicodedata
from collections import defaultdict, Counter


def norm_greek(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] == "L")
    return unicodedata.normalize("NFC", s).lower().replace("ς", "σ")


def norm_eng(s):
    s = s.strip()
    if s in ("-", "") or re.fullmatch(r"<[^>]*>", s):   # BibleHub "-" / STEP "<the>" = not translated
        return ["(untranslated)"]
    return re.sub(r"[^a-z0-9 ]", "", s.lower().replace("’", "'")).split()


FEATURES = {
    "case": ["nominative", "genitive", "dative", "accusative", "vocative"],
    "number": ["singular", "plural"],
    "gender": ["masculine", "feminine", "neuter"],
    "tense": ["pluperfect", "imperfect", "perfect", "present", "future", "aorist"],
    "mood": ["indicative", "subjunctive", "optative", "imperative", "infinitive", "participle"],
    "person": ["1st", "2nd", "3rd"],
}


def features(full):
    """Pull comparable inflection features out of either source's grammar description."""
    t = full.lower()
    t = re.sub(r"2nd (aorist|future|perfect|pluperfect)", r"\1", t)   # STEP's '2nd Aorist' is not a person
    f = {}
    for name, opts in FEATURES.items():
        for o in opts:
            if re.search(r"\b" + o + r"\b", t):
                f[name] = o
                break
    if "middle or passive" in t:
        f["voice"] = "middle/passive"
    elif "passive" in t:
        f["voice"] = "passive"
    elif "middle" in t:
        f["voice"] = "middle"
    elif "active" in t:
        f["voice"] = "active"
    return f


def spell(s):
    """Spelling incl. accents, ignoring punctuation, brackets, capitals and Unicode form."""
    s = unicodedata.normalize("NFC", s).lower().replace("\u2019", "\u1fbd").replace("\u02bc", "\u1fbd")
    return "".join(c for c in s if unicodedata.category(c)[0] in "LM" or c in "\u1fbd\u02bc\u2019")


def compatible(name, a, b):
    if name == "voice" and "middle/passive" in (a, b):
        return a in ("middle", "passive", "middle/passive") and b in ("middle", "passive", "middle/passive")
    return a == b


def load(path):
    by_ch = defaultdict(list)
    for r in csv.DictReader(open(path, encoding="utf-8")):
        by_ch[int(r["chapter"])].append(r)
    return by_ch


def main():
    bh, sb, out = load(sys.argv[1]), load(sys.argv[2]), sys.argv[3]
    rows, stats = [], Counter()
    strongs_diffs, gram_diffs = Counter(), Counter()
    for ch in sorted(set(bh) | set(sb)):
        a, b = bh.get(ch, []), sb.get(ch, [])
        sm = difflib.SequenceMatcher(None, [norm_greek(w["greek"]) for w in a],
                                     [norm_greek(w["greek"]) for w in b], autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
                pairs = list(zip(a[i1:i2], b[j1:j2]))
            else:
                pairs = [(w, None) for w in a[i1:i2]] + [(None, w) for w in b[j1:j2]]
            for x, y in pairs:
                row = {"bh": x, "sb": y}
                if x and y:
                    stats["paired"] += 1
                    fx, fy = features(x["grammar_full"]), features(y["grammar_full"])
                    shared = set(fx) & set(fy)
                    same = {
                        "verse": x["verse"] == y["verse"],
                        "greek": norm_greek(x["greek"]) == norm_greek(y["greek"]),
                        "greek_exact": spell(x["greek"]) == spell(y["greek"]),
                        "strongs": x["strongs"] == y["strongs"],
                        "english": norm_eng(x["english"]) == norm_eng(y["english"]),
                        "inflection": all(compatible(k, fx[k], fy[k]) for k in shared),
                    }
                    row["same"] = same
                    row["fx"], row["fy"] = fx, fy
                    for k, v in same.items():
                        stats[k] += v
                    if not same["strongs"]:
                        strongs_diffs[(x["strongs"], y["strongs"], y["lemma"])] += 1
                    if not same["inflection"]:
                        gram_diffs[(x["grammar"], y["grammar"])] += 1
                else:
                    stats["only_bh" if x else "only_sb"] += 1
                rows.append(row)
    stats["bh_total"] = sum(len(v) for v in bh.values())
    stats["sb_total"] = sum(len(v) for v in sb.values())
    json.dump({"stats": stats, "rows": rows,
               "strongs_diffs": [[*k, v] for k, v in strongs_diffs.most_common()],
               "gram_diffs": [[*k, v] for k, v in gram_diffs.most_common()]},
              open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps(stats, indent=1))
    print("inflection diffs:", gram_diffs.most_common(25))


if __name__ == "__main__":
    main()
