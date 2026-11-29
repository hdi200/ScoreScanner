"""Generate one-page scores with printed tempo marks and an exact answer key, rendered by MuseScore 4.

Each score is random music for one instrument (or piano) with a metronome mark at bar 1 and one to three more
later in the piece, where the tempo changes: "Allegro (♩ = 132)", "♩. = 60", "Slower (𝅗𝅥 = 66)" and the like. The
note before "=" is a quarter, half, eighth, dotted quarter, dotted half or dotted eighth, mostly the meter's beat
but not always (a half note in 4/4, a quarter in 6/8). MuseScore prints the note in its music font, as engravers
do. Each page is also written rough (tilted, smaller, blurred, uneven light, grain).

usage: python3.12 tools/eval/gen_tempo.py OUT_DIR COUNT [SEED]
writes OUT_DIR/NAME.musicxml, OUT_DIR/NAME-1.png, OUT_DIR/rough/NAME-1.png and OUT_DIR/truth.json
(truth: per page the meter, bar count and every mark as {bar, unit, dotted, bpm, words})
"""

import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_parts import BASS, INSTR, KEYS, MSCORE, TREBLE, bar_notes, clef_xml, roughen  # noqa: E402

TIMES = [(4, 4), (4, 4), (3, 4), (2, 4), (6, 8), (2, 2), (3, 8), (12, 8)]
SOLO = ["violin", "flute", "trumpet", "clarinet", "cello", "sax", "oboe", "trombone", "soprano", "piano"]
HEADER_WORDS = ["Allegro", "Moderato", "Andante", "Adagio", "Allegretto", "Presto", "Medium Swing", "Bright",
                "Ballad", "Lento", "Allegro moderato", "Poco agitato", "Freely", ""]
LATER_WORDS = ["Slower", "Faster", "Poco più mosso", "Meno mosso", "Tempo I", "Più lento", "Double time",
               "Agitato", "Sl. slower", "a tempo", "Maestoso", ""]


def beat_of(beats, unit):
    """The meter's own beat: (note, dotted)."""
    if unit == 8 and beats % 3 == 0:
        return "quarter", True
    if unit == 8:
        return "eighth", False
    if unit == 2:
        return "half", False
    return "quarter", False


def mark_unit(rng, beats, unit):
    """The note a mark counts: the meter's beat three times in four, else another one."""
    if rng.random() < 0.75:
        return beat_of(beats, unit)
    return rng.choice([("quarter", False), ("half", False), ("eighth", False), ("quarter", True), ("half", True),
                       ("eighth", True)])


def direction(words, note, dotted, bpm, parens):
    kids = []
    if words:
        kids.append(f'<direction-type><words font-weight="bold">{words}</words></direction-type>')
    dot = "<beat-unit-dot/>" if dotted else ""
    p = ' parentheses="yes"' if parens else ""
    kids.append(f"<direction-type><metronome{p}><beat-unit>{note}</beat-unit>{dot}"
                f"<per-minute>{bpm}</per-minute></metronome></direction-type>")
    quarters = {"half": 2, "quarter": 1, "eighth": 0.5}[note] * (1.5 if dotted else 1)
    kids.append(f'<sound tempo="{round(bpm * quarters, 2)}"/>')
    return f'<direction placement="above">{"".join(kids)}</direction>'


def piece(rng, title):
    beats, unit = rng.choice(TIMES)
    key = rng.choice(KEYS)
    kind = rng.choice(SOLO)
    bars = rng.randint(14, 26)
    # bar 1, then one to three later bars, at least three apart
    later = sorted(rng.sample(range(4, bars), rng.randint(1, 3)))
    at = [1] + [b for k, b in enumerate(later) if k == 0 or b - later[k - 1] >= 3]
    marks, dirs = [], {}
    for k, b in enumerate(at):
        note, dotted = mark_unit(rng, beats, unit)
        lo, hi = {"half": (40, 96), "quarter": (52, 200), "eighth": (80, 240)}[note]
        bpm = rng.randint(lo, hi)
        words = rng.choice(HEADER_WORDS if k == 0 else LATER_WORDS)
        parens = bool(words) and rng.random() < 0.6
        marks.append({"bar": b, "unit": note, "dotted": dotted, "bpm": bpm, "words": words})
        dirs[b] = direction(words, note, dotted, bpm, parens)
    div = 2
    meas = []
    for m in range(1, bars + 1):
        attrs = ""
        if m == 1:
            if kind == "piano":
                clefs, staves = clef_xml(TREBLE, 1) + clef_xml(BASS, 2), "<staves>2</staves>"
            else:
                clefs, staves = clef_xml(INSTR[kind][0]), ""
            attrs = (f"<attributes><divisions>{div}</divisions><key><fifths>{key}</fifths></key>"
                     f"<time><beats>{beats}</beats><beat-type>{unit}</beat-type></time>{staves}{clefs}</attributes>")
        if kind == "piano":
            body = bar_notes(rng, 60, 84, beats, unit, div, staff=1, voice=1)
            body += f"<backup><duration>{beats * div * 4 // unit}</duration></backup>"
            body += bar_notes(rng, 36, 59, beats, unit, div, staff=2, voice=5)
        else:
            _, lo, hi = INSTR[kind]
            body = bar_notes(rng, lo, hi, beats, unit, div)
        meas.append(f'<measure number="{m}">{attrs}{dirs.get(m, "")}{body}</measure>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<score-partwise version="4.0">'
           f"<work><work-title>{title}</work-title></work>"
           f'<part-list><score-part id="P1"><part-name print-object="no">{kind.title()}</part-name></score-part>'
           f'</part-list><part id="P1">{"".join(meas)}</part></score-partwise>')
    return xml, f"{beats}/{unit}", bars, marks


def main():
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    out.mkdir(parents=True, exist_ok=True)
    truth = {}
    for i in range(count):
        name = f"tempo{i:03d}"
        xml, meter, bars, marks = piece(rng, f"Tempo Study No. {i + 1}")
        (out / f"{name}.musicxml").write_text(xml)
        subprocess.run([MSCORE, "-r", "300", "-o", str(out / f"{name}.png"), str(out / f"{name}.musicxml")],
                       capture_output=True)
        overflow = False
        for extra in out.glob(f"{name}-[2-9].png"):
            extra.unlink()
            overflow = True     # ran onto a second page: page 1 alone is not the whole answer
        roughen(out / f"{name}-1.png", out / "rough" / f"{name}-1.png", rng)
        truth[name] = {"meter": meter, "bars": bars, "marks": marks, "overflow": overflow}
        print(name, meter, bars, "bars,", ", ".join(
            f"{m['bar']}:{'dotted-' if m['dotted'] else ''}{m['unit']}={m['bpm']}" for m in marks))
    (out / "truth.json").write_text(json.dumps(truth, indent=1))


if __name__ == "__main__":
    main()
