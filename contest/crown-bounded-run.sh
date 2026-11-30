#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
n=$(wc -c < work/input)
sha=$(sha256sum work/input | cut -d' ' -f1)
printf '%s' "$sha" | xxd -r -p > work/input.sha
work/crown-bounded prism-check | tee evidence/PRISM.hbp
# Confirm the wrapper with all additions disabled is byte-identical to
# the actual original compress() function on the same source.
work/crown-bounded baseline work/input work/baseline 0
for mode in 0 1 5 8 9 10; do
  /usr/bin/time -v -o "evidence/$mode.encode.time" work/crown-bounded encode work/input work/payload "$mode" | tee "evidence/$mode.encode.hbp"
  if [ "$mode" = 0 ]; then
    cmp work/baseline work/payload
    grep -E '^HIERARCHY_METER\|mode=0\|phase=encode\|.*\|match_symbols=0$' evidence/0.encode.hbp
    echo 'BASELINE_EQUIVALENCE|original_compress=EXACT|match_symbols=0' | tee evidence/BASELINE.hbp
  fi
  work/fnl-stream pack "$n" work/input.sha "crown-b$WIDTH-m$mode" work/payload > "work/$mode.fnl"
  rm work/payload
done
rm work/input work/baseline
for mode in 0 1 5 8 9 10; do
  rm -rf work/back work/restored
  work/fnl-stream unpack "work/$mode.fnl" work/back
  test "$(cat work/back/mode)" = "crown-b$WIDTH-m$mode"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  /usr/bin/time -v -o "evidence/$mode.decode.time" work/crown-bounded decode work/back/0 work/restored "$mode" | tee "evidence/$mode.decode.hbp"
  test "$(wc -c < work/restored)" -eq "$n"
  test "$(sha256sum work/restored | cut -d' ' -f1)" = "$sha"
  e=$(grep '^HIERARCHY_METER|' "evidence/$mode.encode.hbp" | sed 's/phase=encode/phase=decode/')
  d=$(grep '^HIERARCHY_METER|' "evidence/$mode.decode.hbp")
  test "$e" = "$d"
  be=$(grep '^BOUNDED_MATCH|' "evidence/$mode.encode.hbp" | sed 's/phase=encode/phase=decode/')
  bd=$(grep '^BOUNDED_MATCH|' "evidence/$mode.decode.hbp")
  test "$be" = "$bd"
  bytes=$(wc -c < "work/$mode.fnl")
  binary=$(wc -c < work/crown-bounded)
  archive_sha=$(sha256sum "work/$mode.fnl" | cut -d' ' -f1)
  echo "HIERARCHY_RESULT|source_bytes=$n|source_sha256=$sha|table_bits=$WIDTH|mode=$mode|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|shared_decoder_bytes=$binary|archive_sha256=$archive_sha|restore=EXACT" | tee -a evidence/RESULT.hbp
done
echo "HIERARCHY_PASS|source_bytes=$n|modes=6|table_bits=$WIDTH|prism_roundtrips=65536|original_baseline=EXACT"
