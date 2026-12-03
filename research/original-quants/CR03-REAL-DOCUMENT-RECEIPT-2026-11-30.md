# CR03 — held-out real-document frozen descriptor selection, 2026-11-30

Status: exact restore PASS; compression economics FAIL. CR02 hosted Rust gate passed, run 46495948596, job 142120785446. CR03 is a new Python integer research oracle, not a recovered original Quant inverse, not native Rust. Historical descriptor is the bounded integer reproduction used in CR02, not full JS floating-point or shipped Achlioptas/Polar/spherical parity. No replacement compressor, no external codec.

Source: cr03.py, commit c88205bc3f83b792cac80c78f0ca1b958e6f1f60, local source 4998 bytes SHA256 241546bdba37494ea3bea0f17aae9df2b467e292609250ad609dae5ce061745a.
Training: freeze tables of most frequent byte conditioned on global, oriented Turbo, oriented sign/Zeta, or joint key; ties lowest byte, unseen key global fallback. Original 3200-byte descriptor computed independently per held-out file, paid in full. No fit on holdouts; documents have distinct full SHA but may share license text. This is a small, related-domain corpus, not enwik9. Installed public Debian-family documentation from local environment.

SOURCE|role=train|path=/usr/share/common-licenses/Apache-2.0|bytes=11358|sha256=cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30
SOURCE|role=train|path=/usr/share/common-licenses/GPL-1|bytes=12527|sha256=49c007bafb5ad6dd9f9d4dae4d3ac0461975498150c05d684c551f0914ab486c
SOURCE|role=train|path=/usr/share/common-licenses/MPL-1.1|bytes=25755|sha256=f849fc26a7a99981611a3a370e83078deb617d12a45776d6c4cada4d338be469
SOURCE|role=test|path=/usr/share/doc/bash/copyright|bytes=9764|sha256=06319d84c3e5ed096036f6a9310a030c7e84e50dff2b8a6792285c83ec0ada73
SOURCE|role=test|path=/usr/share/doc/coreutils/copyright|bytes=5572|sha256=3a63d4b11a7ba4c1c17175072ea28e07b0f80c7bc1ca042b27431fe65a14755b
SOURCE|role=test|path=/usr/share/doc/git/copyright|bytes=19210|sha256=263a2b847e1809cb78c2379802f090117888995d3f7773e030d2a7ebd80db3ec
SOURCE|role=test|path=/usr/share/doc/grep/copyright|bytes=1807|sha256=42d9b4d610396b1e8d1303dcb9487af3f5a2d2709623cf03a04cf76acdf6c5e3
SOURCE|role=test|path=/usr/share/doc/openssl/copyright|bytes=2543|sha256=6a7da622fe0637a334d2a8fc470852d2ffb77d9a2b2f930f854e32a41ad6ef35
SOURCE|role=test|path=/usr/share/doc/python3/copyright|bytes=16122|sha256=5b274dbb44b28a54b795b9471c07ab045054d6b8a86273cb9feb632b6fd2760d
SOURCE|role=test|path=/usr/share/doc/sed/copyright|bytes=8618|sha256=719320e425e8e6da53a55e0fcfa2f2ed9b1332cea16abd65321bd651b2a88568
SOURCE|role=test|path=/usr/share/doc/tar/copyright|bytes=6560|sha256=a0a44d41b2a045eb5946a8952487151cfa6ff0cd080bbf4b2eec220751d23024

Bank 8452 bytes including 4 magic; SHA256 1812ec2f619656f14154558c454f46c82596b8e648f7b84c292a8e09c7562425. Archive header 73 bytes, descriptor 3200, HMAC 32, residual bitmap ceil(n/8) plus nonzero XOR bytes. Public deterministic test key, not security production. Table shared across all records.

| heldout | raw | raw framed | global | Turbo | sign/Zeta | joint | winner |
|---|---:|---:|---:|---:|---:|---:|---|
| bash | 9764 | 13069 | 12859 | 12872 | 12859 | 12872 | global |
| coreutils | 5572 | 8877 | 8689 | 8695 | 8689 | 8695 | global |
| git | 19210 | 22515 | 22152 | 22164 | 22152 | 22164 | global |
| grep | 1807 | 5112 | 5110 | 5090 | 5110 | 5090 | Turbo |
| openssl | 2543 | 5848 | 5808 | 5806 | 5808 | 5806 | Turbo |
| python3 | 16122 | 19427 | 18028 | 18019 | 18028 | 18018 | joint |
| sed | 8618 | 11923 | 11625 | 11624 | 11625 | 11624 | Turbo |
| tar | 6560 | 9865 | 9599 | 9588 | 9599 | 9588 | Turbo |
| total | 70196 | 96636 | 93870 | 93858 | 93870 | 93857 | selected=93826 |

40/40 exact restores, 120/120 negative controls, corpus receipt SHA256 46650d892ec3abdc993064a99b3c73eb1d4aa7422cc89064eccfc3423543c968. Separate selected record fresh-process test 8/8 exact with only bank and record inputs. Full 40 fresh-process trial timed out; not claimed. Full charged bytes=93826+8452+32+4998=107308, 52.8691% expansion, 12.22953 bits/raw byte. Python runtime excluded. No new hosted CR03 CI run. Corpus bytes not copied to GitHub; replay requires matching installed documents (hashes above).

## Exact counterexamples
1. Scale collision: bytes [1,2,3,4] and [2,4,6,8] yield identical 3200-byte descriptor (normalization removes scale). SHA256 5687cd38795be1237adb2eab890142907e52952e6b57d4369f951363fc239557.
2. Projection kernel collision: 1025 zero bytes vs same with bytes at indices 0 and 1024 set to 1. Both signed projections are identically zero. Hash at index 1024 = 0xdde6c400; same low 10 bits, opposite sign. Tuple SHA256 abde7bd836502acb5d36cad3770615f071de8cf77d28c1d2166e636e42f2dd0a. This persists even if normalization scale is stored. First 1024 index buckets all distinct (multiplier odd), hence exact integer linear projection has rank min(n,1024), nullity max(0,n-1024) over rationals. No universal inverse for this descriptor; separate residual or retained bank is necessary.

## Next target
Original reversible glyph merge catalog (not a substituted entropy coder) with compact 10/11-bit serialization and paid frozen rule bank, comparing direct raw glyphs versus residual glyphs and selected compositions on the same real documents plus enwik8/9 heldouts. Test actual archived payload lengths and standalone vs amortized costs. Original JS variant and May fast-packet source remain open.
