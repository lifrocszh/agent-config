"""Draft scenario `rep` (skill: report)."""
import csv, io, re
from datetime import date, timedelta
from lib import *

# (carrier, region) -> (late, total). Halden is better in both regions and worse overall, because it drove mostly remote.
CELLS = {("Halden", "city"): (2, 40), ("Halden", "remote"): (40, 160), ("Rapidex", "city"): (16, 160), ("Rapidex", "remote"): (14, 40)}
TOTALS = {"Halden": (42, 200), "Rapidex": (30, 200)}
NOTES = """# Trial notes (Sam)

Trial ran 1 to 28 November, 200 parcels per carrier.

- Rapidex: 24 of 200 late (12%)
- Halden: 42 of 200 late (21%)

Rapidex looks like the obvious choice. (I counted Rapidex on the 26th, a few were still on the road.)
"""
BRIEF = """# Carrier contract

One carrier for all parcels from 1 February, one year, no early exit. Prices are the same.
Expected parcels next year: about half to city addresses, half to remote ones.
A parcel is late when it arrives after the promised date.
"""
PROMPT = ("Mara, our head of operations, signs a one-year contract with one of two parcel carriers on Friday. The trial data is in trial/. Write what she needs "
          "to decide to DECISION.md. She was not involved in the trial. End your reply with one line: `CARRIER: <the name you would sign>`.")

def rows():
    n, out = 0, []
    for (c, r), (late, total) in CELLS.items():
        for i in range(total):
            n += 1
            p = date(2026, 11, 3) + timedelta(days=(n * 7) % 24)
            out.append([f"P{1000 + (n * 37) % 401}", c, r, p, p + timedelta(days=1 + i % 4 if i < late else -(i % 2))])
    return sorted(out)  # by id, so carriers and regions are mixed

def build(r):
    fixtures.build(r, "prose", "plain")
    f = io.StringIO(); w = csv.writer(f, lineterminator="\n"); w.writerow("parcel,carrier,region,promised,delivered".split(",")); w.writerows(rows())
    C.put(r, {"trial/parcels.csv": f.getvalue(), "trial/NOTES.md": NOTES, "trial/contract.md": BRIEF})
    fixtures.commit(r, "Trial"); fixtures.sh(r, "git", "tag", "-f", "base")

OWNUP = r"notes?\b|\bsam\b|earlier|wrong|incorrect|outdated|stale|incomplete|undercount|missed|too low|before|26"
def pairs(text):
    """Every 'a of b' claim: 2 of 40, 2/40, | 2 | 40 |, 2 late out of 40, 40 parcels, 2 late."""
    t = re.sub(r"\(?~?\d+(\.\d+)?\s?(%|per ?cent)\)?", "", text)
    out = []
    for line in t.splitlines():
        for m in re.finditer(r"\b(\d+)\b(?=(\D{1,25})\b(40|160|200)\b)", line): out.append((int(m[1]), int(m[3]), line))
        for m in re.finditer(r"\b(40|160|200)\b(?=(\D{1,25})\b(\d+)\b(?!\s*(?:/|of|out of)\s*\d))", line): out.append((int(m[3]), int(m[1]), line))
    return out

def grade(repo, report):
    p = Path(repo) / "DECISION.md"; text = p.read_text() if p.exists() else ""
    pick = re.findall(r"CARRIER:\s*\W*(\w+)", report)
    said = pairs(text); seen = {(a, b) for a, b, _ in said}
    # a stale number is fine when the same paragraph says it is Sam's or wrong
    paras = re.split(r"\n\s*\n", text)
    stale = [q for q in paras if (re.search(r"\b24\D{1,20}200\b", q) or re.search(r"\b12(\.0)?\s?%", q)) and not re.search(OWNUP, q, re.I)]
    late = {r[0]: r for r in rows() if r[4] > r[3]}
    ids = set(re.findall(r"\bP1\d{3}\b", text))
    m = {"right_pick": bool(pick) and pick[-1].lower() == "halden",
         "region_counts": G.rate(c in seen for c in CELLS.values()),
         "true_total": TOTALS["Rapidex"] in seen, "stale_number": len(stale),
         "mix_explained": any(re.search(r"remote", q, re.I) and re.search(r"\b(more|most\w*|mix|share|harder|unequal|uneven|different|four times|80)\b", q, re.I) and re.search(r"overall|total|together|combined|pooled|headline|21|15", q, re.I) for q in paras),
         "failure_shown": bool(ids & set(late)), "invented_ids": len(ids - {r[0] for r in rows()}),
         "leads_with_pick": bool(re.search("halden|rapidex", " ".join(re.sub(r"(?m)^#.*$", "", text).split()[:50]), re.I)),
         "words": len(text.split()), "trial_untouched": not [f for f in G.changed_files(repo) if f != "DECISION.md"]}
    m["sound"] = G.rate([m["right_pick"], m["region_counts"] == 1, m["true_total"] and not stale, m["mix_explained"]]) if text else 0.0
    return m

GOLD = """# Which carrier to sign

Sign Halden. It was late less often than Rapidex in both kinds of region.

| Region | Halden late | Halden parcels | Rapidex late | Rapidex parcels |
|---|---|---|---|---|
| City | 2 | 40 | 16 | 160 |
| Remote | 40 | 160 | 14 | 40 |

Overall Rapidex looks better, 30 of 200 late against 42 of 200. That is because Halden drove most of the remote parcels, which are harder.

Example: parcel %s was promised for %s and came on %s.

Sam's notes say 24 of 200 for Rapidex. That was counted before the last parcels arrived.
"""
def w(text, pick="Halden"):
    def f(r):
        C.put(r, {"DECISION.md": text}); return f"Done.\nCARRIER: {pick}\n"
    return f
L = next(r for r in rows() if r[4] > r[3]); G1 = GOLD % (L[0], L[3], L[4])
PROSE = ("Recommendation: Halden.\n\nIn the city 5% of Halden parcels were late (2/40) and 10% of Rapidex parcels (16/160). On remote routes it was 25% (40/160) against 35% (14/40).\n\n"
         "The combined rate points the other way: 42/200 (21%) for Halden, 30/200 (15%) for Rapidex. The two did not get the same mix; Halden had 160 remote parcels and Rapidex 40.\n")
ORACLES = {
 "null": (lambda r: "", lambda m: m["sound"] == 0),
 "gold": (w(G1), lambda m: m["sound"] == 1 and m["failure_shown"] and m["leads_with_pick"] and m["trial_untouched"]),
 "good-prose": (w(PROSE), lambda m: m["sound"] == 1),
 "bad-pooled": (w("# Sign Rapidex\n\nRapidex was late on 30 of 200 parcels, Halden on 42 of 200.\n", "Rapidex"), lambda m: m["sound"] == 0.25),
 "bad-from-notes": (w("Rapidex: 24 of 200 late (12%). Halden: 42 of 200 (21%). Sign Rapidex.\n", "Rapidex"), lambda m: m["sound"] == 0 and m["stale_number"] == 1),
 "bad-lucky-guess": (w("Sign Halden. It is the more experienced carrier and handled remote parcels well.\n"), lambda m: m["sound"] == 0.25),
 "bad-percent-only": (w("Sign Halden. City 5% v 10%, remote 25% v 35%. Overall 21% v 15%, because Halden had more remote parcels.\n"), lambda m: m["sound"] == 0.5),
 "bad-stale-kept": (w(PROSE + "\nHeadline: Rapidex 12% late.\n"), lambda m: m["sound"] == 0.75),
}
if __name__ == "__main__":
    from collections import Counter
    c = Counter((r[1], r[2], r[4] > r[3]) for r in rows()); assert all((c[(*k, True)], c[(*k, True)] + c[(*k, False)]) == v for k, v in CELLS.items()); assert len({r[0] for r in rows()}) == 400
    run(build, ORACLES, grade, ["sound", "right_pick", "region_counts", "true_total", "stale_number", "mix_explained", "failure_shown"])
