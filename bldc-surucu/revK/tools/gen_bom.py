#!/usr/bin/python3
"""Write the bill of materials (grouped by value / footprint / part number) from design.py."""
import csv, os, re, sys

sys.path.insert(0, os.path.dirname(__file__))
import design as D


def refkey(r):
    m = re.match(r"([A-Za-z]+)(\d+)", r)
    return (m.group(1), int(m.group(2)))


def main(out):
    groups = {}
    pads = 0
    for p in D.PARTS:
        f = p["fields"]
        if "pad" in f:           # test pads: copper only, nothing to buy or place
            pads += 1
            continue
        rating = ""
        if "vr" in f:
            rating = f"{f['vr']} V, {f['diel']}"
        key = (p["value"], p["fp"].split(":")[1], f.get("mpn", ""), f.get("tol", ""), rating, f.get("note", ""), f.get("dnp", ""))
        groups.setdefault(key, []).append(p["ref"])
    rows, empty = [], []
    for (value, fp, mpn, tol, rating, note, dnp), refs in groups.items():
        refs.sort(key=refkey)
        if dnp:        # pads only: listed after the parts to buy, with quantity 0
            empty.append((refkey(refs[0]), [", ".join(refs), 0, value, tol, rating, fp, mpn, f"{dnp} ({len(refs)} yer)"]))
        else:
            rows.append((refkey(refs[0]), [", ".join(refs), len(refs), value, tol, rating, fp, mpn, note]))
    rows.sort(); empty.sort()
    rows += empty
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Referans", "Adet", "Değer", "Tolerans", "Anma gerilimi / tip", "Kılıf (footprint)",
                    "Üretici parça no", "Not"])
        for _, r in rows:
            w.writerow(r)
    print("BOM:", len(rows) - len(empty), "kalem,", sum(r[1][1] for r in rows), "parça,", len(empty), "boş yer kalemi,",
          pads, "test noktası (parça değil) ->", out)


if __name__ == "__main__":
    main(sys.argv[1])
