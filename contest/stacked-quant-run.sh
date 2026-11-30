#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
mkdir -p work evidence
sha0=38995b862fcd79f2af3a3665d7e6cf3806dc508ceb73ff7ff40bb87430d5e7e7
source_sha=159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc
size(){ wc -c < "$1"; }
digest(){ sha256sum "$1" | cut -d' ' -f1; }
if [ "$1" = encode ]; then
  test "$(size incoming/work/archive.fnl)" -eq 169898306
  test "$(digest incoming/work/archive.fnl)" = "$sha0"
  mv incoming/work/archive.fnl work/current
  grep '  master-key/masterkey.xz$' SHA256SUMS | sha256sum -c -
  xz -dc master-key/masterkey.xz > work/key.raw
  keybytes=$(size master-key/masterkey.xz)
  prev="$sha0"
  printf 'HBPHEADER|schema=stacked-quant.v1|seal=HBI-HBP-SHA-SH-HASH\n' > evidence/STACK.hbp
  printf 'HBIHEADER|schema=stacked-quant.index.v1\n' > evidence/STACK.hbi
  for w in 14 12 10; do
    n=$(size work/current)
    insha=$(digest work/current)
    printf '%s' "$insha" | xxd -r -p > work/current.sha
    /usr/bin/time -v -o "evidence/split-$w.time" work/stacked-quant split "$w" work/current work/parent.raw work/selector.raw
    p=$(size work/parent.raw); q=$(size work/selector.raw)
    /usr/bin/time -v -o "evidence/parent-$w.time" work/quant enc work/key.raw 2 work/parent.raw "$p" work/parent.quant
    /usr/bin/time -v -o "evidence/selector-$w.time" work/quant enc work/key.raw 2 work/selector.raw "$q" work/selector.quant
    pc=$(size work/parent.quant); qc=$(size work/selector.quant)
    # Every candidate includes the same two-component FNL1 frame; using
    # either Quant lane requires the actual compressed key and its 8-byte length.
    best=$((p+q)); choice=00
    for c in 10 01 11; do
      a=$p; b=$q
      if [[ "$c" = 1* ]]; then a=$pc; fi
      if [[ "$c" = *1 ]]; then b=$qc; fi
      cost=$((a+b+keybytes+8))
      if (( cost < best )); then best=$cost; choice=$c; fi
    done
    a=work/parent.raw; b=work/selector.raw
    if [[ "$choice" = 1* ]]; then a=work/parent.quant; fi
    if [[ "$choice" = *1 ]]; then b=work/selector.quant; fi
    parts=("$a" "$b")
    if [ "$choice" != 00 ]; then parts+=(master-key/masterkey.xz); fi
    work/fnl-stream pack "$n" work/current.sha "sq$w-$choice" "${parts[@]}" > work/next
    m=$(size work/next); outsha=$(digest work/next)
    row="STACK_FLOOR|from=$((1<<w))|to=$((1<<(w-2)))|input_bytes=$n|parent_raw=$p|selector_raw=$q|parent_quant=$pc|selector_quant=$qc|key_bytes=$keybytes|choice=$choice|output_bytes=$m|delta=$((m-n))|bpc_exact=$((8*m))/1000000000|input_sha256=$insha|output_sha256=$outsha|sh=${outsha:0:16}|prev_hash=$prev"
    rowsha=$(printf '%s' "$row" | sha256sum | cut -d' ' -f1)
    chain=$(printf '%s|%s' "$prev" "$rowsha" | sha256sum | cut -d' ' -f1)
    line="$row|receipt_sha=$rowsha|hash=$chain"
    offset=$(size evidence/STACK.hbp)
    printf '%s\n' "$line" >> evidence/STACK.hbp
    printf 'HBI|from=%s|offset=%s|len=%s|hbp_sha256=%s|hash=%s\n' "$((1<<w))" "$offset" "$(printf '%s\n' "$line" | wc -c)" "$(printf '%s\n' "$line" | sha256sum | cut -d' ' -f1)" "$chain" >> evidence/STACK.hbi
    printf '%s\n' "$line"
    prev="$chain"
    rm work/current work/{parent,selector}.{raw,quant}
    mv work/next work/current
  done
  mv work/current work/stack.fnl
  rm work/key.raw
  printf 'STACK_ANCHOR|hbp_sha256=%s|hbi_sha256=%s|hash=%s|archive_sha256=%s\n' "$(digest evidence/STACK.hbp)" "$(digest evidence/STACK.hbi)" "$prev" "$(digest work/stack.fnl)" | tee evidence/STACK.anchor
  sha256sum work/stack.fnl > evidence/STACK.sha256
else
  test "$1" = decode
  test ! -e incoming/work/archive.fnl
  test ! -e work/input
  cp incoming/evidence/{STACK.hbp,STACK.hbi,STACK.anchor,STACK.sha256} evidence/
  mv incoming/work/stack.fnl work/stack.fnl
  sha256sum -c evidence/STACK.sha256
  mv work/stack.fnl work/current
  for w in 10 12 14; do
    row=$(grep "^STACK_FLOOR|from=$((1<<w))|" evidence/STACK.hbp)
    field(){ printf '%s\n' "$row" | tr '|' '\n' | sed -n "s/^$1=//p"; }
    test "$(digest work/current)" = "$(field output_sha256)"
    test "$(size work/current)" -eq "$(field output_bytes)"
    rm -rf work/back
    work/fnl-stream unpack work/current work/back
    n=$(cat work/back/size)
    test "$n" -eq "$(field input_bytes)"
    mode=$(cat work/back/mode)
    choice=${mode#sq$w-}
    case "$choice" in 00|01|10|11) ;; *) exit 1;; esac
    test "$mode" = "sq$w-$choice"
    test "$choice" = "$(field choice)"
    glyphs=$(((8*n+w-1)/w))
    plen=$(((glyphs*(w-2)+7)/8)); qlen=$(((glyphs*2+7)/8))
    test "$plen" -eq "$(field parent_raw)"; test "$qlen" -eq "$(field selector_raw)"
    if [ "$choice" != 00 ]; then
      xz -dc work/back/2 > work/key.raw
    fi
    if [[ "$choice" = 1* ]]; then
      work/quant dec work/key.raw 2 work/back/0 "$plen" work/parent.raw
    else cp work/back/0 work/parent.raw; fi
    if [[ "$choice" = *1 ]]; then
      work/quant dec work/key.raw 2 work/back/1 "$qlen" work/selector.raw
    else cp work/back/1 work/selector.raw; fi
    work/stacked-quant join "$w" "$n" work/parent.raw work/selector.raw work/next
    test "$(size work/next)" -eq "$n"
    test "$(digest work/next)" = "$(field input_sha256)"
    printf '%s' "$(digest work/next)" | xxd -r -p | cmp work/back/source.sha256 -
    echo "STACK_REVERSE|from=$((1<<(w-2)))|to=$((1<<w))|bytes=$n|sha256=$(digest work/next)|restore=EXACT" | tee -a evidence/REVERSE.hbp
    rm -f work/current work/parent.raw work/selector.raw work/key.raw
    mv work/next work/current
  done
  test "$(size work/current)" -eq 169898306
  test "$(digest work/current)" = "$sha0"
  rm -rf work/back
  work/fnl-stream unpack work/current work/back
  test "$(cat work/back/mode)" = enwik9-b26-m11
  test "$(cat work/back/size)" -eq 1000000000
  printf '%s' "$source_sha" | xxd -r -p | cmp work/back/source.sha256 -
  /usr/bin/time -v -o evidence/strict-crown-decode.time work/crown-calibrated decode work/back/0 work/restored 11 | tee evidence/strict-crown-decode.hbp
  test "$(size work/restored)" -eq 1000000000
  test "$(digest work/restored)" = "$source_sha"
  final=$(grep '^STACK_FLOOR|from=1024|' evidence/STACK.hbp | tr '|' '\n' | sed -n 's/^output_bytes=//p')
  echo "STACK_FULL_PASS|source_bytes=1000000000|initial_archive_bytes=169898306|final_archive_bytes=$final|bpc_exact=$((8*final))/1000000000|source_sha256=$source_sha|restore=EXACT|integer_decoder=PASS" | tee evidence/RESULT.hbp
  rm work/restored
fi
