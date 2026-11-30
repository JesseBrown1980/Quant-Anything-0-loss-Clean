# Original-codec funnel comparative contest — 2026-11-29

Status: implementation committed; hosted measurements pending. This is a new matched-input public-fixture contest, not a claim that all historical compressors are native-certified or that every original device/app has been exercised.

## Rules

Rust 1.81 for the native wrappers, exact input lengths and byte comparisons, no new third-party Rust dependencies. The legacy VC65 source itself has floating-point constant initializers and reporting; its original codec functions are not silently rewritten, and that lane is historical research only, not native no-float acceptance. The source is called at k=10, without reducing its table sizes. A resource failure is HOLD, not a win or a change to the source.

Sources: four deterministic 262144-byte synthetic files (pseudorandom bytes, uniform ternary, correlated triples, mixed), plus the original P-NP protocol text and VC65 source code at pinned commits. Public fixtures only, no seat-local model weights or retained body store. SHA256 and byte lengths are emitted in each receipt.

## Competitors

- Quant stream and 3200-byte rooms: unchanged rust/src/main.rs from 8511ad0607788518f2b0c4687ee3fcf69873353d, original master-key. Report shared-key and full-key costs separately. Include every room stub, length and compressed master key in the full-key score. No 3200-byte address-only claim.
- P-NP: f4c73fb630c38fc05628be2e6ff7a78643167867, original tls_omnibit_gc.rs and omega_operator_catalog.rs, 20 symbols per block, route 1 (five binary events per ternary word). The test-only adapter expands each arbitrary byte into eight bits, pads the last block with zero, stores original byte length, calls the original banks_for/encode_block/decode_block functions and compares identity against all 40 operators. It does not change the original functions or claim to replay the original 54-stream experiment on these different data.
- Crown VC65: e979ebe114f32c5b6ab9c2325e252c4b8ce28ddd, original compress/decompress functions with k=10, new 8-byte size wrapper. Resource or execution failure is explicitly HOLD. Legacy source is outside the new no-float software claim.
- Raw, gzip -9, bzip2 -9, xz -9 reference arms.
- FNL1: exact new whole-file funnel selector, not the older per-triple experiment. It chooses the smallest complete serialized candidate among original systems and raw fallback, then separately among all systems including standards. It carries the chosen mode, length, 32-byte source SHA, every component length and payload. Room stubs and compressed key are included when needed. Extraction and actual original-codec decoding are performed without consulting the input in the decoding commands; independently compare final bytes and digest. Decoder executable sizes are not included in archive BPC; all decoder source refs are pinned. The 549112-byte compressed shared master key is charged for each single-file standalone score, not amortized without disclosure. No claim of universal compression.

## Other original applications: separate historical tracks

P-NP temporal entropy codec is a fixed binary TLS-event corpus, trained on the original source partitions. The original 54-frame results were 357338 identity, 294615 selected Omnibit, 95149 entropy hybrid; the stricter bitpack reference is 54000 bytes. Do not rank against the new six arbitrary-byte fixtures. Brown Ledger, Q-PRISM, Path 2 CRT, RIME, HBI/HBP addressing, HTTP-0, and holographic wormhole are retained representations, reconstruction/transport or benchmark-specific systems. They need their own complete format/decoder and side-information accounting before a matched standalone codec score. No private seat models have been accessed. The original Quant single codex is a retained-store address; the key+room archives are the actual standalone data-bearing method. Path 2 three 5 GB leaves recovered a 10 GB body; this is 12 BPC for the three leaves before metadata, not lossless compression of arbitrary data.

[Original P-NP](https://github.com/JesseBrown1980/P-NP) | [Original Omnibit tournament](https://github.com/JesseBrown1980/asolaria-omega-omnibit-tournament) | [Original Quant/Crown](https://github.com/JesseBrown1980/Quant-anything-0-loss) | [Path 2](https://github.com/JesseBrown1980/path2-two-shadow-recovery).
