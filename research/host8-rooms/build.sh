#!/usr/bin/env bash
# Builds the pinned control engine (omega70) and the Host 8 room arm (omega70h8) from the same source.
# Set H8_LOCAL_TOOLCHAIN=1 to use the installed Rust instead of the pinned 1.81 (record the deviation), or
# H8_RUST_BIN=/usr/lib/rust-1.81/bin to use a Rust 1.81.0 installed outside rustup (Ubuntu rustc-1.81 packages).
set -euo pipefail
if [[ -n "${H8_RUST_BIN:-}" ]]; then
  "$H8_RUST_BIN/rustc" --version | grep -q '^rustc 1\.81\.0 '
  sed -e '/rustup toolchain install/d' -e "s|rustup run 1.81.0 clippy-driver|$H8_RUST_BIN/clippy-driver|" -e "s|rustc +1.81.0|$H8_RUST_BIN/rustc|" \
    research/omega-cipc70/build.sh > work-build-local.sh
  bash work-build-local.sh; rm work-build-local.sh
  CLIPPY=("$H8_RUST_BIN/clippy-driver"); RUSTC=("$H8_RUST_BIN/rustc")
elif [[ "${H8_LOCAL_TOOLCHAIN:-0}" == 1 ]]; then
  sed -e '/rustup toolchain install/d' -e 's/rustup run 1.81.0 clippy-driver/clippy-driver/' -e 's/rustc +1.81.0/rustc/' \
    research/omega-cipc70/build.sh > work-build-local.sh
  bash work-build-local.sh; rm work-build-local.sh
  CLIPPY=(clippy-driver); RUSTC=(rustc)
else
  bash research/omega-cipc70/build.sh
  CLIPPY=(rustup run 1.81.0 clippy-driver); RUSTC=(rustc +1.81.0)
fi
for variant in h8 h8deep; do
  if [[ "$variant" == h8deep ]]; then python3 research/host8-rooms/make_h8.py deep; else python3 research/host8-rooms/make_h8.py; fi
  export CROWN_SOURCE="$PWD/work/crown-disk-$variant.rs"
  "${CLIPPY[@]}" --edition=2021 -O -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss research/omega-cipc70/cipc70_predictor.rs -o "omega70$variant"
  "${RUSTC[@]}" --edition=2021 -O --emit=llvm-ir research/omega-cipc70/cipc70_predictor.rs -o "work/stream-$variant.ll"
  if grep -En ' = (fneg|fadd|fsub|fmul|fdiv|frem|fcmp|fptosi|fptoui|sitofp|uitofp|fpext|fptrunc) ' "work/stream-$variant.ll"; then exit 1; fi
  "./omega70$variant" address-check
  "./omega70$variant" prism-check
done
