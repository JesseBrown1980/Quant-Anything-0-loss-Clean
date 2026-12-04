#!/usr/bin/env bash
# Run from repository root. SRC must be the actual pinned corpus or its exact prefix.
set -euo pipefail
src=$(realpath "$1")
arm="$2"
scope="$3"
case "$scope" in
  full) n=10000000000; expected=14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52;;
  prefix) n=95823079; expected=65775c95ba220e9cc45bf6f2e80ce2ab738a78e1bb89ed9dbfa29f8a5980835b;;
  *) exit 2;;
esac
test "$(wc -c < "$src")" -eq "$n"
test "$(sha256sum "$src" | cut -d' ' -f1)" = "$expected"
mkdir -p work evidence
printf '%s' "$expected" | xxd -r -p > work/input.sha
# Full archive, extraction and codec output have separately paid disk space.
# Reject inadequate disk before spending CPU, rather than silently truncate.
free=$(df -B1 --output=avail work | tail -1)
if [ "$free" -lt "$((3*n+100000000))" ]; then
  echo "HOLD|scope=$scope|arm=$arm|reason=DISK_BUDGET|free_bytes=$free"; exit 3
fi
if [ "$scope" = full ] && { [ "$arm" = crown ] || [ "$arm" = quant_stream ]; }; then
  echo "HOLD|scope=full|arm=$arm|reason=ORIGINAL_CODEC_WHOLE_FILE_MEMORY_REQUIRES_SEPARATE_HIGH_MEMORY_MACHINE"; exit 3
fi
quant="$PWD/work/quant"
case "$arm" in
  quant_rooms)
    xz -dc master-key/masterkey.xz > work/key.raw
    /usr/bin/time -v -o evidence/encode.time "$quant" pack work/key.raw 2 "$src" work/body work/stubs
    if [ "$scope" = full ]; then
      test "$(wc -c < work/body)" -eq 4675001600
      test "$(wc -c < work/stubs)" -eq 11687504
    fi
    parts=(work/body work/stubs master-key/masterkey.xz);;
  quant_stream)
    xz -dc master-key/masterkey.xz > work/key.raw
    /usr/bin/time -v -o evidence/encode.time "$quant" enc work/key.raw 2 "$src" "$n" work/body
    parts=(work/body master-key/masterkey.xz);;
  crown)
    /usr/bin/time -v -o evidence/encode.time work/crown encode "$src" work/body
    parts=(work/body);;
  gzip) /usr/bin/time -v -o evidence/encode.time gzip -n -9 -c "$src" > work/body; parts=(work/body);;
  bzip2) /usr/bin/time -v -o evidence/encode.time bzip2 -9 -c "$src" > work/body; parts=(work/body);;
  xz) /usr/bin/time -v -o evidence/encode.time xz -T1 -9 -c "$src" > work/body; parts=(work/body);;
  zstd) /usr/bin/time -v -o evidence/encode.time zstd -q -19 -T1 -c "$src" > work/body; parts=(work/body);;
  *) exit 2;;
esac
work/fnl-stream pack "$n" work/input.sha "$arm" "${parts[@]}" > work/archive.fnl
size=$(wc -c < work/archive.fnl)
hash=$(sha256sum work/archive.fnl | cut -d' ' -f1)
# Free original encoded component files before extracting actual archive.
rm -f work/body work/stubs work/key.raw
work/fnl-stream unpack work/archive.fnl work/extracted
d="$PWD/work/extracted"
test "$(cat "$d/mode")" = "$arm"
test "$(cat "$d/size")" -eq "$n"
cmp "$d/source.sha256" work/input.sha
# Stream conventional decoders to byte-compare; Quant writes to a FIFO.
case "$arm" in
  gzip) /usr/bin/time -v -o evidence/decode.time gzip -dc "$d/0" | cmp "$src" -;;
  bzip2) /usr/bin/time -v -o evidence/decode.time bzip2 -dc "$d/0" | cmp "$src" -;;
  xz) /usr/bin/time -v -o evidence/decode.time xz -dc "$d/0" | cmp "$src" -;;
  zstd) /usr/bin/time -v -o evidence/decode.time zstd -q -dc "$d/0" | cmp "$src" -;;
  crown) /usr/bin/time -v -o evidence/decode.time work/crown decode "$d/0" "$d/restored"; cmp "$src" "$d/restored";;
  quant_rooms|quant_stream)
    if [ "$arm" = quant_rooms ]; then
      xz -dc "$d/2" > "$d/key"
      # Independently check every stored stub against its 3200-byte room.
      work/stubcheck "$d/0" "$d/1"
      cmd=("$quant" unpack "$d/key" 2 "$d/0" "$d/restored")
    else
      xz -dc "$d/1" > "$d/key"
      cmd=("$quant" dec "$d/key" 2 "$d/0" "$n" "$d/restored")
    fi
    mkfifo "$d/restored"
    cmp "$src" "$d/restored" & pid=$!
    trap 'kill "$pid" 2>/dev/null || true' EXIT
    /usr/bin/time -v -o evidence/decode.time "${cmd[@]}"
    wait "$pid"; trap - EXIT;;
esac
echo "ENWIK10_RESULT|scope=$scope|arm=$arm|source_bytes=$n|source_sha256=$expected|archive_bytes=$size|bpc_exact=$((8*size))/$n|archive_sha256=$hash|restore=EXACT"
