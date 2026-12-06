#!/usr/bin/python3
"""Picture of the Kelvin (sense) lines of the three current shunts on one or more boards, one board per row.

usage: kelvin_resmi.py out.png  "title 1" board1.kicad_pcb  ["title 2" board2.kicad_pcb ...]
The lines are found through the net-tie footprints NT1..NT6 (pad 2), so the picture does not depend on net names.
"""
import sys
import pcbnew
from PIL import Image, ImageDraw, ImageFont

K = 11                      # pixels per mm
PAD = 28
COL = {"U": ((200, 30, 30), (240, 140, 60)), "V": ((20, 110, 200), (60, 190, 220)), "W": ((120, 40, 170), (40, 160, 70))}
mm = pcbnew.ToMM


def font(size, bold=False):
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if bold else ""), size)
    except OSError:
        return ImageFont.load_default()


def draw(board, title):
    bb = board.GetBoardEdgesBoundingBox()
    w, h = mm(bb.GetWidth()), mm(bb.GetHeight())
    im = Image.new("RGB", (int(w * K) + 2 * PAD, int(h * K) + 2 * PAD + 34), "white")
    d = ImageDraw.Draw(im)
    X = lambda x: PAD + mm(x) * K
    Y = lambda y: PAD + 34 + mm(y) * K
    d.text((PAD, 8), title, fill=(0, 0, 0), font=font(22, True))
    d.rectangle([X(bb.GetLeft()), Y(bb.GetTop()), X(bb.GetRight()), Y(bb.GetBottom())], outline=(60, 60, 60), width=2)
    fps = {f.GetReference(): f for f in board.GetFootprints()}
    names = {"U1": "U1 işlemci", "R37": "şönt U", "R47": "şönt V", "R57": "şönt W", "L1": "L1", "J2": "MOTOR U", "J3": "MOTOR V", "J4": "MOTOR W"}
    for ref, f in fps.items():
        b = f.GetBoundingBox(False, False)
        key = ref in names or ref[0] == "Q"
        d.rectangle([X(b.GetLeft()), Y(b.GetTop()), X(b.GetRight()), Y(b.GetBottom())],
                    outline=(120, 120, 120) if key else (215, 215, 215), fill=(238, 238, 238) if key else None)
        if key:
            d.text((X(b.GetLeft()) + 3, Y(b.GetTop()) + 2), names.get(ref, ref), fill=(70, 70, 70), font=font(13))
    legend = []
    for k, ph in enumerate("UVW"):
        for n, ref in enumerate((f"NT{2*k+1}", f"NT{2*k+2}")):
            code = fps[ref].FindPadByNumber("2").GetNetCode()
            c = COL[ph][n]
            for t in board.GetTracks():
                if t.GetNetCode() != code:
                    continue
                if t.GetClass() == "PCB_VIA":
                    p = t.GetPosition()
                    d.ellipse([X(p.x) - 4, Y(p.y) - 4, X(p.x) + 4, Y(p.y) + 4], outline=c, width=2)
                else:
                    s, e = t.GetStart(), t.GetEnd()
                    d.line([X(s.x), Y(s.y), X(e.x), Y(e.y)], fill=c, width=3)
            legend.append((c, f"faz {ph} {'+' if n == 0 else '–'}"))
    x = im.width - PAD - 120 * len(legend)
    for c, text in legend:
        d.line([x, 20, x + 26, 20], fill=c, width=4)
        d.text((x + 32, 11), text, fill=(0, 0, 0), font=font(15))
        x += 120
    return im


def main():
    out, rest = sys.argv[1], sys.argv[2:]
    rows = [draw(pcbnew.LoadBoard(rest[i + 1]), rest[i]) for i in range(0, len(rest), 2)]
    im = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), "white")
    y = 0
    for r in rows:
        im.paste(r, (0, y)); y += r.height
    im.save(out)


if __name__ == "__main__":
    main()
