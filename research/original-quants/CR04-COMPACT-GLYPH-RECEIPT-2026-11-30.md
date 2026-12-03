# CR04 — compact original glyph language and escape serialization
Date 2026-11-30. Local integer Python experiment, no replacement compressor. Exact restoration PASS; full economics FAIL. Same 3 training and 8 held-out copyright documents as CR03 (see CR03 receipt for source hashes). Original glyph source blob da32fa173004ff21b836b459a8497567eaee59e7. Local independent implementation reproduces original candidate counts, nonoverlap, net 2o-6, forward/reverse scores, SHA tie, 30 prime votes, consensus, and 30 passes per mode. Parity with original module submitted separately in cr04_original_oracle.py, not yet accepted. No native Rust test in this stage.

Three frozen rule sets: direct, global XOR residual, joint Turbo/sign/Zeta-conditioned XOR residual. 30 rules each, no fitting on holdouts. Base 5 bytes to 4 10-bit glyphs, last group zero padded. Fixed 11-bit packing admits IDs 1024..1053; exact bit count and zero padding required. New escape serialization reserves one rare base glyph e: normal base 10 bits; escape e followed by 5 bits, 0..29 for learned IDs and 31 for original e; reject unresolved glyphs including code 30. Frozen e values 0,3,35; 2 bytes per table. Historical merge scoring unchanged, even though its original 16-bit economics no longer reflects serialized cost. All archive records include 77-byte header, 3200 descriptor, 32 HMAC; public deterministic fixture key only. Original descriptor is bounded integer reproduction, not original floating point or shipped vector engine parity.

| document | raw | base10 | direct11 | global11 | joint11 | direct escape | global escape | joint escape |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bash | 9764 | 9765 | 10261 | 10239 | 10314 | 9494 | 9490 | 9548 |
| coreutils | 5572 | 5575 | 5840 | 5837 | 5898 | 5403 | 5400 | 5441 |
| git | 19210 | 19210 | 20239 | 20180 | 20279 | 18670 | 18652 | 18730 |
| grep | 1807 | 1810 | 1952 | 1945 | 1964 | 1789 | 1789 | 1797 |
| openssl | 2543 | 2545 | 2704 | 2672 | 2724 | 2492 | 2479 | 2507 |
| python3 | 16122 | 16125 | 16245 | 16010 | 16091 | 15162 | 14954 | 15018 |
| sed | 8618 | 8620 | 9031 | 8986 | 9038 | 8358 | 8337 | 8382 |
| tar | 6560 | 6560 | 6836 | 6844 | 6886 | 6340 | 6360 | 6396 |
| total |70196|70210|73108|72713|73194|67708|67461|67819|

CR04 fixed selected stream 70084; records 96556; 9001-byte bank SHA256 3d06622cfebabc7924c7c49a1be401c3ff2fa4f840dbe41c76da070f5dc24f12; 40 restores, 120 rejection cases, 8 selected fresh-process restores. Receipt SHA256 d1f7a7b3bfacef44a3107c0909a7769ca93e177f96fec7730118ede7e0fc40b6.
CR04-B escape selected stream 67441; records 93913; bank 9007; 24 restores, 72 rejection cases. Receipt SHA256 4bf070dcaa54deca14b3873cf8669c2303fead6aa7a1c2139f68ace9621f9bb7. Escape candidate tests in-process only. Fully charged escape total 118459 =93913+9007+32+15507 local experimental source bytes. Runtime excluded. Raw total 70196. Marginal savings 2755; full expansion ~68.75%. No standalone enwik result yet. Local source fingerprints: cr04.py 7988 bytes SHA256 913c7195cc214422902c8ef7af709a6d752fffdae9e337354b4be4b2b1f29d6b; cr04_escape.py 2521 bytes SHA256 0057a32975906adcc41933fdfdb6e31a510f025485ac4e140c66c30a86681515; cr03.py 4998 bytes as prior receipt. GitHub oracle uses original pinned trainer, independently checks local receipts if corpus hashes match. Hosted run also attempts first 1 MiB samples of enwik8 and enwik9, frozen license bank, no full corpus compression claim. Corpus unavailable in local container.

Next: retain original vote scoring but evaluate bit-accurate admission against full code cost; compare paid standalone raw fallback with optional descriptor as metadata (mandatory descriptor track separate). Evaluate recursive rule banks and exact lossless archive only; no substitute compressor and no claim of original six-Quant star recovery.
