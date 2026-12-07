#!/bin/bash
# Fabrication and documentation outputs from the finished KiCad project -> ../uretim
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
K="$HERE/../kicad"
N=bldc_surucu_500w
OUT="$HERE/../uretim"
TMP="$(mktemp -d)"
rm -rf "$OUT"; mkdir -p "$OUT/gerber" "$OUT/resimler"

# --- schematic
# one PDF with all pages + one PNG preview per page (sema-1.png = overview ... sema-7.png)
kicad-cli sch export pdf -o "$OUT/sema.pdf" "$K/$N.kicad_sch" >/dev/null
pdftoppm -r 150 -png "$OUT/sema.pdf" "$OUT/resimler/sema"
# the current-measurement stage of phase U, cut out of page 4 (used by the README and by the Word document)
pdftoppm -f 4 -l 4 -r 220 -x 1188 -y 886 -W 1278 -H 551 -png -singlefile "$OUT/sema.pdf" "$OUT/resimler/akim_olcumu"

# --- gerbers + drill (4 layers)
kicad-cli pcb export gerbers -o "$OUT/gerber/" \
  -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
  --subtract-soldermask "$K/$N.kicad_pcb" >/dev/null
kicad-cli pcb export drill -o "$OUT/gerber/" --format excellon --excellon-units mm --excellon-separate-th \
  --generate-map --map-format pdf "$K/$N.kicad_pcb" >/dev/null
(cd "$OUT/gerber" && zip -q -r "../${N}_gerber.zip" .)

# --- placement + BOM
kicad-cli pcb export pos -o "$OUT/dizgi_konumlari.csv" --format csv --units mm --side both "$K/$N.kicad_pcb" >/dev/null
/usr/bin/python3 "$HERE/gen_bom.py" "$OUT/malzeme_listesi.csv"

# --- electrical design review (fails the export if a check fails)
/usr/bin/python3 "$HERE/check_design.py" "$OUT/denetim_raporu.txt" >/dev/null
/usr/bin/python3 "$HERE/check_pcb.py" "$OUT/denetim_raporu.txt" >/dev/null

# --- layer drawings: one PDF with a page per view + PNG previews
page() {  # name, layers, extra options, [x offset of the crop in px: a mirrored plot sits at the right page edge]
  kicad-cli pcb export pdf -o "$TMP/$1.pdf" -l "$2" $3 "$K/$N.kicad_pcb" >/dev/null
  pdftoppm -r 250 -x ${4:-0} -y 0 -W 1640 -H 700 -png -singlefile "$TMP/$1.pdf" "$OUT/resimler/$1"
}
page 1_ust_bakir_serigrafi "F.Cu,F.SilkS,Edge.Cuts" ""
page 2_ic1_gnd_duzlemi "In1.Cu,Edge.Cuts" ""
page 3_ic2_sinyal "In2.Cu,Edge.Cuts" ""
page 4_alt_bakir "B.Cu,Edge.Cuts" ""
page 5_montaj_ust "F.Fab,Edge.Cuts" "--black-and-white"
page 6_serigrafi_ust "F.SilkS,F.Mask,Edge.Cuts" "--black-and-white"
page 7_serigrafi_alt "B.SilkS,Edge.Cuts" "--black-and-white --mirror" 1283
pdfunite "$TMP"/1_*.pdf "$TMP"/2_*.pdf "$TMP"/3_*.pdf "$TMP"/4_*.pdf "$TMP"/5_*.pdf "$TMP"/6_*.pdf "$TMP"/7_*.pdf "$OUT/pcb_katmanlar.pdf"
rm -rf "$TMP"
ls -la "$OUT" "$OUT/gerber" "$OUT/resimler"
