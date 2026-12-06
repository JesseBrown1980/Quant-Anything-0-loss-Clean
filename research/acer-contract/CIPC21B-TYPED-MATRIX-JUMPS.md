# CIPC-21B — typed Matrix Laws inherited jumps

Source anchors: [affine law](https://github.com/JesseBrown1980/The-matrix-law-essentials/blob/main/docs/LAW-AFFINE-FORCED-RADIX3-JUMP-20261112.md) blob 50d53c0836668be8d72125eb95e937ff3dbda589; [nonlinear exact and bounded law](https://github.com/JesseBrown1980/The-matrix-law-essentials/blob/main/docs/LAW-NONLINEAR-EXACT-AND-BOUNDED-JUMPS-20261112.md) blob 559691df712bea1cbd808938f0e295e5604c0780; original Brown Ledger P-NP PR57 native/src/brown_ledger.rs blob 7636a50f3602d6707d9d2b46c69ff5d34130bb61. Original sources unchanged. Python integer-only source-formula test, not invocation of native Rust.

## Exact results
GF(1299079), ring sizes 27,81,243. Affine step x'=x+Rx-R²x+f, fixed f_i=13i+7. Nonlinear F=T^-1 L T, T(u,v)=(u,v+7u_i u_(i-1)), L(a,b)=(a+R(b+Ra),b+Ra). Omega coordinate rotation acts on adjacent complete triples per field (different from physical ring shift R in source equations). Three conjugated phases, direct comparisons at 1,3,27,243 and nonlinear negative steps; forward leaves and inverse closures at 3^9,3^20,3^40,3^80. Brown center+paid remainder/separations round trips. 213 state comparisons including 9 dissipative endpoints, 9 negative controls; independent scalar tuple repeated cubing vs reduced-exponent power, independent scalar DFT, 2808 mode comparisons and 24 state digest matches.

All modes invertible for tested affine source and dimensions. Least common orders via prime-removal witnesses:
- affine 1687604949162 (p*(p-1)) at all three dimensions;
- reversible nonlinear 843803124120 at all three dimensions.
No claim of minimality for other sizes or sources. Inherited time powers preserve order under conjugacy. Contractive nonlinear source reaches zero by step 21 inside certified radius <=1e6; 1M scalar monotonicity/shrink checks for each dimension. No backward inference.

## Measured local time (ns)
6561 steps; direct canonical evolution once plus three rotated outputs and Brown wire encoding/decoding; jump same output and codec. Three-trial median direct/play, one setup/preparation sample. Cold estimate is sum, not repeated cold measurement. Kernel setup includes dense DFT identity check and data for both families.

| D | class | direct | setup | prepare | play | cold ratio |
|---:|---|---:|---:|---:|---:|---:|
|27|affine|100296888|564160|181994|131007|114.3|
|27|nonlinear|174566618|564160|52419|161303|224.4|
|81|affine|103009493|767796|199651|143766|92.7|
|81|nonlinear|183668753|767796|117227|187692|171.2|
|243|affine|110272520|10632148|828968|228384|9.4|
|243|nonlinear|186949833|10632148|163266|345360|16.8|

Cached kernel bytes (both families): 13824,111456,964224. Prepared affine jump 16D bytes, nonlinear 32D bytes. Diagnostic Brown wire uses four i32 fields/triple, not original varints/SHA-framed BrownSlice; no compression claim (raw i64 not fair minimum width baseline). Digests outside timed path. Local Python baseline only, not optimized native comparison, no generic speedup or P=NP claim. No new mining.

## Archive
[Drive experiment](https://drive.google.com/file/d/1U_qyCn2XJjXadC_9FKlP-N2Xm6x2uQJ8/view). Archive SHA-256 861756c6021218bd156506e05178683c92220232e8dc52116d66db54fad32671; results.json 290d8ae705912625acc8687c01b77cf9f6a336f76787a889c199247bd24dc145; bench.json 8699f31f28803de485646347fb989d82e508cdf1ddf9efa32e54e7140d469bf6; period_audit.json 1c9cfee322db2ef7a650d168f981f09e3bd8791a5c126ccb8964c6c179dd3376.

Next: original radix-three NTT and native Rust 1.81/clippy integration, original BrownSlice + full paid package, explicit typed certificate registry, compare direct and cached jumps across independent inputs; refuse uncertified types. No background process.
