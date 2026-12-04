#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence work
# Public file inventory only. Read pinned HF revision, not mutable main.
for name in asolaria asolaria-aether; do
  repo="Jessedbrown/$name"
  curl -fsSL --retry 4 "https://huggingface.co/api/models/$repo?blobs=true" > "work/$name.metadata"
  rev=$(jq -er '.sha | select(test("^[0-9a-f]{40}$"))' "work/$name.metadata")
  jq -r --arg repo "$repo" --arg rev "$rev" '.siblings[] | "HF_FILE|repo="+$repo+"|revision="+$rev+"|path="+.rfilename+"|bytes="+((.size // -1)|tostring)+"|lfs_sha256="+(.lfs.sha256 // "NONE")' "work/$name.metadata" > "evidence/$name.inventory.hbp"
  cat "evidence/$name.inventory.hbp"
  # Smallest original GGUF with complete LFS hash, bounded to 64 MiB per repo.
  entry=$(jq -r '[.siblings[] | select((.rfilename|endswith(".gguf")) and (.size!=null) and (.size<=67108864) and (.size>0) and (.lfs.sha256!=null))] | sort_by(.size) | first // empty | [.rfilename,.size,.lfs.sha256] | @tsv' "work/$name.metadata")
  if [ -z "$entry" ]; then echo "HF_HOLD|repo=$repo|reason=NO_HASHED_GGUF_WITHIN_64MIB_BUDGET" | tee -a evidence/RESULT.hbp; continue; fi
  IFS=$'\t' read -r file size hash <<< "$entry"
  urlpath=$(printf '%s' "$file" | jq -sRr 'split("/")|map(@uri)|join("/")')
  curl -fsSL --retry 4 --max-filesize 67108864 "https://huggingface.co/$repo/resolve/$rev/$urlpath" > "work/$name.gguf"
  test "$(wc -c < "work/$name.gguf")" -eq "$size"
  test "$(sha256sum "work/$name.gguf" | cut -d' ' -f1)" = "$hash"
  test "$(head -c 4 "work/$name.gguf")" = GGUF
  # Original Path2 library and unchanged original driver. Keep three selected
  # leaves, delete every other leaf and the original, then decode.
  work/path2 black "work/$name.gguf" "work/$name-leaves"
  work/path2 hold "work/$name-leaves" 0 1 "$size" | tee "work/$name.hold"
  grep 'outcome=HELD.*bytes_emitted=0' "work/$name.hold"
  rm "work/$name.gguf"
  for i in 1 3 5 6; do rm "work/$name-leaves/leaf-cylinder-$i.u32"; done
  work/path2 white "work/$name-leaves" 0 2 4 "$size" "work/$name.restored"
  test "$(wc -c < "work/$name.restored")" -eq "$size"
  test "$(sha256sum "work/$name.restored" | cut -d' ' -f1)" = "$hash"
  leaves=$(find "work/$name-leaves" -type f -printf '%s\n' | awk '{n+=$1}END{printf "%.0f",n}')
  # 8-byte size + 3 one-byte selectors + 32-byte source hash (ledger charge).
  paid=$((leaves+43))
  echo "HF_PATH2|repo=$repo|revision=$rev|path=$file|bytes=$size|sha256=$hash|leaves_bytes=$leaves|paid_bytes=$paid|bpc_exact=$((8*paid))/$size|restore=EXACT|scope=MODEL_FILE_RECOVERY_NOT_INFERENCE" | tee -a evidence/RESULT.hbp
done
test -s evidence/RESULT.hbp
