#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
n=1000000000
sha=159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc
test "$WIDTH" = 26
case "$MODE" in 10|11|14|15|16) ;; *) exit 1;; esac
mkdir -p work evidence
printf '%s' "$sha" | xxd -r -p > work/input.sha
if [ "$1" = encode ]; then
  unzip -p source/enwik9.zip enwik9 > work/input
  rm source/enwik9.zip
  test "$(wc -c < work/input)" -eq "$n"
  echo "$sha  work/input" | sha256sum -c -
  work/crown-calibrated prism-check | tee evidence/PRISM.hbp
  /usr/bin/time -v -o evidence/encode.time work/crown-calibrated encode work/input work/payload "$MODE" | tee evidence/encode.hbp
  test "$(grep -c '^ENWIK9_CHECKPOINT|' evidence/encode.hbp)" -eq 6
  work/fnl-stream pack "$n" work/input.sha "enwik9-b26-m$MODE" work/payload > work/archive.fnl
  rm work/input work/payload
  sha256sum work/archive.fnl > evidence/ARCHIVE.sha256
  echo "ENWIK9_ENCODE|mode=$MODE|archive_bytes=$(wc -c < work/archive.fnl)|source_sha256=$sha|status=ENCODED_NOT_VERIFIED"
  (cd evidence && sha256sum HEAD SOURCE.sha256 PRISM.hbp encode.hbp encode.time ARCHIVE.sha256 > ENCODE.sha256)
elif [ "$1" = decode ]; then
  test ! -e source/enwik9.zip
  test ! -e work/input
  (cd incoming/evidence && sha256sum -c ENCODE.sha256)
  cmp evidence/HEAD incoming/evidence/HEAD
  cp incoming/evidence/{encode.hbp,encode.time,PRISM.hbp,ARCHIVE.sha256,ENCODE.sha256} evidence/
  mv incoming/work/archive.fnl work/archive.fnl
  sha256sum -c evidence/ARCHIVE.sha256
  work/fnl-stream unpack work/archive.fnl work/back
  test "$(cat work/back/mode)" = "enwik9-b26-m$MODE"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  /usr/bin/time -v -o evidence/decode.time work/crown-calibrated decode work/back/0 work/restored "$MODE" | tee evidence/decode.hbp
  test "$(wc -c < work/restored)" -eq "$n"
  echo "$sha  work/restored" | sha256sum -c -
  for meter in HIERARCHY_METER BOUNDED_MATCH CALIBRATED_METER; do
    grep "^$meter|" evidence/encode.hbp | grep '|phase=encode|' | sed 's/phase=encode/phase=decode/' > work/expected
    grep "^$meter|" evidence/decode.hbp > work/observed
    cmp work/expected work/observed
  done
  bytes=$(wc -c < work/archive.fnl)
  digest=$(sha256sum work/archive.fnl | cut -d' ' -f1)
  echo "ENWIK9_CROWN_RESULT|mode=$MODE|source_bytes=$n|source_sha256=$sha|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|archive_sha256=$digest|restore=EXACT" | tee evidence/RESULT.hbp
  echo "ENWIK9_DECODER|mode=$MODE|binary_bytes=$(wc -c < work/crown-calibrated)|scope=SEPARATE_FROM_ARCHIVE" | tee evidence/DECODER.hbp
  (cd evidence && sha256sum HEAD SOURCE.sha256 *.hbp *.time ARCHIVE.sha256 ENCODE.sha256 > SHA256SUMS)
  rm work/restored
else
  exit 1
fi
