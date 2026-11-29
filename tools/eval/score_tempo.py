"""Score tempo marks in scans against gen_tempo.py's answer key.

usage: python3.12 tools/eval/score_tempo.py TRUTH.json SCAN_DIR [-v]
SCAN_DIR holds NAME.musicxml per page. Each mark in the key is looked for in the scan's first part, in its bar or
one either side (a bar line missed or added before it): as a metronome mark (right number; then right note), as
words with the number in them (read but not written as a tempo), or missing. Playback is right when the bar's
<sound tempo> is the mark's speed in quarters a minute. -v prints each mark that is not fully right.
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

QUARTERS = {"whole": 4, "half": 2, "quarter": 1, "eighth": 0.5, "16th": 0.25}


def marks(path):
    """Per bar number (1-based) of the first part: metronome marks, words and sound tempos."""
    root = ET.parse(path).getroot()
    part = root.find("part")
    out = {}
    for n, m in enumerate(part.findall("measure"), 1):
        got = out.setdefault(n, {"metronome": [], "words": [], "sound": []})
        for d in m.iter("direction"):
            for mt in d.iter("metronome"):
                got["metronome"].append((mt.findtext("beat-unit"), mt.find("beat-unit-dot") is not None,
                                         int(re.sub(r"\D", "", mt.findtext("per-minute") or "0") or 0)))
            for w in d.iter("words"):
                got["words"].append(w.text or "")
        for s in m.iter("sound"):
            if s.get("tempo"):
                got["sound"].append(float(s.get("tempo")))
    return out


def main():
    truth = json.loads(Path(sys.argv[1]).read_text())
    scans, verbose = Path(sys.argv[2]), "-v" in sys.argv
    tally, where = Counter(), Counter()
    for name, t in sorted(truth.items()):
        path = scans / f"{name}.musicxml"
        if not path.exists():
            tally["no score"] += len(t["marks"])
            continue
        got = marks(path)
        for k, mk in enumerate(t["marks"]):
            role = "header" if k == 0 else "later"
            near = [got.get(mk["bar"] + d, {"metronome": [], "words": [], "sound": []}) for d in (0, -1, 1)]
            speed = mk["bpm"] * QUARTERS[mk["unit"]] * (1.5 if mk["dotted"] else 1)
            hit = [mt for g in near for mt in g["metronome"] if mt[2] == mk["bpm"]]
            if hit:
                note = any(mt[0] == mk["unit"] and mt[1] == mk["dotted"] for mt in hit)
                result = "metronome, right note" if note else "metronome, wrong note"
            elif any(str(mk["bpm"]) in w for g in near for w in g["words"]):
                result = "words only"
            elif any(mt for g in near for mt in g["metronome"]):
                result = "metronome, wrong number"
            else:
                result = "missing"
            played = any(abs(s - speed) < 0.6 for g in near for s in g["sound"])
            tally[(role, result)] += 1
            where[(role, "playback right")] += played
            where[(role, "marks")] += 1
            if verbose and (result != "metronome, right note" or not played):
                shown = [(b, g["metronome"], g["words"]) for b, g in
                         ((mk["bar"] + d, got.get(mk["bar"] + d)) for d in (0, -1, 1)) if g and (g["metronome"] or g["words"])]
                print(f"{name} {t['meter']} bar {mk['bar']} "
                      f"{'dotted-' if mk['dotted'] else ''}{mk['unit']}={mk['bpm']} {mk['words']!r}: {result}"
                      f"{'' if played else ', playback wrong'}  got {shown}")
    for role in ("header", "later"):
        n = where[(role, "marks")]
        print(f"{role}: {n} marks")
        for result in ("metronome, right note", "metronome, wrong note", "metronome, wrong number", "words only",
                       "missing"):
            print(f"  {result:24} {tally[(role, result)]:4}")
        print(f"  {'playback right':24} {where[(role, 'playback right')]:4}")
    if tally["no score"]:
        print("no score:", tally["no score"])


if __name__ == "__main__":
    main()
