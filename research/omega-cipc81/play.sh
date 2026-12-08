#!/bin/bash
# No source or lookup bank outside this paid package is used during PLAY.
set -euo pipefail
sha256sum -c SHA256SUMS
out=$(realpath -m "$1")
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xz -dc codec.xz > "$work/codec"
xz -dc model.xz > "$work/model"
chmod 700 "$work/codec"
order=$(cat ORDER)
[[ "$order" == 1 || "$order" == 2 ]]
test "$(stat -c%s descriptor.qr)" -eq 3200
mapfile -t rows < CHAIN.hbp
test "${#rows[@]}" -ge 1
test "${#rows[@]}" -le 4
field() { local r="$1" k="$2"; printf '%s\n' "$r" | tr '|' '\n' | sed -n "s/^$k=//p"; }
current="$PWD/rooms.bin"
for (( j=${#rows[@]}-1; j>=0; j-- )); do
  row="${rows[j]}"
  [[ "$row" == FLOOR81\|* ]]
  test "$(field "$row" level)" -eq "$((j+1))"
  n=$(field "$row" room_bytes)
  [[ "$n" =~ ^[0-9]+$ ]]
  test "$n" -gt 0; test "$((n%3200))" -eq 0
  test "$(stat -c%s "$current")" -eq "$n"
  printf '%s  %s\n' "$(field "$row" room_sha)" "$current" | sha256sum -c -
  if (( j==${#rows[@]}-1 )); then
    test "$(stat -c%s stubs.bin)" -eq "$((n/3200*8))"
    test "$(stat -c%s stubs.bin)" -eq "$(field "$row" stub_bytes)"
    printf '%s  stubs.bin\n' "$(field "$row" stub_sha)" | sha256sum -c -
  fi
  "$work/codec" unpack "$work/model" "$order" "$current" "$work/back"
  test "$(stat -c%s "$work/back")" -eq "$(field "$row" input_bytes)"
  printf '%s  %s\n' "$(field "$row" input_sha)" "$work/back" | sha256sum -c -
  mv "$work/back" "$work/current"
  current="$work/current"
done
mv "$current" "$work/bundle.tar"
test "$(stat -c%s "$work/bundle.tar")" -eq "$(cat BUNDLE_BYTES)"
manifest="$PWD/BUNDLE.sha256"
(cd "$work"; sha256sum -c "$manifest")
"$work/codec" drill "$work/bundle.tar" "$work/replay.qr"
cmp descriptor.qr "$work/replay.qr"
mkdir "$work/restored"
tar -xf "$work/bundle.tar" -C "$work/restored"
if [[ -d "$work/restored/wiki" ]]; then
  (cd "$work/restored/wiki"; sha256sum -c SHA256SUMS; bash play.sh "$out/enwik9")
  test "$(stat -c%s "$out/enwik9")" -eq 1000000000
  printf '159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc  %s\n' "$out/enwik9" | sha256sum -c -
  printf 'QUANT81_REPLAY|scope=full_enwik9|source_bytes=1000000000|archive_exact=1|inner_play_exact=1\n'
else
  (cd "$work/restored/shadow"; sha256sum -c SHA256SUMS; bash play.sh play "$out/shadow")
  (cd "$work/restored/inherit"; sha256sum -c SHA256SUMS; bash play.sh "$out/inherit")
  (cd "$work/restored/glyph"; sha256sum -c SHA256SUMS; bash play.sh "$out/glyph")
  test "$(find "$out/shadow" -name '*.bin' -printf '%s\n' | awk '{s+=$1}END{print s}')" -eq 6377328
  test "$(find "$out/inherit" -name '*.bin' -printf '%s\n' | awk '{s+=$1}END{print s}')" -eq 19131984
  test "$(find "$out/glyph" -name '*.key' -printf '%s\n' | awk '{s+=$1}END{print s}')" -eq 27702
  printf 'QUANT81_REPLAY|scope=wave_system|wave_bytes=25509312|key_bytes=27702|archive_exact=1|inner_play_exact=1\n'
fi
