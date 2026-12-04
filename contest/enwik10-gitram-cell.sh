#!/usr/bin/env bash
set -euo pipefail
id=$(printf '%02d' "$CELL")
mkdir -p work evidence
(cd source && sha256sum -c MANIFEST.sha256)
expected=$(awk -F'|' -v k="$id" '$1==k {print $2}' source/SHARDS.hbp)
test "${#expected}" -eq 64
gzip -dc "source/part-$id.gz" > work/input
n=500000000
test "$(wc -c < work/input)" -eq "$n"
test "$(sha256sum work/input | cut -d' ' -f1)" = "$expected"
printf '%s' "$expected" | xxd -r -p > work/input.sha
root="$PWD"
quant="$root/work/quant"
decode(){
  local mode="$1" d="$2" output="$3"
  case "$mode" in
    raw) cp "$d/0" "$output";;
    crown) work/crown decode "$d/0" "$output";;
    gzip) gzip -dc "$d/0" > "$output";;
    bzip2) bzip2 -dc "$d/0" > "$output";;
    xz) xz -dc "$d/0" > "$output";;
    zstd) zstd -q -dc "$d/0" > "$output";;
    quant_stream) xz -dc "$d/1" > "$d/key"; "$quant" dec "$d/key" 2 "$d/0" "$n" "$output";;
    quant_rooms) work/stubcheck "$d/0" "$d/1"; xz -dc "$d/2" > "$d/key"; "$quant" unpack "$d/key" 2 "$d/0" "$output";;
    *) return 1;;
  esac
}
best=9223372036854775807
for arm in raw quant_stream quant_rooms gzip bzip2 xz zstd crown; do
  rm -rf work/candidate work/body work/stubs work/key.raw work/check work/candidate.fnl
  case "$arm" in
    raw) parts=(work/input);;
    quant_stream) xz -dc master-key/masterkey.xz > work/key.raw; "$quant" enc work/key.raw 2 work/input "$n" work/body; parts=(work/body master-key/masterkey.xz);;
    quant_rooms) xz -dc master-key/masterkey.xz > work/key.raw; "$quant" pack work/key.raw 2 work/input work/body work/stubs; parts=(work/body work/stubs master-key/masterkey.xz);;
    gzip) gzip -n -9 -c work/input > work/body; parts=(work/body);;
    bzip2) bzip2 -9 -c work/input > work/body; parts=(work/body);;
    xz) xz -T1 -9 -c work/input > work/body; parts=(work/body);;
    zstd) zstd -q -19 -T1 -c work/input > work/body; parts=(work/body);;
    crown) work/crown encode work/input work/body; parts=(work/body);;
  esac
  work/fnl-stream pack "$n" work/input.sha "$arm" "${parts[@]}" > work/candidate.fnl
  work/fnl-stream unpack work/candidate.fnl work/candidate
  test "$(cat work/candidate/mode)" = "$arm"
  test "$(cat work/candidate/size)" -eq "$n"
  cmp work/candidate/source.sha256 work/input.sha
  decode "$arm" work/candidate work/check
  cmp work/input work/check
  bytes=$(wc -c < work/candidate.fnl)
  echo "SHARD_ARM|cell=$id|arm=$arm|bytes=$bytes|source_sha256=$expected|restore=EXACT"
  if [ "$bytes" -lt "$best" ]; then best=$bytes; winner=$arm; mv work/candidate.fnl evidence/selected.fnl; fi
done
rm -rf work/candidate work/body work/stubs work/key.raw work/check work/candidate.fnl work/input
# Independent archive-only inverse: the source is no longer present.
work/fnl-stream unpack evidence/selected.fnl work/reverse
test "$(cat work/reverse/mode)" = "$winner"
test "$(cat work/reverse/size)" -eq "$n"
decode "$winner" work/reverse work/reconstructed
test "$(wc -c < work/reconstructed)" -eq "$n"
test "$(sha256sum work/reconstructed | cut -d' ' -f1)" = "$expected"
gzip -1 -n -c work/reconstructed > evidence/reconstructed.gz
echo "SHARD_PASS|cell=$id|offset=$((CELL*n))|source_bytes=$n|sha256=$expected|winner=$winner|archive_bytes=$best|restore=EXACT"
