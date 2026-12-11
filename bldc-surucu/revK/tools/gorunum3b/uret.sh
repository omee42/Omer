#!/bin/bash
# Kartın 3B görünümünü üretir: dokuman/3b_gorunum/kart_3b.html ve PNG görüntüler.
#   tools/gorunum3b/uret.sh <KiCad 3B model klasörü>
# Model klasörü, kicad-packages3d paketindeki "3dmodels" klasörüdür (içinde *.3dshapes vardır).
set -euo pipefail
cd "$(dirname "$0")/../.."
MODEL="${1:?KiCad 3B model klasörünü verin}"
ARA=build/3b
CIKTI=dokuman/3b_gorunum
mkdir -p "$ARA" "$CIKTI"
REV="$(/usr/bin/python3 -c 'import sys; sys.path.insert(0, "tools"); import design; print(design.REV)')"
/usr/bin/python3 -I tools/gorunum3b/sahne.py kicad/bldc_surucu_revk.kicad_pcb "$MODEL" "$ARA" "$CIKTI/kart_3b.html" \
  "BLDC Sürücü 500 W (MCF8329HS) – Rev $REV" 2>&1 | grep -v "Warning" || true
node tools/gorunum3b/cek.js "$CIKTI/kart_3b.html" "$CIKTI"
