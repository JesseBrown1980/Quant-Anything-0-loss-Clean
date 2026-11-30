#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
n=1000000000
sha=159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc
test "$WIDTH" = 26
case "$MODE" in 17) ;; *) exit 1;; esac
mkdir -p work evidence
printf '%s' "$sha" | xxd -r -p > work/input.sha
if [ "$1" = encode ]; then
  unzip -p source/enwik9.zip enwik9 > work/input
  rm source/enwik9.zip
  test "$(wc -c < work/input)" -eq "$n"
  echo "$sha  work/input" | sha256sum -c -
  work/crown-calibrated prism-check | tee evidence/PRISM.hbp
  # Two complete ternary gulps and one byte; correctness gate only.
  head -c 1062883 work/input > work/smoke
  work/crown-calibrated encode work/smoke work/smoke.wire "$MODE" > work/smoke-encode.hbp
  work/crown-calibrated decode work/smoke.wire work/smoke.restored "$MODE" > work/smoke-decode.hbp
  cmp work/smoke work/smoke.restored
  grep '^GC_METER|' work/smoke-encode.hbp | sed 's/phase=encode/phase=decode/' > work/smoke.expected
  grep '^GC_METER|' work/smoke-decode.hbp | cmp work/smoke.expected -
  grep -E '^GC_METER\|.*\|collections=3\|.*\|retained_floor_slots=256\|upper_slots=0\|serialized_upper_bytes=0\|serialized_selectors=0\|' work/smoke-encode.hbp | tee evidence/SMOKE.hbp
  echo 'GC_SMOKE_PASS|bytes=1062883|collections=3|restore=EXACT|regeneration_hash=EXACT' | tee -a evidence/SMOKE.hbp
  rm work/smoke work/smoke.wire work/smoke.restored
  start=$(date +%s%N)
  work/crown-calibrated encode work/input work/payload "$MODE" | tee evidence/encode.hbp
  end=$(date +%s%N)
  printf 'elapsed_ns=%s\n' "$((end-start))" > evidence/encode.time
  grep -E '^GC_METER\|.*\|phase=encode\|.*\|collections=1882\|.*\|retained_floor_slots=256\|upper_slots=0\|serialized_upper_bytes=0\|serialized_selectors=0\|' evidence/encode.hbp > evidence/GC.hbp
  test "$(grep -c '^ENWIK9_CHECKPOINT|' evidence/encode.hbp)" -eq 6
  work/fnl-stream pack "$n" work/input.sha "enwik9-b26-m$MODE" work/payload > work/archive.fnl
  rm work/input work/payload
  sha256sum work/archive.fnl > evidence/ARCHIVE.sha256
  echo "ENWIK9_ENCODE|mode=$MODE|archive_bytes=$(wc -c < work/archive.fnl)|source_sha256=$sha|status=ENCODED_NOT_VERIFIED"
  (cd evidence && sha256sum HEAD SOURCE.sha256 PRISM.hbp SMOKE.hbp GC.hbp INTEGER.hbp INTEGER_SOURCE.sha256 encode.hbp encode.time ARCHIVE.sha256 > ENCODE.sha256)
elif [ "$1" = decode ]; then
  test ! -e source/enwik9.zip
  test ! -e work/input
  (cd incoming/evidence && sha256sum -c ENCODE.sha256)
  cmp evidence/HEAD incoming/evidence/HEAD
  cp incoming/evidence/{encode.hbp,encode.time,PRISM.hbp,SMOKE.hbp,GC.hbp,ARCHIVE.sha256,ENCODE.sha256} evidence/
  cp incoming/evidence/INTEGER.hbp evidence/ENCODE-INTEGER.hbp
  cp incoming/evidence/INTEGER_SOURCE.sha256 evidence/ENCODE-INTEGER-SOURCE.sha256
  mv incoming/work/archive.fnl work/archive.fnl
  sha256sum -c evidence/ARCHIVE.sha256
  work/fnl-stream unpack work/archive.fnl work/back
  test "$(cat work/back/mode)" = "enwik9-b26-m$MODE"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  start=$(date +%s%N)
  work/crown-calibrated decode work/back/0 work/restored "$MODE" | tee evidence/decode.hbp
  end=$(date +%s%N)
  printf 'elapsed_ns=%s\n' "$((end-start))" > evidence/decode.time
  test "$(wc -c < work/restored)" -eq "$n"
  echo "$sha  work/restored" | sha256sum -c -
  for meter in HIERARCHY_METER BOUNDED_MATCH CALIBRATED_METER GC_METER; do
    grep "^$meter|" evidence/encode.hbp | grep '|phase=encode|' | sed 's/phase=encode/phase=decode/' > work/expected
    grep "^$meter|" evidence/decode.hbp > work/observed
    cmp work/expected work/observed
  done
  bytes=$(wc -c < work/archive.fnl)
  digest=$(sha256sum work/archive.fnl | cut -d' ' -f1)
  echo "ENWIK9_CROWN_RESULT|mode=$MODE|source_bytes=$n|source_sha256=$sha|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|archive_sha256=$digest|restore=EXACT" | tee evidence/RESULT.hbp
  echo "ENWIK9_DECODER|mode=$MODE|binary_bytes=$(wc -c < work/crown-calibrated)|scope=SEPARATE_FROM_ARCHIVE" | tee evidence/DECODER.hbp
  grep '^GC_METER|' evidence/decode.hbp | tee evidence/GC-REPLAY.hbp
  printf 'GC_FULL_PASS|source_bytes=%s|archive_bytes=%s|delta_vs_four_floor=%s|upper_tables_on_wire=0|selectors_on_wire=0|regeneration_hash=EXACT|restore=EXACT\n' "$n" "$bytes" "$((bytes-169898306))" | tee -a evidence/RESULT.hbp
  (
    cd evidence
    printf 'HBPHEADER|schema=crown.gc.regeneration.v1\n' > REGEN.hbp
    cat GC.hbp GC-REPLAY.hbp RESULT.hbp >> REGEN.hbp
    printf 'HBI|id=crown-gc|offset=0|len=%s|hbp_sha256=%s\n' "$(wc -c < REGEN.hbp)" "$(sha256sum REGEN.hbp | cut -d' ' -f1)" > REGEN.hbi
    sha=$(sha256sum REGEN.hbp | cut -d' ' -f1)
    hbi=$(sha256sum REGEN.hbi | cut -d' ' -f1)
    chain=$(printf '%s|%s' "$sha" "$hbi" | sha256sum | cut -d' ' -f1)
    printf 'GC_ANCHOR|sha=%s|sh=%s|hbi_sha=%s|hash=%s\n' "$sha" "${sha:0:16}" "$hbi" "$chain" | tee REGEN.anchor
    sha256sum HEAD SOURCE.sha256 *.hbp *.hbi *.anchor *.time ARCHIVE.sha256 ENCODE.sha256 INTEGER_SOURCE.sha256 ENCODE-INTEGER-SOURCE.sha256 > SHA256SUMS
  )
  rm work/restored
else
  exit 1
fi
