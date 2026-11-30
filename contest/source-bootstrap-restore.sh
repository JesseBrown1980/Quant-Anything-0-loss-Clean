#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
mkdir -p work
rustup run 1.81.0 clippy-driver --edition=2021 -O -D unknown_lints -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss bootstrap.rs -o work/bootstrap
rustc +1.81.0 --edition=2021 -O --emit=llvm-ir bootstrap.rs -o work/bootstrap.ll
work/bootstrap check
work/bootstrap unpack source.blz work/archive.fnl work/tools/crown-integer.rs work/tools/contest/crown-calibrated.rs work/tools/upstream-pnp/native/src/prism.rs work/tools/upstream-pnp/policy/PRISM_SOURCE_PIN.hbi work/tools/fnl-stream.rs
echo '38995b862fcd79f2af3a3665d7e6cf3806dc508ceb73ff7ff40bb87430d5e7e7  work/archive.fnl' | sha256sum -c -
export CROWN_SOURCE="$PWD/work/tools/crown-integer.rs"
for spec in contest/crown-calibrated:crown fnl-stream:fnl; do
  src=${spec%:*}; bin=${spec#*:}
  rustup run 1.81.0 clippy-driver --edition=2021 -O -D unknown_lints -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss "work/tools/$src.rs" -o "work/$bin"
  rustc +1.81.0 --edition=2021 -O --emit=llvm-ir "work/tools/$src.rs" -o "work/$bin.ll"
done
if grep -En ' = (fneg|fadd|fsub|fmul|fdiv|frem|fcmp|fptosi|fptoui|sitofp|uitofp|fpext|fptrunc) ' work/*.ll; then exit 1; fi
work/crown prism-check
work/fnl unpack work/archive.fnl work/payload
test "$(cat work/payload/size)" -eq 1000000000
test "$(cat work/payload/mode)" = enwik9-b26-m11
printf '%s' 159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc | xxd -r -p | cmp work/payload/source.sha256 -
echo 'BOOTSTRAP_TOOLS_PASS|archive_sha256=EXACT|restored_decoder_build=PASS|source_corpus_present=NO'
if [ "${1:-full}" = check ]; then exit 0; fi
test "${1:-full}" = full
start=$(date +%s%N)
work/crown decode work/payload/0 restored.enwik9 11
end=$(date +%s%N)
test "$(wc -c < restored.enwik9)" -eq 1000000000
echo '159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc  restored.enwik9' | sha256sum -c -
echo "BOOTSTRAP_FULL_PASS|source_bytes=1000000000|decode_ns=$((end-start))|restore=EXACT"
