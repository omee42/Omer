#!/bin/bash
# Whole flow: design.py -> schematic -> placed board -> routed board -> finished board + DRC -> outputs
#   needs KiCad 7 (kicad-cli + the pcbnew Python module of /usr/bin/python3), numpy, poppler-utils, zip
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
export PYTHONHASHSEED=0          # the router is order-sensitive: a rebuild can draw the tracks differently
                                 # (every result goes through the same DRC), so keep a routed board you like
export BLDC_WORK="${BLDC_WORK:-$HERE/../build}"
mkdir -p "$BLDC_WORK"
PY=/usr/bin/python3
K="$HERE/../kicad/bldc_surucu_revk"

echo "== 1/5 schematic"
$PY "$HERE/gen_sch.py"
echo "== 2/5 placement + power copper"
$PY "$HERE/gen_pcb.py" place
cp "$K.kicad_pcb" "$BLDC_WORK/placed.kicad_pcb"
echo "== 3/5 routing (a few minutes)"
$PY -u "$HERE/router.py" "$BLDC_WORK/placed.kicad_pcb" "$BLDC_WORK/routed.kicad_pcb" | tee "$BLDC_WORK/route.log" | tail -4
echo "== 4/5 ground pours, silkscreen, DRC"
$PY "$HERE/finish_pcb.py"
echo "== 5/5 outputs"
"$HERE/export.sh" > "$BLDC_WORK/export.log"
tail -1 "$BLDC_WORK/export.log" >/dev/null
echo "done: KiCad project in kicad/, outputs in uretim/"
