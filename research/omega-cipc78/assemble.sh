#!/bin/bash
# CIPC78: paid-root assembly of accepted seed and shadow players.
# No new seed format. No original wave data at PLAY.
set -euo pipefail
action="$1"
if [[ "$action" == freeze ]]; then
  seedroot="$2"; shadowroot="$3"; destination="$4"; mode="$5"
  [[ "$mode" == direct || "$mode" == shadow ]]
  (cd "$seedroot"; sha256sum -c SHA256SUMS)
  (cd "$shadowroot"; sha256sum -c ROOT.sha256)
  mkdir -p "$destination/keys" "$destination/bank"
  cp "$seedroot"/keys/*.key "$destination/keys/"
  cp "$seedroot"/seed-player.xz "$seedroot"/law-player.xz "$seedroot"/EXPECTED.sha256 "$destination/"
  printf '%s\n' "$mode" > "$destination/MODE"
  if [[ "$mode" == shadow ]]; then cp "$shadowroot/shadow-player.xz" "$destination/"; fi
  for g in 0 1 2; do
    key="$destination/keys/$g.key"
    [[ "$(stat -c%s "$key")" == 3078 ]]
    id=$(sha256sum "$key" | cut -d' ' -f1)
    if [[ "$mode" == direct ]]; then
      d="$seedroot/bank/$id"
    else
      d="$shadowroot/group-$g"
    fi
    # Pack only the chosen bank, including ordered shadow commitments where applicable.
    tar --sort=name --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - -C "$d" . | xz -6 > "$destination/bank/$id.tar.xz"
  done
  cp "$0" "$destination/play.sh"
  (cd "$destination"; find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$destination.tmp-manifest"
  mv "$destination.tmp-manifest" "$destination/SHA256SUMS"
  paid=$(find "$destination" -type f -printf '%s\n' | awk '{s+=$1}END{print s}')
  bank=$(find "$destination/bank" -type f -printf '%s\n' | awk '{s+=$1}END{print s}')
  printf 'INTEGRATE78_FREEZE|mode=%s|keys=9234|bank_bytes=%s|paid_bytes=%s|source_bytes=6377328\n' "$mode" "$bank" "$paid"
elif [[ "$action" == play ]]; then
  out=$(realpath -m "$2")
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  mode=$(cat MODE)
  [[ "$mode" == direct || "$mode" == shadow ]]
  xz -dc seed-player.xz > "$work/seed"
  xz -dc law-player.xz > "$work/law"
  chmod 700 "$work/seed" "$work/law"
  if [[ "$mode" == shadow ]]; then
    xz -dc shadow-player.xz > "$work/shadow"
    chmod 700 "$work/shadow"
    mkdir "$work/tree"
  fi
  mkdir -p "$out"
  for g in 0 1 2; do
    key="keys/$g.key"
    [[ "$(stat -c%s "$key")" == 3078 ]]
    id=$(sha256sum "$key" | cut -d' ' -f1)
    [[ -f "bank/$id.tar.xz" ]]
    if [[ "$mode" == direct ]]; then
      mkdir "$work/direct-$g"
      tar -xJf "bank/$id.tar.xz" -C "$work/direct-$g"
      "$work/law" play "$work/direct-$g/signed.law" "$work/a"
      "$work/law" play "$work/direct-$g/absolute.law" "$work/b"
      cat "$work/a" "$work/b" > "$out/$g.bin"
      "$work/seed" "$out/$g.bin" "$work/replayed.key"
      cmp "$key" "$work/replayed.key"
    else
      d="$work/tree/group-$g"
      mkdir "$d"
      tar -xJf "bank/$id.tar.xz" -C "$d"
      (cd "$d"; sha256sum -c GROUP.sha256; for s in 0 1 2; do sha256sum -c "branch-$s.sha256"; done)
    fi
  done
  if [[ "$mode" == shadow ]]; then
    "$work/shadow" play "$work/tree" "$work/packets"
    for g in 0 1 2; do
      a=$((2*g)); b=$((a+1))
      "$work/law" play "$work/packets/original-$a.law" "$work/a"
      "$work/law" play "$work/packets/original-$b.law" "$work/b"
      cat "$work/a" "$work/b" > "$out/$g.bin"
      "$work/seed" "$out/$g.bin" "$work/replayed.key"
      cmp "keys/$g.key" "$work/replayed.key"
    done
  fi
  for g in 0 1 2; do [[ "$(stat -c%s "$out/$g.bin")" == 2125776 ]]; done
  manifest="$PWD/EXPECTED.sha256"
  (cd "$out"; sha256sum -c "$manifest")
else
  exit 2
fi
