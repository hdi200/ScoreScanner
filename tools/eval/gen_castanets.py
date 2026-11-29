"""Generate concert castanet studies on two-line staves with an exact answer key, rendered by MuseScore 4.

Concert castanet parts print each hand on a staff of two lines two staff spaces apart: the right hand's strokes sit
on the top line (stems up), the left hand's on the bottom one (stems down). MuseScore draws a two-line staff only
one space apart, so each study is printed on an ordinary five-line percussion staff with the right hand on line 2
and the left on line 4, and lines 1, 3 and 5 are then erased from the image, with the bar lines cut to the two
lines that remain. The rhythms are the castanet player's usual cells: plain strokes, rolls (four 32nds tied by a
slur to the next stroke), quintuplets, triplets, sixteenths, rests, accents and staccato, in 2/4, 3/4, 3/8 and 6/8.
Each page is also written rough (tilted, smaller, blurred, uneven light, grain).

usage: python3.12 tools/eval/gen_castanets.py OUT_DIR COUNT [SEED]
writes OUT_DIR/NAME.musicxml, OUT_DIR/NAME-1.png, OUT_DIR/rough/NAME-1.png and OUT_DIR/truth.json
(truth: per page the bar count and, per bar, every stroke as [onset in 120ths of a quarter, "R" or "L", kind])
"""

import json
import random
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from gen_parts import MSCORE, roughen  # noqa: E402

DIV = 120                                   # per quarter: 32nd 15, quintuplet 32nd 12, triplet eighth 40
TYPES = {480: "whole", 240: "half", 120: "quarter", 60: "eighth", 30: "16th", 15: "32nd"}
BEAMS = {"eighth": 1, "16th": 2, "32nd": 3}
HAND = {"R": ("D", 5, 1, "up"), "L": ("G", 4, 2, "down")}   # display step, octave, voice, stem
TIMES = [(3, 4), (3, 4), (2, 4), (6, 8), (3, 8)]


class Ev:
    """One note or rest of a cell."""

    def __init__(self, dur, typ, rest=False, dot=False, tup=None, art=None):
        self.dur, self.typ, self.rest, self.dot, self.tup, self.art = dur, typ, rest, dot, tup, art
        self.beam = []          # per level: begin / continue / end
        self.tuplet = None      # start / stop
        self.slur = None        # start / stop
        self.kind = "plain"     # roll, quintuplet, triplet or plain, for scoring by kind


def group(evs, tup=None):
    """Beam a run of notes of one value together (and mark a tuplet)."""
    n = len(evs)
    for i, e in enumerate(evs):
        e.beam = ["begin" if i == 0 else "end" if i == n - 1 else "continue"] * BEAMS[e.typ]
        e.tup = tup
        if tup:
            e.kind = "quintuplet" if tup[0] == 5 else "triplet"
    if tup:
        evs[0].tuplet, evs[-1].tuplet = "start", "stop"
    return evs


def roll(rng):
    """Four 32nds slurred to the stroke after them (the castanet roll): an eighth's worth plus that eighth."""
    evs = group([Ev(15, "32nd") for _ in range(4)]) + [Ev(60, "eighth", art=rng.choice([None, None, "accent"]))]
    for e in evs[:4]:
        e.kind = "roll"
    if rng.random() < 0.7:
        evs[0].slur, evs[-1].slur = "start", "stop"
    return evs


def quarter_cell(rng, hand):
    """A quarter's worth of one hand."""
    r = rng.random()
    if hand == "R":
        if r < 0.25:
            return roll(rng)
        if r < 0.45:
            return [Ev(120, "quarter", art=rng.choice([None, None, "accent", "staccato"]))]
        if r < 0.6:
            return group([Ev(60, "eighth"), Ev(60, "eighth")])
        if r < 0.7:
            return group([Ev(30, "16th") for _ in range(4)])
        if r < 0.8:
            return [Ev(60, "eighth", art="staccato"), Ev(60, "eighth", rest=True)]
        if r < 0.88:
            return [Ev(60, "eighth", rest=True), Ev(60, "eighth")]
        return [Ev(120, "quarter", rest=True)]
    if r < 0.3:
        return [Ev(120, "quarter", art=rng.choice([None, None, "accent"]))]
    if r < 0.45:
        return group([Ev(60, "eighth"), Ev(60, "eighth")])
    if r < 0.6:
        return group([Ev(12, "32nd") for _ in range(5)], tup=(5, 4, "32nd")) + [Ev(60, "eighth")]
    if r < 0.68:
        return group([Ev(40, "eighth") for _ in range(3)], tup=(3, 2, "eighth"))
    if r < 0.76:
        return group([Ev(30, "16th"), Ev(30, "16th")]) + [Ev(60, "eighth")]
    if r < 0.88:
        return [Ev(60, "eighth", rest=True), Ev(60, "eighth", art=rng.choice([None, "accent"]))]
    return [Ev(120, "quarter", rest=True)]


def dotted_cell(rng, hand):
    """A dotted quarter's worth of one hand (compound meters)."""
    r = rng.random()
    if r < 0.2:
        return [Ev(180, "quarter", dot=True, art=rng.choice([None, "accent"]))]
    if r < 0.4:
        return group([Ev(60, "eighth") for _ in range(3)])
    if r < 0.55:
        return [Ev(120, "quarter"), Ev(60, "eighth")]
    if r < 0.7 and hand == "R":
        return roll(rng) + [Ev(60, "eighth", art="staccato")]
    if r < 0.7:
        return group([Ev(12, "32nd") for _ in range(5)], tup=(5, 4, "32nd")) + group([Ev(60, "eighth"),
                                                                                      Ev(60, "eighth")])
    if r < 0.85:
        return [Ev(60, "eighth", rest=True)] + group([Ev(60, "eighth"), Ev(60, "eighth")])
    return [Ev(180, "quarter", rest=True, dot=True)]


def bar(rng, beats, unit, hand):
    if unit == 8:
        return [e for _ in range(beats // 3) for e in dotted_cell(rng, hand)]
    return [e for _ in range(beats) for e in quarter_cell(rng, hand)]


def note_xml(e, hand):
    step, octave, voice, stem = HAND[hand]
    body = "<rest/>" if e.rest else (f"<unpitched><display-step>{step}</display-step>"
                                     f"<display-octave>{octave}</display-octave></unpitched>")
    out = [f"<note>{body}<duration>{e.dur}</duration><voice>{voice}</voice><type>{e.typ}</type>"]
    if e.dot:
        out.append("<dot/>")
    if e.tup:
        a, n, t = e.tup
        out.append(f"<time-modification><actual-notes>{a}</actual-notes><normal-notes>{n}</normal-notes>"
                   f"<normal-type>{t}</normal-type></time-modification>")
    if not e.rest:
        out.append(f"<stem>{stem}</stem>")
    out += [f'<beam number="{k + 1}">{b}</beam>' for k, b in enumerate(e.beam)]
    nots = []
    if e.tuplet:
        nots.append(f'<tuplet type="{e.tuplet}"' + (' bracket="yes"' if e.tuplet == "start" else "") + "/>")
    if e.slur:
        nots.append(f'<slur type="{e.slur}" placement="{"above" if hand == "R" else "below"}"/>')
    if e.art and not e.rest:
        nots.append(f"<articulations><{e.art}/></articulations>")
    if nots:
        out.append(f"<notations>{''.join(nots)}</notations>")
    out.append("</note>")
    return "".join(out)


def study(rng, title):
    beats, unit = rng.choice(TIMES)
    length = beats * DIV * 4 // unit
    bars = rng.randint(12, 24)
    meas, strokes = [], []
    for m in range(bars):
        attrs = ""
        if m == 0:
            attrs = (f"<attributes><divisions>{DIV}</divisions><key><fifths>0</fifths></key>"
                     f"<time><beats>{beats}</beats><beat-type>{unit}</beat-type></time>"
                     '<clef print-object="no"><sign>percussion</sign></clef></attributes>')
        dyn = ""
        if m == 0 or rng.random() < 0.12:
            d = rng.choice(["p", "mf", "f", "ff"])
            dyn = f'<direction placement="below"><direction-type><dynamics><{d}/></dynamics></direction-type></direction>'
        hands, here = {}, []
        for h in ("R", "L"):
            evs = bar(rng, beats, unit, h)
            assert sum(e.dur for e in evs) == length, (h, beats, unit, [e.dur for e in evs])
            at = 0
            for e in evs:
                if not e.rest:
                    here.append([at, h, e.kind])
                at += e.dur
            hands[h] = "".join(note_xml(e, h) for e in evs)
        strokes.append(sorted(here))
        meas.append(f'<measure number="{m + 1}">{attrs}{dyn}{hands["R"]}<backup><duration>{length}</duration>'
                    f'</backup>{hands["L"]}</measure>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<score-partwise version="4.0">'
           f"<work><work-title>{title}</work-title></work>"
           '<part-list><score-part id="P1"><part-name print-object="no">Castanets</part-name></score-part>'
           f'</part-list><part id="P1">{"".join(meas)}</part></score-partwise>')
    return xml, f"{beats}/{unit}", strokes


def longest_run(row, w):
    """The longest run of dark pixels in a row: (length, first x, last x)."""
    best, x = (0, 0, 0), 0
    while x < w:
        if row[x] < 128:
            s = x
            while x < w and row[x] < 128:
                x += 1
            if x - s > best[0]:
                best = (x - s, s, x - 1)
        else:
            x += 1
    return best


def staff_lines(px, w, h):
    """The page's staff lines, top to bottom: (first row, last row, first x, last x). A line is a few rows each
    holding one unbroken dark run of at least 12% of the width (a short last system's lines are; beams are
    neither that long nor that thin)."""
    runs = [longest_run(px[y * w:(y + 1) * w], w) for y in range(h)]
    lines, y = [], 0
    while y < h:
        if runs[y][0] >= 0.12 * w:
            y0 = y
            while y + 1 < h and runs[y + 1][0] >= 0.12 * w:
                y += 1
            if y - y0 < 6:
                lines.append((y0, y, min(r[1] for r in runs[y0:y + 1]), max(r[2] for r in runs[y0:y + 1])))
        y += 1
    return lines


def two_lines(path):
    """Erase lines 1, 3 and 5 of every five-line staff, and cut the bar lines to lines 2 and 4."""
    im = Image.open(path).convert("L")
    w, h = im.size
    px = bytearray(im.tobytes())
    lines = staff_lines(px, w, h)
    staves = [lines[i:i + 5] for i in range(0, len(lines) - 4, 5)]
    assert len(lines) % 5 == 0 and lines, (path, len(lines))
    for st in staves:
        top, bottom = st[0][0], st[4][1]
        x0, x1 = min(l[2] for l in st), max(l[3] for l in st)
        # bar lines: columns dark from the top line to the bottom one
        for x in range(x0, x1 + 1):
            # (an anti-aliased bar line can fall on two grey columns, neither dark)
            if sum(1 for y in range(top, bottom + 1) if px[y * w + x] < 220) >= 0.95 * (bottom + 1 - top):
                for y in list(range(top - 1, st[1][0] - 1)) + list(range(st[3][1] + 2, bottom + 2)):
                    px[y * w + x] = 255
        for (a, b, lx0, lx1) in (st[0], st[2], st[4]):
            for x in range(lx0, lx1 + 1):
                if px[(a - 3) * w + x] > 200 and px[(b + 3) * w + x] > 200:
                    for y in range(a - 1, b + 2):
                        px[y * w + x] = 255
    Image.frombytes("L", (w, h), bytes(px)).save(path)
    return len(staves)


def main():
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    out.mkdir(parents=True, exist_ok=True)
    truth = {}
    for i in range(count):
        name = f"cast{i:03d}"
        xml, meter, strokes = study(rng, f"Castanet Study No. {i + 1}")
        (out / f"{name}.musicxml").write_text(xml)
        subprocess.run([MSCORE, "-r", "300", "-o", str(out / f"{name}.png"), str(out / f"{name}.musicxml")],
                       capture_output=True)
        overflow = False
        for extra in out.glob(f"{name}-[2-9].png"):
            extra.unlink()
            overflow = True     # the study ran onto a second page: page 1 alone is not the whole answer
        systems = two_lines(out / f"{name}-1.png")
        roughen(out / f"{name}-1.png", out / "rough" / f"{name}-1.png", rng)
        truth[name] = {"meter": meter, "bars": len(strokes), "systems": systems, "strokes": strokes,
                       "overflow": overflow}
        print(name, meter, len(strokes), "bars,", systems, "systems,", sum(map(len, strokes)), "strokes")
    (out / "truth.json").write_text(json.dumps(truth, indent=1))


if __name__ == "__main__":
    main()
