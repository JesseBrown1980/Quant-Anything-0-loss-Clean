# CIPC-21C — typed Omega registry and radix-three jump selection

Source-pinned Matrix Laws Essentials affine source code blob 1aadf06d47b0d3abc5165a3c4b8b946b3119f998, affine law 50d53c0836668be8d72125eb95e937ff3dbda589, nonlinear law 559691df712bea1cbd808938f0e295e5604c0780. Original sources unchanged.

New Python/NumPy integer-only structural selector: gather bijection -> cycles; fixed stencil with zero/constant source -> linear/affine radix-three NTT; supported shear and explicit inverse -> conjugate NTT; original signed local recurrence with radius <=1e6 -> certified extinction. Unknown specifications Held. Not arbitrary-program recognition. Invertibility checked; recurrence exponents verified, not assumed minimal. Vectorized implementation of original radix-three butterfly algebra; not invocation of original Rust.

Six dimensions 27,81,243,6561,19683,59049, 33 typed registry entries (local append-only IDs). 1247 exact checks, 16 rejection controls. Descriptor SHA and archive digest bound, certificates rederived on restore; new input playback matched after restore. Registry serialization 1367692 bytes SHA-256 752ea190ee7ac10a23589231272c7b4616ade8bf283b3578e2255331d4536fa3, no persisted prepared kernels. Hash is integrity, not authentication against malicious replacement of trust anchors.

Separate scalar audit matches 18 full-state fingerprints (12 prior dense DFT, 6 new large-ring results at 3^80). Original 59049-site three-source affine 3^80 SHA-256 11d5ea99a88f2001dfc3ea0c1cf743759ef461cf4e26fccf45ff0b9365741ac1 reproduced.

## Local benchmark (integer ns, median of three direct/play, separately measured single setup and preparation)
|D|law|steps|direct|setup|prepare|warm play|
|---:|---|---:|---:|---:|---:|---:|
|27|affine|6561|97035507|381164|51718|209235|
|27|nonlinear|6561|180071720|418480|54091|267933|
|81|affine|6561|94811023|605381|75003|267923|
|81|nonlinear|6561|177305342|550789|79650|305109|
|243|affine|6561|101551296|1035509|139620|280242|
|243|nonlinear|6561|193507714|886554|139049|387102|
|6561|affine|6561|277546246|21561135|2550698|1312745|
|6561|nonlinear|6561|651000276|16542103|2374413|2419141|
|19683|affine|729|64870953|63302768|5924440|3234790|
|19683|nonlinear|729|182925162|47707774|5919070|6778965|
|59049|affine|729|170824290|201270958|19474629|9819453|
|59049|nonlinear|729|539836397|148569065|19318234|20966965|

Direct baseline pre-parses source, canonical evolution once, both paths generate three coordinate outputs and diagnostic Brown wire roundtrip. Cold estimated as setup+prepare+play; 19683 and 59049 affine cold slower than direct, estimated two same-horizon requests to break even. Warm 17.4–672x within tested cases. 59049 NTT retained arrays 1417160 bytes; excludes mode arrays, Python object overhead. Benchmark excludes output hash, disk I/O, full original BrownSlice and decoder cost. No native Rust, arbitrary function acceleration, cryptographic prediction or P=NP claim. No mining.

Archive [Drive](https://drive.google.com/file/d/1S9dFpoXJJ37UvZahNihBASmghs-5Ue29/view), SHA-256 44ac214a838aa694644defab4b60593bd427c09b1d4c5f71432d410a13725d5f. Includes executable registry, verification, scalar audit, previous period receipts, frozen descriptor registry, results, timings and manifest. Next: cost-gated automatic direct/jump scheduler, prepare/reuse across varying horizons, full original BrownSlice/native Rust 1.81 clippy, persistent historical ID binding, independent seat.
