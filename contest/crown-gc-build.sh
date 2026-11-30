#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
mkdir -p work evidence
orig=upstream-crown/crown-codec/rust/variants/vc65.rs
test "$(git hash-object "$orig")" = 308f0aa08d248add9bd8211159fb60c5295c0283
test "$(git hash-object upstream-pnp/native/src/prism.rs)" = fd1ba37e2211c45564e0cc66708c7b2d3cfe5731
test "$(git hash-object rust/src/main.rs)" = c836e8f0fc478d641c9fee00f38b5be6d5ba20c4
test "$(grep -Fc '(0.3 * 65536.0) as i32' "$orig")" -eq 2
test "$(grep -c '^fn main() {' "$orig")" -eq 1
# Exact positive truncation: floor(3*65536/10)=19660.
# The discarded legacy CLI had floating timing/BPC reporting; our integer CLI replaces it.
sed '/^fn main() {/,$d' "$orig" | sed 's/^const TBITS: u32 = 28;/const TBITS: u32 = 26;/; s/(0\.3 \* 65536\.0) as i32/19660i32/g; /^use std::time::Instant;/d; /^use std::fs;/d' > work/crown-integer.rs
test "$(grep -Fc '19660i32' work/crown-integer.rs)" -eq 2
test "$(grep -c '^const TBITS: u32 = 26;' work/crown-integer.rs)" -eq 1
export CROWN_SOURCE="$PWD/work/crown-integer.rs"
sources=(work/crown-integer.rs contest/crown-regenerated.rs upstream-pnp/native/src/prism.rs contest/fnl-stream.rs rust/src/main.rs)
for src in "${sources[@]}"; do
  # Supplement compiler lints with a fail-closed check of code outside line comments.
  if sed 's@//.*@@' "$src" | grep -En '(^|[^[:alnum:]_])(f32|f64|as_secs_f32|as_secs_f64)([^[:alnum:]_]|$)|(^|[^[:alnum:]_.])[0-9][0-9_]*\.[0-9]|(^|[^[:alnum:]_])[0-9][0-9_]*[eE][+-]?[0-9]'; then
    echo "FLOAT_SOURCE_REJECT|path=$src"; exit 1
  fi
done
for pair in 'contest/crown-regenerated.rs:crown-calibrated' 'contest/fnl-stream.rs:fnl-stream' 'rust/src/main.rs:quant'; do
  src=${pair%:*}; bin=${pair#*:}
  rustup run 1.81.0 clippy-driver --edition=2021 -O -D unknown_lints -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss "$src" -o "work/$bin"
  rustc +1.81.0 --edition=2021 -O --emit=llvm-ir "$src" -o "work/$bin.ll"
  if grep -En ' = (fneg|fadd|fsub|fmul|fdiv|frem|fcmp|fptosi|fptoui|sitofp|uitofp|fpext|fptrunc) ' "work/$bin.ll"; then
    echo "FLOAT_IR_REJECT|crate=$bin"; exit 1
  fi
  echo "INTEGER_CRATE_PASS|crate=$bin|rust=1.81.0|clippy=FLOAT_ARITHMETIC_FORBIDDEN|llvm_float_ops=0|unsafe=FORBIDDEN" | tee -a evidence/INTEGER.hbp
done
sha256sum "$orig" "${sources[@]}" work/*.ll > evidence/INTEGER_SOURCE.sha256
echo 'INTEGER_PATCH|initial_weight=19660|legacy_cli=REMOVED|width=26|source_scope=COMPILED_PROJECT_CRATES' | tee -a evidence/INTEGER.hbp
