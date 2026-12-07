#!/usr/bin/env bash
set -euo pipefail
orig=upstream-crown/crown-codec/rust/variants/vc65.rs
test "$(git hash-object "$orig")" = 308f0aa08d248add9bd8211159fb60c5295c0283
test "$(git hash-object upstream-pnp/native/src/prism.rs)" = fd1ba37e2211c45564e0cc66708c7b2d3cfe5731
mkdir -p work
python3 - <<'PY'
from pathlib import Path
s=Path("upstream-crown/crown-codec/rust/variants/vc65.rs").read_text()
s=s.split("fn main() {")[0]
assert s.count("(0.3 * 65536.0) as i32")==2
changes={
"const TBITS: u32 = 28;":"const TBITS: u32 = 26;",
"(0.3 * 65536.0) as i32":"19660i32",
"use std::fs;":"",
"use std::time::Instant;":"",
"hist: Vec<u8>,":"hist: History,",
"hist: Vec::new(),":"hist: History::new(),",
"&self.hist[n - o..]":"&self.hist.recent()[self.hist.recent().len()-o..]",
"&self.hist[n - MO..]":"&self.hist.recent()[self.hist.recent().len()-MO..]",
"self.hist[self.match_ptr as usize]":"self.hist.get(self.match_ptr as usize)",
"self.hist[n - 1]":"self.hist.recent()[self.hist.recent().len()-1]",
"self.hist[n-1]":"self.hist.recent()[self.hist.recent().len()-1]",
"self.hist[n-2]":"self.hist.recent()[self.hist.recent().len()-2]",
"self.hist[n-3]":"self.hist.recent()[self.hist.recent().len()-3]",
"self.hist[n-4]":"self.hist.recent()[self.hist.recent().len()-4]",
}
for a,b in changes.items():
    assert a in s,a
    s=s.replace(a,b)
assert "self.hist[" not in s and "hist: Vec" not in s
Path("work/crown-disk.rs").write_text(s)
PY
export CROWN_SOURCE="$PWD/work/crown-disk.rs"
rustup toolchain install 1.81.0 --profile minimal --component clippy
rustup run 1.81.0 clippy-driver --edition=2021 -O -F unsafe_code -F clippy::float_arithmetic -F clippy::float_cmp -F clippy::cast_precision_loss research/omega-cipc70/cipc70_predictor.rs -o omega70
rustc +1.81.0 --edition=2021 -O --emit=llvm-ir research/omega-cipc70/cipc70_predictor.rs -o work/stream.ll
if grep -En ' = (fneg|fadd|fsub|fmul|fdiv|frem|fcmp|fptosi|fptoui|sitofp|uitofp|fpext|fptrunc) ' work/stream.ll;then exit 1;fi
./omega70 address-check
./omega70 prism-check
