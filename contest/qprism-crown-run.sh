#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
n=$(wc -c < work/input)
sha=$(sha256sum work/input | cut -d' ' -f1)
printf '%s' "$sha" | xxd -r -p > work/input.sha
work/qprism-crown prism-check | tee evidence/PRISM.hbp
# Confirm the wrapper with all additions disabled is byte-identical to
# the actual original compress() function on the same source.
work/qprism-crown baseline work/input work/baseline 0
for mode in 0 1 2 3 4 5 6 7; do
  /usr/bin/time -v -o "evidence/$mode.encode.time" work/qprism-crown encode work/input work/payload "$mode" | tee "evidence/$mode.encode.hbp"
  if [ "$mode" = 0 ]; then
    cmp work/baseline work/payload
    grep -E '^HIERARCHY_METER\|mode=0\|phase=encode\|.*\|match_symbols=0$' evidence/0.encode.hbp
    echo 'BASELINE_EQUIVALENCE|original_compress=EXACT|match_symbols=0' | tee evidence/BASELINE.hbp
  fi
  work/fnl-stream pack "$n" work/input.sha "crown-$mode" work/payload > "work/$mode.fnl"
  rm work/payload
done
rm work/input work/baseline
for mode in 0 1 2 3 4 5 6 7; do
  rm -rf work/back work/restored
  work/fnl-stream unpack "work/$mode.fnl" work/back
  test "$(cat work/back/mode)" = "crown-$mode"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  /usr/bin/time -v -o "evidence/$mode.decode.time" work/qprism-crown decode work/back/0 work/restored "$mode" | tee "evidence/$mode.decode.hbp"
  test "$(wc -c < work/restored)" -eq "$n"
  test "$(sha256sum work/restored | cut -d' ' -f1)" = "$sha"
  e=$(grep '^HIERARCHY_METER|' "evidence/$mode.encode.hbp" | sed 's/phase=encode/phase=decode/')
  d=$(grep '^HIERARCHY_METER|' "evidence/$mode.decode.hbp")
  test "$e" = "$d"
  bytes=$(wc -c < "work/$mode.fnl")
  binary=$(wc -c < work/qprism-crown)
  archive_sha=$(sha256sum "work/$mode.fnl" | cut -d' ' -f1)
  echo "HIERARCHY_RESULT|source_bytes=$n|source_sha256=$sha|mode=$mode|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|shared_decoder_bytes=$binary|archive_sha256=$archive_sha|restore=EXACT" | tee -a evidence/RESULT.hbp
done
echo "HIERARCHY_PASS|source_bytes=$n|modes=8|prism_roundtrips=65536|original_baseline=EXACT"
