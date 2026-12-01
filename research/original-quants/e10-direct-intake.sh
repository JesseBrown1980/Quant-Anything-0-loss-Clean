#!/usr/bin/env bash
# Original Enwik10 only. Historical drill identity control, not the unrecovered JL/HRM funnel.
set -euo pipefail
if [[ -z "${E10_SOURCE_URL:-}" || "${E10_SOURCE_URL:-}" != https://* ]]; then
  echo "HOLD: exact HTTPS Enwik10 source required"; exit 2
fi
case "${E10_ENCODING:-raw}" in
  raw) decoder=cat;;
  bz2) decoder="bzip2 -dc";;
  gz) decoder="gzip -dc";;
  *) echo "HOLD: unsupported encoding"; exit 2;;
esac
cd "$(git rev-parse --show-toplevel)"
expected=14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52
codex_expected=5669430ce73dc7268a0a8d51e82edb4550d63be07b29533c981e8ee6ecd67f1f
rustup run 1.81.0 cargo build --release --manifest-path rust/Cargo.toml
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkfifo "$work/hash-input"
sha256sum <"$work/hash-input" >"$work/source.sha" &
hp=$!
start=$(date +%s%N)
set +e
timeout 300 bash -c '
  set -euo pipefail
  curl --fail --location --proto "=https" --proto-redir "=https" --connect-timeout 15 --silent --show-error "$1" \
    | $3 | head -c 10000000001 | tee "$2/hash-input" \
    | rust/target/release/asolaria_codex drill /dev/stdin "$2/body.qr" >"$2/drill.hbp"
' _ "$E10_SOURCE_URL" "$work" "$decoder"
rc=$?
if (( rc != 0 )); then
  kill "$hp" 2>/dev/null || true
  wait "$hp" 2>/dev/null || true
  echo "E10_SOURCE_HOLD|exit=$rc|raw_persisted=0|reason=stream_failure_or_300s_deadline"
  exit "$rc"
fi
wait "$hp"; hr=$?
set -e
((hr==0)) || exit "$hr"
elapsed_ns=$(( $(date +%s%N) - start ))
read -r digest _ <"$work/source.sha"
cat "$work/drill.hbp"
[[ "$digest" == "$expected" ]] || { echo "E10_SOURCE_HOLD|sha256=$digest|reason=source_identity_mismatch"; exit 3; }
grep -Eq 'streamed_bytes=10000000000\|' "$work/drill.hbp"
echo "$codex_expected  $work/body.qr" | sha256sum -c -
cmp "$work/body.qr" codexes/enwik10.qr
out="${E10_OUTPUT_DIR:-e10-derived}"
mkdir -p "$out"
cp "$work/body.qr" "$out/enwik10.qr"
cp "$work/drill.hbp" "$out/drill.hbp"
printf 'E10_STREAM_CONTROL_PASS|bytes=10000000000|sha256=%s|codex_sha256=%s|elapsed_ns=%s|raw_persisted=0|scope=historical_drill_identity_control|original_GGUF_ladder=NOT_RUN\n' "$digest" "$codex_expected" "$elapsed_ns" | tee "$out/source.hbp"
