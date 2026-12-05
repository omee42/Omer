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
    for p in D.PARTS:
        f = p["fields"]
        rating = ""
        if "vr" in f:
            rating = f"{f['vr']} V, {f['diel']}"
        key = (p["value"], p["fp"].split(":")[1], f.get("mpn", ""), f.get("tol", ""), rating, f.get("note", ""))
        groups.setdefault(key, []).append(p["ref"])
    rows = []
    for (value, fp, mpn, tol, rating, note), refs in groups.items():
        refs.sort(key=refkey)
        rows.append((refkey(refs[0]), [", ".join(refs), len(refs), value, tol, rating, fp, mpn, note]))
    rows.sort()
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Referans", "Adet", "Değer", "Tolerans", "Anma gerilimi / tip", "Kılıf (footprint)",
                    "Üretici parça no", "Not"])
        for _, r in rows:
            w.writerow(r)
    print("BOM:", len(rows), "kalem,", sum(r[1][1] for r in rows), "parça ->", out)


if __name__ == "__main__":
    main(sys.argv[1])
