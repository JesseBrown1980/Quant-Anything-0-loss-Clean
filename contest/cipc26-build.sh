#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
mkdir -p bundle work
orig=upstream-crown/crown-codec/rust/variants/vc65.rs
test "$(git hash-object "$orig")" = 308f0aa08d248add9bd8211159fb60c5295c0283
test "$(git hash-object upstream-pnp/native/src/prism.rs)" = fd1ba37e2211c45564e0cc66708c7b2d3cfe5731
test "$(git hash-object rust/src/main.rs)" = c836e8f0fc478d641c9fee00f38b5be6d5ba20c4
test "$(git hash-object contest/cipc26-reference.rs)" = 9a0ea9a9585ff93ef20bba5bedcd5bf8511cf2fb
test "$(git hash-object contest/cipc26-fnl.rs)" = aa082e5d88b31ac7e24ffa9aaf34bcdc87f70624
test "$(grep -Fc '(0.3 * 65536.0) as i32' "$orig")" -eq 2
sed '/^fn main() {/,$d' "$orig" | sed 's/^const TBITS: u32 = 28;/const TBITS: u32 = 26;/; s/(0\.3 \* 65536\.0) as i32/19660i32/g; /^use std::time::Instant;/d; /^use std::fs;/d' > work/crown-integer.rs
export CROWN_SOURCE="$PWD/work/crown-integer.rs"
rustup toolchain install 1.81.0 --profile minimal --component clippy
for p in 'contest/cipc26-crown.rs:crown' 'contest/cipc26-reference.rs:reference' 'contest/cipc26-fnl.rs:fnl' 'rust/src/main.rs:quant';do
 src=${p%:*};bin=${p#*:}
 rustup run 1.81.0 clippy-driver --edition=2021 -O -D unknown_lints -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss "$src" -o "bundle/$bin"
 rustc +1.81.0 --edition=2021 -O --emit=llvm-ir "$src" -o "work/$bin.ll"
 if grep -En ' = (fneg|fadd|fsub|fmul|fdiv|frem|fcmp|fptosi|fptoui|sitofp|uitofp|fpext|fptrunc) ' "work/$bin.ll";then exit 1;fi
done
sha256sum "$orig" upstream-pnp/native/src/prism.rs contest/cipc26*.rs work/crown-integer.rs rust/src/main.rs > bundle/BUILD-SOURCES.sha256
bundle/crown prism-check
grep '  master-key/masterkey.xz$' SHA256SUMS | sha256sum -c -
cp master-key/masterkey.xz bundle/source-recovery.key.xz
cp research/acer-contract/cipc02_wiki10_manifest.json bundle/wiki10.json
git rev-parse HEAD > bundle/HEAD
