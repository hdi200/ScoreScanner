"""Score castanet scans against gen_castanets.py's answer key.

usage: python3.12 tools/eval/score_castanets.py TRUTH.json SCAN_DIR [-v]
SCAN_DIR holds NAME.musicxml per page. A scan's stroke is a written unpitched note: the right hand on F5 (the top
line), the left on D5, as the scanner writes castanets. Strokes are matched per bar and hand by onset, within
TOL 120ths of a quarter. Pages whose bar count differs from the key (a bar line missed or added) are not matched
stroke by stroke; they are counted. -v prints each page.
"""

import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

TOL = 4


def strokes(path):
    """Per bar of the first part, its strokes as (onset in 120ths of a quarter, hand); and whether it is castanets."""
    root = ET.parse(path).getroot()
    name = root.findtext("part-list/score-part/part-name") or ""
    part = root.find("part")
    div, bars = 1, []
    for m in part.findall("measure"):
        d = m.find("attributes/divisions")
        if d is not None:
            div = int(d.text)
        at, last, out = 0, 0, []
        for el in m:
            if el.tag == "backup":
                at -= int(el.findtext("duration"))
            elif el.tag == "forward":
                at += int(el.findtext("duration"))
            elif el.tag == "note":
                if el.find("grace") is not None:
                    continue
                dur = int(el.findtext("duration") or 0)
                onset = last if el.find("chord") is not None else at
                up = el.find("unpitched")
                if up is not None:
                    hand = "R" if up.findtext("display-step") == "F" else "L"
                    out.append((round(onset * 120 / div), hand))
                if el.find("chord") is None:
                    last = at
                    at += dur
        bars.append(sorted(out))
    return bars, name == "Castanets"


def match(want, got):
    """Strokes of `want` matched in `got` (same hand, onset within TOL), each used once."""
    used, hits = set(), []
    for k, (t, h, *rest) in enumerate(want):
        best = None
        for j, (u, g) in enumerate(got):
            if j not in used and g == h and abs(u - t) <= TOL and (best is None or abs(u - t) < abs(got[best][0] - t)):
                best = j
        if best is not None:
            used.add(best)
            hits.append(k)
    return hits


def main():
    truth = json.loads(Path(sys.argv[1]).read_text())
    scans = Path(sys.argv[2])
    verbose = "-v" in sys.argv
    pages = fired = missing = overflow = 0
    bar_off, bars_total, bars_exact = [], 0, 0
    want_n = got_n = hit_n = 0
    by_kind, by_kind_hit = Counter(), Counter()
    by_hand, by_hand_hit = Counter(), Counter()
    for name, t in sorted(truth.items()):
        if t.get("overflow"):
            overflow += 1
            continue
        f = scans / f"{name}.musicxml"
        pages += 1
        if not f.exists():
            missing += 1
            if verbose:
                print(f"{name}: no score")
            continue
        bars, cast = strokes(f)
        fired += cast
        if len(bars) != t["bars"]:
            bar_off.append((name, t["bars"], len(bars)))
            if verbose:
                print(f"{name}: {len(bars)} bars read, {t['bars']} printed")
            continue
        exact = 0
        for want, got in zip(t["strokes"], bars):
            hits = match(want, got)
            want_n += len(want); got_n += len(got); hit_n += len(hits)
            exact += len(hits) == len(want) == len(got)
            for k, (_, h, kind) in enumerate(want):
                by_kind[kind] += 1; by_hand[h] += 1
                if k in hits:
                    by_kind_hit[kind] += 1; by_hand_hit[h] += 1
        bars_total += len(bars); bars_exact += exact
        if verbose:
            print(f"{name}: {exact}/{len(bars)} bars exact")
    print(f"pages {pages} (overflowing {overflow} skipped): castanets {fired}, no score {missing}, "
          f"bar count off {len(bar_off)}")
    for name, want, got in bar_off:
        print(f"  {name}: {got} bars read, {want} printed")
    if want_n:
        print(f"bars exact {bars_exact}/{bars_total} ({100 * bars_exact / bars_total:.0f}%)")
        print(f"strokes found {hit_n}/{want_n} ({100 * hit_n / want_n:.0f}%), "
              f"extra {got_n - hit_n} of {got_n} written")
        for h in ("R", "L"):
            print(f"  hand {h}: {by_hand_hit[h]}/{by_hand[h]} ({100 * by_hand_hit[h] / max(1, by_hand[h]):.0f}%)")
        for k in ("plain", "roll", "triplet", "quintuplet"):
            print(f"  {k}: {by_kind_hit[k]}/{by_kind[k]} ({100 * by_kind_hit[k] / max(1, by_kind[k]):.0f}%)")


if __name__ == "__main__":
    main()
