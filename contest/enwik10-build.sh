#!/usr/bin/env bash
set -euo pipefail
mkdir -p work evidence
test "$(git hash-object rust/src/main.rs)" = c836e8f0fc478d641c9fee00f38b5be6d5ba20c4
grep '  master-key/masterkey.xz$' SHA256SUMS | sha256sum -c -
rustc +1.81.0 --edition=2021 -O rust/src/main.rs -o work/quant
rustc +1.81.0 --edition=2021 -O contest/fnl-stream.rs -o work/fnl-stream
sed -n '25,93p' rust/src/main.rs > work/quant-sha.rs
QUANT_SOURCE="$PWD/work/quant-sha.rs" rustc +1.81.0 --edition=2021 -O contest/stubcheck.rs -o work/stubcheck
if [ "${1:-}" = crown ]; then
  test "$(git hash-object upstream-crown/crown-codec/rust/variants/vc65.rs)" = 308f0aa08d248add9bd8211159fb60c5295c0283
  CROWN_SOURCE="$PWD/upstream-crown/crown-codec/rust/variants/vc65.rs" rustc +1.81.0 --edition=2021 -O contest/crown_original_wrapper.rs -o work/crown
fi
