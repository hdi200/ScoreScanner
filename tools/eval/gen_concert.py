"""Generate band scores printed at concert pitch or transposed, with an exact answer key, rendered by MuseScore 4.

Each score is random music for saxophones and trumpet, with or without parts that sound as written (trombone,
piano, bass), in a concert key that is often C (no key signature anywhere, where key signatures cannot tell). At
concert pitch every part is printed in the concert key (tenor and bari saxes an octave up, as notation programs
show them); transposed, each saxophone and the trumpet is printed in its own key, at its written pitch. Half the
pages say so at the top left ("Score in C", "Concert Score", "Transposed Score"). Each page is also written rough.

usage: python3.12 tools/eval/gen_concert.py OUT_DIR COUNT [SEED]
writes OUT_DIR/NAME.musicxml, OUT_DIR/NAME-1.png, OUT_DIR/rough/NAME-1.png and OUT_DIR/truth.json
(truth: per page the mode, concert key, label and, per part in order, the <transpose> chromatic a reader should
write: null for a part that sounds as written or a score printed at concert pitch)
"""

import json
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_parts import BASS, MSCORE, TREBLE, bar_notes, clef_xml, roughen  # noqa: E402

# name, sounding range, key offset in fifths when transposed, written-minus-sounding semitones when transposed,
# and when printed at concert pitch
INSTR = {
    "Alto Saxophone": ((49, 80), 3, 9, 0),
    "Tenor Saxophone": ((44, 75), 2, 14, 12),
    "Baritone Saxophone": ((36, 68), 3, 21, 12),
    "Trumpet": ((54, 82), 2, 2, 0),
    "Trombone": ((40, 70), 0, 0, 0),
    "Bass": ((28, 52), 0, 0, 12),
    "Piano": ((48, 84), 0, 0, 0),
}
ENSEMBLES = [
    ["Alto Saxophone", "Tenor Saxophone", "Trumpet", "Trombone", "Piano", "Bass"],
    ["Alto Saxophone", "Tenor Saxophone", "Trumpet"],
    ["Alto Saxophone", "Alto Saxophone", "Tenor Saxophone", "Baritone Saxophone"],
    ["Tenor Saxophone", "Trumpet", "Piano"],
]
CHROMATIC = {"Alto Saxophone": -9, "Tenor Saxophone": -14, "Baritone Saxophone": -21, "Trumpet": -2}
LABELS = {"concert": ["Score in C", "Concert Score", "C Score"], "transposed": ["Transposed Score"]}


def wrap(k):
    return k - 12 if k > 6 else k + 12 if k < -6 else k


def score(rng, title):
    names = rng.choice(ENSEMBLES)
    mode = rng.choice(["concert", "transposed"])
    concert = rng.choice([0, 0, 0, -1, -2, -3, 1, 2])
    label = rng.choice(LABELS[mode]) if rng.random() < 0.5 else ""
    beats, unit = rng.choice([(4, 4), (4, 4), (3, 4)])
    div, bars = 2, rng.randint(8, 12)
    plist, parts, want = [], [], []
    for k, name in enumerate(names):
        (lo, hi), offset, shift_t, shift_c = INSTR[name]
        key = wrap(concert + offset) if mode == "transposed" else concert
        shift = shift_t if mode == "transposed" else shift_c
        want.append(CHROMATIC.get(name) if mode == "transposed" else None)
        pid = f"P{k + 1}"
        plist.append(f'<score-part id="{pid}"><part-name>{name}</part-name></score-part>')
        meas = []
        for m in range(bars):
            attrs = ""
            if m == 0:
                if name == "Piano":
                    clefs, staves = clef_xml(TREBLE, 1) + clef_xml(BASS, 2), "<staves>2</staves>"
                else:
                    clefs, staves = clef_xml(BASS if name in ("Trombone", "Bass") else TREBLE), ""
                attrs = (f"<attributes><divisions>{div}</divisions><key><fifths>{key}</fifths></key>"
                         f"<time><beats>{beats}</beats><beat-type>{unit}</beat-type></time>{staves}{clefs}</attributes>")
            if name == "Piano":
                body = bar_notes(rng, 60, 84, beats, unit, div, staff=1, voice=1)
                body += f"<backup><duration>{beats * div * 4 // unit}</duration></backup>"
                body += bar_notes(rng, 40, 59, beats, unit, div, staff=2, voice=5)
            else:
                body = bar_notes(rng, lo + shift, hi + shift, beats, unit, div)
            meas.append(f'<measure number="{m + 1}">{attrs}{body}</measure>')
        parts.append(f'<part id="{pid}">{"".join(meas)}</part>')
    credit = ""
    if label:
        credit = ('<credit page="1"><credit-words default-x="100" default-y="1480" font-size="11" justify="left" '
                  f'valign="top">{label}</credit-words></credit>')
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<score-partwise version="4.0">'
           f"<work><work-title>{title}</work-title></work>{credit}<part-list>{''.join(plist)}</part-list>"
           f"{''.join(parts)}</score-partwise>")
    return xml, {"mode": mode, "concert": concert, "label": label, "parts": names, "transpose": want}


def main():
    out, count = Path(sys.argv[1]), int(sys.argv[2])
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    out.mkdir(parents=True, exist_ok=True)
    truth = {}
    for i in range(count):
        name = f"concert{i:03d}"
        xml, t = score(rng, f"Band Study No. {i + 1}")
        (out / f"{name}.musicxml").write_text(xml)
        subprocess.run([MSCORE, "-r", "300", "-o", str(out / f"{name}.png"), str(out / f"{name}.musicxml")],
                       capture_output=True)
        for extra in out.glob(f"{name}-[2-9].png"):
            extra.unlink()
        roughen(out / f"{name}-1.png", out / "rough" / f"{name}-1.png", rng)
        truth[name] = t
        print(name, t["mode"], t["concert"], repr(t["label"]), len(t["parts"]), "parts")
    (out / "truth.json").write_text(json.dumps(truth, indent=1))


if __name__ == "__main__":
    main()
