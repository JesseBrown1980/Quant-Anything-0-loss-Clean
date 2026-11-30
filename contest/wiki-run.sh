#!/usr/bin/env bash
set -euo pipefail
mkdir -p work evidence
src="$PWD/work/input"
case "$CORPUS" in
  enwik8) n=100000000; expected=2b49720ec4d78c3c9fabaee6e4179a5e997302b3a70029f30f2d582218c024a8;;
  enwik9) n=1000000000; expected=159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc;;
  enwik9-prefix10m) n=10000000; expected=;;
  *) exit 1;;
esac
if [ "$CORPUS" = enwik8 ]; then
  curl -L --fail --retry 5 -o work/source.zip https://mattmahoney.net/dc/enwik8.zip
  unzip -p work/source.zip enwik8 > "$src"
else
  curl -L --fail --retry 5 -o work/source.zip https://mattmahoney.net/dc/enwik9.zip
  unzip -p work/source.zip enwik9 > work/full
  echo '159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc  work/full' | sha256sum -c -
  if [ "$CORPUS" = enwik9 ]; then mv work/full "$src"; else head -c "$n" work/full > "$src"; rm work/full; fi
fi
rm work/source.zip
test "$(wc -c < "$src")" -eq "$n"
sha=$(sha256sum "$src" | cut -d' ' -f1)
if [ -n "$expected" ]; then test "$sha" = "$expected"; fi
printf '%s' "$sha" | xxd -r -p > work/input.sha
echo "WIKI_SOURCE|corpus=$CORPUS|bytes=$n|sha256=$sha|arm=$ARM"
room="$PWD/work/quant"
case "$ARM" in
  raw) cp "$src" work/body; mode=raw; parts=(work/body);;
  gzip) /usr/bin/time -v -o evidence/encode.time gzip -n -9 -c "$src" > work/body; mode=gzip; parts=(work/body);;
  bzip2) /usr/bin/time -v -o evidence/encode.time bzip2 -9 -c "$src" > work/body; mode=bzip2; parts=(work/body);;
  xz) /usr/bin/time -v -o evidence/encode.time xz -T1 -9 -c "$src" > work/body; mode=xz; parts=(work/body);;
  zstd) /usr/bin/time -v -o evidence/encode.time zstd -q -19 -T1 -c "$src" > work/body; mode=zstd; parts=(work/body);;
  crown)
    /usr/bin/time -v -o evidence/encode.time work/crown encode "$src" work/body
    if [ "$CORPUS" = enwik9 ]; then
      test "$(wc -c < work/body)" -eq 170545870
      test "$(tail -c +9 work/body | sha256sum | cut -d' ' -f1)" = c35dc7550332a891a391af01904c294d1b58579271e8b505654d738b5748fd22
    fi
    mode=crown; parts=(work/body);;
  quant_stream)
    xz -dc master-key/masterkey.xz > work/key.raw
    /usr/bin/time -v -o evidence/encode.time "$room" enc work/key.raw 2 "$src" "$n" work/body
    mode=quant_stream; parts=(work/body master-key/masterkey.xz);;
  quant_rooms)
    xz -dc master-key/masterkey.xz > work/key.raw
    /usr/bin/time -v -o evidence/encode.time "$room" pack work/key.raw 2 "$src" work/body work/stubs
    mode=quant_rooms; parts=(work/body work/stubs master-key/masterkey.xz);;
  pnp_omnibit)
    test "$CORPUS" = enwik9-prefix10m
    CONTEST_INPUT="$src" CONTEST_OUT="$PWD/work" cargo +1.81.0 test --release --locked --offline --manifest-path upstream-pnp/native/Cargo.toml --lib comparative_funnel_contest::common_byte_input -- --nocapture
    mode=pnp_omnibit; parts=(work/omnibit.bin);;
  *) exit 1;;
esac
# Use FNL1 original framing with all required components. Every candidate
# is built, independently extracted and decoded before it can be scored.
spec="$mode"; total=0
for part in "${parts[@]}"; do spec="$spec:$part"; total=$((total+$(wc -c < "$part"))); done
work/funnel pack "$n" work/input.sha work/archive.fnl "$spec"
archive_bytes=$(wc -c < work/archive.fnl)
archive_sha=$(sha256sum work/archive.fnl | cut -d' ' -f1)
work/funnel unpack work/archive.fnl work/decoded
dest="$PWD/work/decoded"
test "$(cat "$dest/mode")" = "$mode"
test "$(cat "$dest/size")" -eq "$n"
case "$mode" in
  raw) cp "$dest/0" "$dest/restored";;
  gzip) /usr/bin/time -v -o evidence/decode.time gzip -dc "$dest/0" > "$dest/restored";;
  bzip2) /usr/bin/time -v -o evidence/decode.time bzip2 -dc "$dest/0" > "$dest/restored";;
  xz) /usr/bin/time -v -o evidence/decode.time xz -dc "$dest/0" > "$dest/restored";;
  zstd) /usr/bin/time -v -o evidence/decode.time zstd -q -dc "$dest/0" > "$dest/restored";;
  crown) /usr/bin/time -v -o evidence/decode.time work/crown decode "$dest/0" "$dest/restored";;
  quant_stream) xz -dc "$dest/1" > "$dest/key"; /usr/bin/time -v -o evidence/decode.time "$room" dec "$dest/key" 2 "$dest/0" "$n" "$dest/restored";;
  quant_rooms) xz -dc "$dest/2" > "$dest/key"; /usr/bin/time -v -o evidence/decode.time "$room" unpack "$dest/key" 2 "$dest/0" "$dest/restored";;
  pnp_omnibit) CONTEST_ARCHIVE="$dest/0" CONTEST_RESTORED="$dest/restored" cargo +1.81.0 test --release --locked --offline --manifest-path upstream-pnp/native/Cargo.toml --lib comparative_funnel_contest::decode_funnel_archive -- --nocapture;;
esac
cmp "$src" "$dest/restored"
test "$(sha256sum "$dest/restored" | cut -d' ' -f1)" = "$sha"
sha256sum "$dest/restored" | cut -d' ' -f1 | xxd -r -p | cmp "$dest/source.sha256" -
echo "WIKI_RESULT|corpus=$CORPUS|arm=$ARM|input_bytes=$n|source_sha256=$sha|components_bytes=$total|funnel_bytes=$archive_bytes|bpc_exact=$((8*archive_bytes))/$n|archive_sha256=$archive_sha|restore=EXACT"
if [[ "$ARM" = quant_* ]]; then
  key=$(wc -c < master-key/masterkey.xz)
  echo "WIKI_SHARED_KEY|corpus=$CORPUS|arm=$ARM|bytes=$((archive_bytes-key))|key_bytes=$key|bpc_exact=$((8*(archive_bytes-key)))/$n|scope=SHARED_KEY"
fi
