# Original Quant recovery — November 30, 2026

The operator requested the original combined quant architecture, not a new
record codec. This is a source preservation and recovery branch, not an
implementation claim. The original 28-slot registry and 62-entry lattice
are retained without changing the count conventions. SOURCE-PINS.hbp records
owner commits and Git blobs. Historical JS/CJS text is archived as reference
only; no Node or floating-point runtime is introduced into the native test.

## Actual shipped engine definitions (June 11 code-grounded receipt)

- JL: normalize source; SHA256(seed|row|col) first 12 hex digits modulo 6
  gives +sqrt(3) for 0, -sqrt(3) for 1, zero otherwise. Sum weighted source
  and divide by sqrt(target_dimension); round projection to 12 places.
- Turbo: L=2^bits-1, s=(max-min)/L (1 if constant), q=clamp(round((x-min)/s),0,L).
- Polar: r=sqrt(x²+y²), angle=atan2(y,x) modulo 2pi; codes round(r/radiusScale)
  and round(angle*L/(2pi)), clamped; radiusScale=maxRadius/L or 1 if zero.
- Triple: r=sqrt(x²+y²+z²), theta=acos(z/r) (zero at r=0), phi=atan2(y,x)
  modulo 2pi. Quantize radius, theta/pi and phi/(2pi) to L levels;
  approximate inverse (r sin(theta) cos(phi), r sin(theta) sin(phi), r cos(theta)).
- Zeta: original cylinder classification index mod 3, index mod 6,
  floor(index/6), prime-power class, transition checks; source retained.
- von Mangoldt: binder prime-power classification; source retained.
- Quadruple: Polar+Turbo+JL+Zeta composition, not the benchmark's four buckets.
- JS: runtime lane exists, but original Johnson-Strugueweiss formula is
  explicitly unimplemented in the recovered June 11 receipt. HOLD rather
  than substitute a histogram or Jensen-Shannon.
- Jesse Quant / OmniQuant: level-local quants -> exact representation ->
  cube -> watcher -> exact level translation -> repeat.

## Separate Q8 fast-tail formulas from original quant8(msg)

D=1024; h=(i*2654435761)>>>0; signed bucket accumulation into h & 1023,
negative if h & 0x80000000. Preserve original JS number conversion semantics
when porting (not silently replace with modular multiplication at large i).
M=max(1e-12,max(abs(proj))); v=proj/M.
Turbo round(127*v); sign bit v<0; Zeta min(15,trunc(-log2(abs(v)))) with
abs(v)<1e-9 mapped to 15. Triple v>0.33 => +1, v<-0.33 => -1, else 0.
Quad v>0.5 => 3, v>0 => 2, v>-0.5 => 1, else 0.
Histogram at (turbo+128)&255; prime power accumulator counts prime as 1,
powers p^k as k+1 for k<=3, 5 for k>3, only nonzero turbo lanes.
The 3200-byte serialization is Turbo 1024 + signs 128 + Zeta 1024 +
histogram 1024. Scale, triple, quad, accumulator not in this packet.
This is a sketch, not the original pack/unpack fixed-size entropy-coded rooms.

## Restoration scope

Original Path2 CRT, HBI/HBP and Prism source anchors recorded. Keep all exact
representation and recovery operators alongside the quantitative analysis;
do not count a lossy sketch as an independent lossless payload. Keep
semantic/watcher roles separate. Source recovery for the original JS formula,
Stage2 cube source, word glyph/shard cube and distributed GNN/white-room
components remains open. The native integer implementation requires original
oracle parity, including rounding/threshold/tie behavior. No source port or
combined lossless execution claimed here.

PR21's 5.084160512 package BPC belongs only to its experimental record adapter
and the original order-2 room codec; not the combined Quant architecture.
Do not launch another full corpus run until a bounded original-operator
composition passes native parity, exact readback and complete paid-byte accounting.

## Recovery follow-up (November 30)

Stage2 was located in Q-PRISM-human-organoid-neural-stream-as-a-high-dimensional-control,
default branch acer/qprism-muscle-sim-2026-07-01, immutable b4a21a25381d6920b7aab92c94c3c3e1420fc9e4.
The authoritative original Rust Host-8 cube contract, original Python reference and specification are
preserved. This resolves the previous repository/path HOLD. The tuple's original raw-body reference
remains referential. The provisional Zeta channel in the Python reference is not certified parity.
The native contract exposes FNV1a64 handles, SHA256 prefix content handles, Brown-Hilbert 1024-ary
midpoint injection, 11 selector axes, and exact 256<->1024 rebase. It does not implement a standalone
raw-body inverse or execute the quant on metal.

The original first-floor Glyph Hyperstack corrective head d47b44bd57622d77f62bb22d5ac6357f5b38621a
has been recovered along with its spec. This is the actual inverse-catalog minting pipeline: 30
prime watchers in ten triads, three cycles of ten passes, positive gain g=2*nonoverlap-6,
Bobby consensus, exact recursive expansion, byte SHA readback at every pass. This is an internal
ledger, not serialized archive BPC. Original source is preserved, native parity remains open.

White Room engine, GNN forward-genius and EWMA graph-feed code, and GULP were recovered.
These are historical reference texts and have not been integrated or executed here. Their import
dependencies and trained checkpoint distinction must be preserved: deterministic scorer or routing
weights are not a claim of a trained neural checkpoint.

JS Johnson-Strugueweiss and the exact six-Quant star remain HOLD: searches of public repo
trees, historical branch and prior supplied materials found no original mathematical formula
for JS, and no verified exact source for the 243-spoke/1458-leaf composition. No substitute
will be supplied. The original June 11 receipt calls JS unimplemented, not a histogram.

PR21 full 1GB test now passed both source and GGUF SHA checks (run 46466082639), but package BPC
5.084160512 remains a failed compression objective. Do not repeat that experiment as if it tested
the combined Quant lattice. RECOVERY2.hbp supersedes the earlier Stage2 source-location HOLD,
not the original source or its scope restrictions.
