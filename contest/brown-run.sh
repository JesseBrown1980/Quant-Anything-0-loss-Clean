#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
src="$PWD/work/input"
n=$(wc -c < "$src")
sha=$(sha256sum "$src" | cut -d' ' -f1)
printf '%s' "$sha" | xxd -r -p > work/input.sha
manifest="$PWD/upstream-pnp/native/Cargo.toml"
run_brown(){ cargo +1.81.0 test --release --locked --offline --manifest-path "$manifest" --lib "wiki_brown_contest::$1" -- --nocapture; }
run_brown negatives | tee evidence/NEGATIVES.hbp
BROWN_INPUT="$src" BROWN_OUT="$PWD/work" run_brown prepare | tee evidence/PREP.hbp
for arm in raw-xz raw-crown slices-xz columns-xz columns-crown; do
  case "$arm" in
    raw-*) body="$src";;
    slices-*) body=work/original-slices.bin;;
    columns-*) body=work/compact-columns.bin;;
  esac
  case "$arm" in
    *-xz) /usr/bin/time -v -o "evidence/$arm.encode.time" xz -T1 -9 -c "$body" > work/payload;;
    *-crown) /usr/bin/time -v -o "evidence/$arm.encode.time" work/crown encode "$body" work/payload;;
  esac
  work/fnl-stream pack "$n" work/input.sha "$arm" work/payload > "work/$arm.fnl"
  rm work/payload
done
# The independent reverse loop has no original or transformed body.
rm "$src" work/original-slices.bin work/compact-columns.bin
best=9223372036854775807
for arm in raw-xz raw-crown slices-xz columns-xz columns-crown; do
  rm -rf work/back work/repr work/restored
  work/fnl-stream unpack "work/$arm.fnl" work/back
  test "$(cat work/back/mode)" = "$arm"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  case "$arm" in
    *-xz) /usr/bin/time -v -o "evidence/$arm.decode.time" xz -dc work/back/0 > work/repr;;
    *-crown) /usr/bin/time -v -o "evidence/$arm.decode.time" work/crown decode work/back/0 work/repr;;
  esac
  case "$arm" in
    raw-*) mv work/repr work/restored;;
    *) BROWN_ARCHIVE="$PWD/work/repr" BROWN_RESTORED="$PWD/work/restored" run_brown reverse;;
  esac
  test "$(wc -c < work/restored)" -eq "$n"
  test "$(sha256sum work/restored | cut -d' ' -f1)" = "$sha"
  bytes=$(wc -c < "work/$arm.fnl")
  digest=$(sha256sum "work/$arm.fnl" | cut -d' ' -f1)
  echo "BROWN_RESULT|source_bytes=$n|source_sha256=$sha|arm=$arm|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|archive_sha256=$digest|restore=EXACT"
  if [ "$bytes" -lt "$best" ]; then best=$bytes; winner=$arm; fi
done
echo "BROWN_WINNER|source_bytes=$n|arm=$winner|archive_bytes=$best|scope=WHOLE_FILE"
