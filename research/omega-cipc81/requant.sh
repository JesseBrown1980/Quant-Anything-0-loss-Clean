#!/bin/bash
# Requant the complete existing paid root, not a digest or a sample.
# Original native 3200-byte room codec is unchanged. This shell only orchestrates
# authenticated reversible nesting and storage accounting.
set -euo pipefail
src=$(realpath "$1")
codec=$(realpath "$2")
master=$(realpath "$3")
out=$(realpath -m "$4")
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
tar --sort=name --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -cf "$tmp/bundle.tar" -C "$src" .
bytes=$(stat -c%s "$tmp/bundle.tar")
original=$(find "$src" -type f -printf '%s\n' | awk '{s+=$1}END{print s}')
xz -6 -c "$tmp/bundle.tar" > "$tmp/control.tar.xz"
printf 'QUANT81_TARGET|original_paid_bytes=%s|bundle_bytes=%s|direct_tar_xz_bytes=%s\n' "$original" "$bytes" "$(stat -c%s "$tmp/control.tar.xz")"
"$codec" drill "$tmp/bundle.tar" "$tmp/descriptor.qr"
test "$(stat -c%s "$tmp/descriptor.qr")" -eq 3200
best=9223372036854775807
best_mode=none
for mode in master order1 order2; do
  d="$tmp/$mode"
  mkdir -p "$d"
  order=2
  case "$mode" in
    master) xz -dc "$master" > "$tmp/model.raw";;
    order1) order=1; "$codec" train "$tmp/model.raw" "$order" "$tmp/bundle.tar";;
    order2) "$codec" train "$tmp/model.raw" "$order" "$tmp/bundle.tar";;
  esac
  xz -6 -c "$tmp/model.raw" > "$d/model.xz"
  xz -6 -c "$codec" > "$d/codec.xz"
  cp "$tmp/descriptor.qr" "$d/"
  cp "$(dirname "$0")/play.sh" "$d/"
  printf '%s\n' "$order" > "$d/ORDER"
  printf '%s\n' "$mode" > "$d/MODE"
  printf '%s\n' "$bytes" > "$d/BUNDLE_BYTES"
  (cd "$tmp"; sha256sum bundle.tar) > "$d/BUNDLE.sha256"
  input="$tmp/bundle.tar"
  for level in 1 2 3 4; do
    "$codec" pack "$tmp/model.raw" "$order" "$input" "$tmp/next.rooms" "$tmp/next.stubs"
    n=$(stat -c%s "$tmp/next.rooms"); stub=$(stat -c%s "$tmp/next.stubs")
    test "$n" -gt 0; test "$((n%3200))" -eq 0
    test "$stub" -eq "$((n/3200*8))"
    "$codec" unpack "$tmp/model.raw" "$order" "$tmp/next.rooms" "$tmp/back"
    cmp "$input" "$tmp/back"
    rm "$tmp/back"
    inbytes=$(stat -c%s "$input")
    inhash=$(sha256sum "$input" | cut -d' ' -f1)
    roomhash=$(sha256sum "$tmp/next.rooms" | cut -d' ' -f1)
    stubhash=$(sha256sum "$tmp/next.stubs" | cut -d' ' -f1)
    row="FLOOR81|level=$level|input_bytes=$inbytes|input_sha=$inhash|room_bytes=$n|room_sha=$roomhash|stub_bytes=$stub|stub_sha=$stubhash"
    if (( level>1 )); then
      old=$(( $(stat -c%s "$d/rooms.bin") + $(stat -c%s "$d/stubs.bin") ))
      # Count the added lineage row, and a margin for manifest size changes.
      if (( n+stub+${#row}+128 >= old )); then
        printf '%s|mode=%s|admission=HOLD|exact=1\n' "$row" "$mode"
        rm "$tmp/next.rooms" "$tmp/next.stubs"
        break
      fi
    fi
    printf '%s\n' "$row" >> "$d/CHAIN.hbp"
    printf '%s|mode=%s|admission=RETAIN_CANDIDATE|exact=1\n' "$row" "$mode"
    mv "$tmp/next.rooms" "$d/rooms.bin"
    mv "$tmp/next.stubs" "$d/stubs.bin"
    input="$d/rooms.bin"
  done
  (cd "$d"; sha256sum * > "$tmp/manifest")
  mv "$tmp/manifest" "$d/SHA256SUMS"
  paid=$(find "$d" -type f -printf '%s\n' | awk '{s+=$1}END{print s}')
  printf 'QUANT81_CANDIDATE|mode=%s|paid_bytes=%s|rooms=%s|levels=%s|master_bytes=%s|original_paid_bytes=%s|descriptor_only=0\n' "$mode" "$paid" "$(( $(stat -c%s "$d/rooms.bin")/3200 ))" "$(wc -l < "$d/CHAIN.hbp")" "$(stat -c%s "$d/model.xz")" "$original"
  if (( paid < best )); then
    best=$paid;best_mode=$mode
  fi
  rm "$tmp/model.raw"
done
cp -a "$tmp/$best_mode/." "$out/"
admission=HOLD
if (( best < original )); then admission=CANDIDATE_GAIN; fi
printf 'QUANT81_SELECTION|mode=%s|paid_bytes=%s|original_paid_bytes=%s|delta=%s|admission=%s|independent_play=PENDING\n' "$best_mode" "$best" "$original" "$((best-original))" "$admission"
