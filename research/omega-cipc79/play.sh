#!/bin/bash
# Same player and accounting for each inheritance policy.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xz -dc seed-player.xz > "$work/seed"
xz -dc inherit-player.xz > "$work/inherit"
chmod 700 "$work/seed" "$work/inherit"
mkdir "$work/wire"
xz -dc wire.tar.xz | tar -xf - -C "$work/wire"
"$work/inherit" play initial.bank "$work/wire" "$work/channels"
mkdir -p "$1"
for gen in 0 1 2; do
  for group in 0 1 2; do
    a=$((2*group)); b=$((a+1))
    dest="$1/g$gen-k$group.bin"
    cat "$work/channels/g$gen-c$a.bin" "$work/channels/g$gen-c$b.bin" > "$dest"
    "$work/seed" "$dest" "$work/key"
    cmp "$work/key" "keys/g$gen-k$group.key"
  done
done
# Ordered parent/child linkage; all commitments are paid.
previous=$(cat parent-keys/0.key parent-keys/1.key parent-keys/2.key | sha256sum | cut -d' ' -f1)
for gen in 0 1 2; do
  current=$(cat "keys/g$gen-k0.key" "keys/g$gen-k1.key" "keys/g$gen-k2.key" | sha256sum | cut -d' ' -f1)
  printf 'GEN79|generation=%s|parent=%s|child=%s\n' "$gen" "$previous" "$current"
  previous="$current"
done > "$work/lineage"
cmp "$work/lineage" LINEAGE.hbp
manifest="$PWD/EXPECTED.sha256"
(cd "$1"; sha256sum -c "$manifest")
