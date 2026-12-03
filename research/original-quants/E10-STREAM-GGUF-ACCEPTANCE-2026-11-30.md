# E10 streaming GGUF acceptance contract — 2026-11-30

Operator direction: stream the exact Enwik10 source directly into temporary GitRAM, freeze a GGUF, recursively quant the GGUF and toolset using original functions. No raw corpus persisted in the repository, artifacts, caches or runner files. 50 s first freeze, 300 s entire chain are targets, not measurements.

Source identity: length 10000000000, SHA256 14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52; historic codex SHA256 5669430ce73dc7268a0a8d51e82edb4550d63be07b29533c981e8ee6ecd67f1f. November 14 original receipt: 375.6 s drill, repeat 365 s, Path1 131.9 s exact from retained store. Codex-only undrill failed. Exact historical public source URL not recovered; public alternative Enwik10 files are not assumed identical.

Original references:
- Algorithms-of-Asolaria d399d13093c7947605682da3ef769bfd8cbe9535 ASOLARIA-COMBINED-QUANT-LATTICE-2026-07-13.md blob a812d82a9875160a219ce12d89f59766f7cd7e93.
- tools/behcs/behcs_ladder_roundtrip.py blob d45488aa8b8348c88253c497927ecb1d259f7ca8: exact 5-byte/4-glyph rebase, rate 1.
- historical hyperbehcs-core.cjs blob a81796acaed1f9ad46c8cf8be23dd92430398bd4: normalize, Achlioptas JL, scalar Turbo, polar/spherical; no exact JL inverse demonstrated. Zeta source blob 2334462bae7849c54de6d9273bbbb0c03812685c: exact n=6*ring+phase, domain n<1000000. Prime-power label is classification, not sufficient to reconstruct arbitrary n. Need original operator renormalization and composition, no substitute.
- Quant-anything-0-loss b93c03bce3da9ad194842f8a0d5577c576aa22de enwik10-codex/RESULT-ENWIK10-CODEX-20261114.hbp blob 6a3306efe9b3437f42da2e0f02625cedaa5ae62f.
- Original Rust drill at main 8511ad0607788518f2b0c4687ee3fcf69873353d rust/src/main.rs. This order-2 codex is not the JL/Zeta/von Mangoldt stack; use only as known source identity control.
- GitRAM main e01425204b58dc680d1f3106410ff9ce71260b0d. Stateless fan-out and required all-checkpoint fan-in.

Gates:
1. Source acquisition: raw HTTPS stream (or explicit streaming decompression). Check exact byte count and SHA before promotion, no truncation or silent substitution.
2. Control: original Rust drill from stdin; verify historic codex. GGUF I32 tensor of 800 lanes can freeze the descriptor with source identity. This is a descriptor GGUF, not original HRM sphere or learned model, nor a lossless offline body.
3. Original JL renormalization, Zeta and von Mangoldt functions: recover actual reversible joint operator, then stream into frozen function bank. Distinguish stateful global drill from independent 20-leaf summaries; do not combine folded per-shard codexes as if associative.
4. 16384-symbol floor (14 bits) as provisional interpretation of operator's 16000/ladder; confirm actual historical floor before promotion. Rebase alone conserves bits; every shrinking rung must show exact readback, or source-backed resolution with complete dependency manifest. Pay metadata, frozen banks and toolset separately. No substitute entropy coder.
5. Toolset: pin exact source revisions and executable tool dependencies; quantify actual code archive plus all retained external dependencies. Source-backed tool references not self-contained executable compression.
6. Verify final GGUF -> each ancestor GGUF -> original exact byte SHA; classify SOURCE_BACKED if readback needs original Internet bytes. Standalone PASS only when network and original source disabled and all dependencies paid. Measure wall-clock from first network byte through final verification, and separately queue/download/processing/sealing/readback. 10GB/50s = 200 MB/s uncompressed; 10GB/300s = 33.33 MB/s minimum for one pass. 20 equal 500MB shards need 10 MB/s each in 50s excluding overhead, assuming source permits independent byte ranges.
7. Missing source URL and missing original renormalization/HRM GGUF smelter are HOLD, not silent fallback. No full 10GB run launched by this contract.

CR04 hosted original glyph oracle run 46499237285 completed; enwik8 and enwik9 first 1MiB identical (not independent corpora). Exact readbacks; selected 1017141 payload bytes vs 1048576 raw, 1070085 framed before bank. Hosted license corpus differed from local, no local parity claim. This is separate from new E10 track.
