# Algorithms-of-Asolaria historical branch audit — 2026-11-30

Scope: read-only historical source review, plus independent integer enumeration of the RIME sphere label. No historical source changed, no new codec or corpus run.

## Source roots
- Algorithms-of-Asolaria main d399d13093c7947605682da3ef769bfd8cbe9535 (148 tree entries).
- liris/rime-omega-rebuild-20260723 a94abccd93b9bd42724840eaf26924a3db683d2a (408 tree entries).
- claude/repo-movement-ifzeru 30cb6e2a1551a9c7955f82eaf9e2b9fb85521c51 (275 entries).
- acer/e10-dual-triangle-20260719 19c3a8592a6553862debdcaa76774fc02ad1b7a0 (180 entries).
- Remaining branch heads inspected by tree comparison; no proof of exhaustive historical commit or private local-source recovery.

Historical main already documents 512-merge multilevel BPE + zstd (2.599976 / 2.601792 / 2.612672 BPC, first 1 MB enwik8); not the original full Quant engine. Its composed-paths formula map records 0.049536 marginal wire BPC with eight already-retained exact bodies; state is charged separately. The conditional N-LENS XOR residual measures 0.395800 BPC for a 98%-correlated retained view; this is not a standalone archive rate.

## Historical branch priority pins (Git blob SHA)
- tools/honest-compressor/FULL-DISCLOSURE/FULL-SYSTEM-MANIFEST.txt 5ed9b72cbd68faa268619566cfa90710bff5e641
- tools/honest-compressor/trijection/JESSE-LAWS.md 88cbb94a612fa7f81fc694e90d110f8f273e3dba (Law 15 freeze/play; Law 16 27-coset dimension; July 21 forensic correction)
- tools/honest-compressor/rust/variants/vc65.rs a7269ee4f898eab603e2e982f4276509dbe121fd
- tools/honest-compressor/sgram/enwik8_sgram_seal.txt a36c84e482949704a65ee803ee3bf3f7cda66149
- tools/honest-compressor/glyph-enwik9/glyph_invent.py  (owner branch pinned above)
- tools/honest-compressor/glyph-enwik9/glyph_enwik9_results.json 9219f117af5567d50598c9cfe3e3a3e08c71b1af
- tools/honest-compressor/trijection/rime_play_enwik9.py 9f242edb7ae1172081663e5babc084565477b7e3
- tools/honest-compressor/trijection/rime_play_enwik9_FULL.txt 0171ac7982c0b27444a6105e603fab6f06e90c1d
- tools/honest-compressor/trijection/RIME-EXTERNAL-SPEC.md b46f2c38f9c392cb7071526407936c610c2212d9

## Evidence boundaries
Historical VC65 receipt-backed values: 2.0209 BPC first 1MB enwik9, 1.7529 BPC 10MB enwik9, 1.7464 BPC 100MB enwik8 (10 shards, total 21,830,082 bytes incl decoder source). 1.3645 full enwik9 and 1.6168 100MB claims are unconfirmed per July 21 correction, not acceptance targets already met. VC65 is adaptive and does not load the frozen GGUF catalog; core integer math, but reporting uses f64. Its TBITS=28 dense allocations are large; memory budgeting required.

Glyph language experiment reports exact token-expansion SHA across full enwik9; 16,384 merges, 356,446,126 tokens, 131,072-byte table and 2.0826 empirical order-1 BPC. This is a model-cost estimate, not serialized entropy-coded archive; model costs and first-symbol/framing need accounting. The first 50MB training portion is included in full corpus, not an entirely unseen holdout. GGUF catalog (131,296 B, 4096 words) + WRT decreased raw length 23% but increased actual coder payload 11,211 B before catalog cost, per RESULTS-cloud-seat.md.

## New counterexample to historical RIME playback entropy claim
Historical rime_play_enwik9.py maps v to s=7^((97v+13) mod 256) mod 1000081, then uses sym=s & 255 in the probability model. Exhaustive integer enumeration of the 256 symbols gives 256 distinct sphere points but only 173 distinct low-byte labels. v=1 and v=10 give points 393298 and 606034, both low label 82. The low-byte label is not bijective. The historical 3.0788 BPC is therefore not a verified rate for invertible byte labels, and the first-100k inverse check tests full sphere points, not low-byte labels or a compressed stream. The model updates each symbol, so it is prequential rather than an immutable probability bank.

Reproduce (Python integer-only):
```python
p, g = 1000081, 7
points = [pow(g, (97*v+13)%256, p) for v in range(256)]
assert len(set(points)) == 256
assert len({s & 255 for s in points}) == 173
assert points[1] == 393298 and points[10] == 606034
assert points[1] & 255 == points[10] & 255 == 82
```

Proposed separately labeled correction: use the existing affine exponent permutation as the byte label; verify all 256 labels and all 256 inverse points. Do not promote a cross-entropy value as stored bytes. Verify frozen catalog/bank immutability and separately measure deterministic prequential state. Use actual coded stream and a fresh decoder with only paid state. Preserve the existing historical code and receipts unchanged.

## Next target
1. Recover and pin the original VC65 and RIME bank/play source, do bounded reproduction with explicit resource cap. Separate original reference from any integer-only Rust reporting or memory change.
2. Test original RIME full point and collision-free exponent labeling; compare byte versus label counts under correctly relabeled model, reject historical truncation.
3. Execute actual coded unseen-data playback using frozen language and decoder-available context, then compare original adaptive VC65 control, frozen catalog, and Path-1 / Path-2 conditional route. Do not conflate marginal wire and standalone storage.
4. Original Johnson-Strugueweiss formula and exact six-Quant star implementation remain HOLD. 6 signed apex faces (3 involution pairs) are not evidence for that star.

No replacement compressor introduced. This audit is not an execution receipt for VC65 or a complete source review of every historical file.
