#!/usr/bin/env bash
set -euo pipefail
root="$PWD"
src="$root/work/input"
out="$root/work"
room="$root/rust/target/release/asolaria_codex"
case "$KIND" in
  real_text) cp upstream-pnp/native/PRL_TEMPORAL_MEMORY_FABRIC_PREDICTION_PROTOCOL.md "$src";;
  real_code) cp upstream-crown/crown-codec/rust/variants/vc65.rs "$src";;
  *) work/corpus "$KIND" "$src";;
esac
n=$(wc -c < "$src")
sha256sum "$src" | cut -d' ' -f1 | xxd -r -p > work/input.sha
sha=$(sha256sum "$src" | cut -d' ' -f1)
echo "SOURCE|name=$KIND|bytes=$n|sha256=$sha"
row(){
  local arm="$1" file="$2" restored="$3" extra="$4"
  cmp "$src" "$restored"
  local payload total
  payload=$(wc -c < "$file")
  total=$((payload+extra))
  echo "RESULT|source=$KIND|arm=$arm|input_bytes=$n|payload_bytes=$payload|extra_bytes=$extra|total_bytes=$total|bpc_exact=$((8*total))/$n|restore=EXACT"
}
cp "$src" work/raw.restored
row raw "$src" work/raw.restored 0
gzip -n -9 -c "$src" > work/gzip.bin
gzip -dc work/gzip.bin > work/gzip.restored
row gzip work/gzip.bin work/gzip.restored 0
bzip2 -9 -c "$src" > work/bzip2.bin
bzip2 -dc work/bzip2.bin > work/bzip2.restored
row bzip2 work/bzip2.bin work/bzip2.restored 0
xz -9 -c "$src" > work/xz.bin
xz -dc work/xz.bin > work/xz.restored
row xz work/xz.bin work/xz.restored 0
xz -dc master-key/masterkey.xz > work/key.raw
key_bytes=$(wc -c < master-key/masterkey.xz)
"$room" enc work/key.raw 2 "$src" "$n" work/key-stream.bin
"$room" dec work/key.raw 2 work/key-stream.bin "$n" work/key-stream.restored
row quant_stream_shared_key work/key-stream.bin work/key-stream.restored 8
row quant_stream_full_key work/key-stream.bin work/key-stream.restored "$((key_bytes+8))"
"$room" pack work/key.raw 2 "$src" work/rooms.bin work/stubs.bin
"$room" unpack work/key.raw 2 work/rooms.bin work/rooms.restored
stub_bytes=$(wc -c < work/stubs.bin)
row quant_rooms_shared_key work/rooms.bin work/rooms.restored "$stub_bytes"
row quant_rooms_full_key work/rooms.bin work/rooms.restored "$((stub_bytes+key_bytes))"
CONTEST_INPUT="$src" CONTEST_OUT="$out" cargo +1.81.0 test --release --locked --offline --manifest-path upstream-pnp/native/Cargo.toml --lib comparative_funnel_contest::common_byte_input -- --nocapture
row pnp_identity work/identity.bin work/identity.restored 0
row pnp_omnibit40 work/omnibit.bin work/omnibit.restored 0
# Original VC65 is legacy research: its source includes historical float
# initializers/reporting, and k=10 may exceed runner memory. Never shrink k.
arms=("raw:$src" "quant_stream:work/key-stream.bin:master-key/masterkey.xz" "quant_rooms:work/rooms.bin:work/stubs.bin:master-key/masterkey.xz" "pnp_omnibit:work/omnibit.bin")
if timeout 300 work/crown encode "$src" work/crown.bin && timeout 300 work/crown decode work/crown.bin work/crown.restored; then
  row crown_vc65 work/crown.bin work/crown.restored 0
  arms+=("crown:work/crown.bin")
else
  echo "HOLD|source=$KIND|arm=crown_vc65|reason=legacy_original_k10_resource_or_execution_failure"
fi
work/funnel pack "$n" work/input.sha work/funnel-original.bin "${arms[@]}"
work/funnel pack "$n" work/input.sha work/funnel-all.bin "${arms[@]}" "gzip:work/gzip.bin" "bzip2:work/bzip2.bin" "xz:work/xz.bin"
for arm in original all; do
  dest="$out/unpack-$arm"
  work/funnel unpack "work/funnel-$arm.bin" "$dest"
  mode=$(cat "$dest/mode")
  length=$(cat "$dest/size")
  case "$mode" in
    raw) cp "$dest/0" "$dest/restored";;
    quant_stream) xz -dc "$dest/1" > "$dest/key"; "$room" dec "$dest/key" 2 "$dest/0" "$length" "$dest/restored";;
    quant_rooms) xz -dc "$dest/2" > "$dest/key"; "$room" unpack "$dest/key" 2 "$dest/0" "$dest/restored";;
    pnp_omnibit) CONTEST_ARCHIVE="$dest/0" CONTEST_RESTORED="$dest/restored" cargo +1.81.0 test --release --locked --offline --manifest-path upstream-pnp/native/Cargo.toml --lib comparative_funnel_contest::decode_funnel_archive -- --nocapture;;
    crown) work/crown decode "$dest/0" "$dest/restored";;
    gzip) gzip -dc "$dest/0" > "$dest/restored";;
    bzip2) bzip2 -dc "$dest/0" > "$dest/restored";;
    xz) xz -dc "$dest/0" > "$dest/restored";;
    *) exit 1;;
  esac
  sha256sum "$dest/restored" | cut -d' ' -f1 | xxd -r -p | cmp "$dest/source.sha256" -
  row "funnel_$arm" "work/funnel-$arm.bin" "$dest/restored" 0
  echo "FUNNEL_WINNER|source=$KIND|arm=$arm|mode=$mode"
  cp "work/funnel-$arm.bin" evidence/
done
echo "CONTEST_PASS|source=$KIND|scope=PUBLIC_FIXTURE|json=0"
