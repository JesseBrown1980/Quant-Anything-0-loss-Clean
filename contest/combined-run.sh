#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
src="$PWD/work/input"
n=$(wc -c < "$src")
sha=$(sha256sum "$src" | cut -d' ' -f1)
printf '%s' "$sha" | xxd -r -p > work/input.sha
manifest="$PWD/upstream-pnp/native/Cargo.toml"
run_pnp(){ cargo +1.81.0 test --release --locked --offline --manifest-path "$manifest" --lib "wiki_predictive_contest::$1" -- --nocapture; }
run_pnp combined_negative | tee evidence/NEGATIVES.hbp
WIKI_INPUT="$src" WIKI_OUT="$PWD/work" run_pnp combined_prepare | tee evidence/PREP.hbp
arms=(raw-xz raw-crown brown-crown residual-crown omega-residual-crown residual-brown-crown omega-residual-brown-crown omega-range-crown residual-brown-xz omega-residual-brown-xz)
for arm in "${arms[@]}"; do
  mode=${arm%-*}; codec=${arm##*-}
  if [ "$mode" = raw ]; then body="$src"; else body="work/$mode.repr"; fi
  case "$codec" in
    xz) /usr/bin/time -v -o "evidence/$arm.encode.time" xz -T1 -9 -c "$body" > work/payload;;
    crown) /usr/bin/time -v -o "evidence/$arm.encode.time" work/crown encode "$body" work/payload;;
  esac
  work/fnl-stream pack "$n" work/input.sha "$arm" work/payload > "work/$arm.fnl"
  rm work/payload
done
rm "$src" work/*.repr
best=9223372036854775807
for arm in "${arms[@]}"; do
  rm -rf work/back work/repr work/restored
  mode=${arm%-*}; codec=${arm##*-}
  work/fnl-stream unpack "work/$arm.fnl" work/back
  test "$(cat work/back/mode)" = "$arm"
  test "$(cat work/back/size)" -eq "$n"
  cmp work/back/source.sha256 work/input.sha
  case "$codec" in
    xz) /usr/bin/time -v -o "evidence/$arm.decode.time" xz -dc work/back/0 > work/repr;;
    crown) /usr/bin/time -v -o "evidence/$arm.decode.time" work/crown decode work/back/0 work/repr;;
  esac
  if [ "$mode" = raw ]; then
    mv work/repr work/restored
  else
    WIKI_ARCHIVE="$PWD/work/repr" WIKI_RESTORED="$PWD/work/restored" COMBINED_MODE="$mode" run_pnp combined_reverse
  fi
  test "$(wc -c < work/restored)" -eq "$n"
  test "$(sha256sum work/restored | cut -d' ' -f1)" = "$sha"
  bytes=$(wc -c < "work/$arm.fnl")
  digest=$(sha256sum "work/$arm.fnl" | cut -d' ' -f1)
  echo "COMBINED_RESULT|source_bytes=$n|source_sha256=$sha|arm=$arm|archive_bytes=$bytes|bpc_exact=$((8*bytes))/$n|archive_sha256=$digest|restore=EXACT"
  if [ "$bytes" -lt "$best" ]; then best=$bytes; winner=$arm; fi
done
echo "COMBINED_WINNER|source_bytes=$n|arm=$winner|archive_bytes=$best|scope=WHOLE_FILE"
