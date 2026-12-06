# CIPC-21A — inherited Omega permutation jumps

Source: CIPC20 archive SHA-256 7facf2fecbc544a0e97b2383b2c7968ae81e04d8829ccb59a460517f766c0225; CIPC19 PR121 head a940802ac49d86ade7c14803c74dd19957708492, catalog blob 1535e158b21b1c2b9ece4dce84e0e9779498ec19 and verifier blob 75a049e9987e1343c7cdcd0459ccfde3f7432751. Original sources unchanged. Matrix Laws Essentials power-of-three jump blob 37c2b86922c5ae5703ff12bf0996dfd5548bc246 and nonlinear exact/bounded jump blob 559691df712bea1cbd808938f0e295e5604c0780 supply cubing and conjugacy.

## Exact inheritance
For F=R^k B^epsilon R^-k, epsilon in {-1,+1}, F^n=R^k B^(epsilon n) R^-k for any signed integer n. For permutations, cycle decomposition computes jumps directly by reducing the exponent modulo each cycle length. Least positive period is the LCM of cycle lengths. Least common exponent across a finite catalogue is the LCM of its individual periods.

## New integer diagnostic
48 fixed contexts (four widths 6,8,10,12 x lengths 0,1,2,11,12,13,19,20,21,60,61,64). Counts are summed per context and separately by base/pair family; overlaps between families not removed.
- Base: 2304 exact unique maps -> 1332 centers.
- Ordered forward pairs: 43384 exact unique maps -> 42304 centers.
- All 43636 center instances return identity at exact period.
- For every 45688 map instance, reference repeated cubing versus inherited cycle jumps at horizons 3^1,3^2,3^3,3^9,3^20,3^40,3^80.
- 319816 forward, 319816 backward, 319816 inverse-closure checks: all passed.
- Max individual period base 420, pairs 51480; longest cycle 98.
- Exact least common exponent base 232792560, pair and combined tested catalogue 3099044504245996706400. 3^80 residue on combined exponent 1602861297083732787201. Prime-removal witnesses recorded. Does not certify the whole generated group or arbitrary longer compositions.
- Exact period histograms equal across four tested widths.
- Negative controls: width 8 length 20 operators 1 and 2 have equal order 2, distinct canonical orbits. Width 8 length 12 identity and operator 12 have equal cube but different maps. Preserve original permanent ID and phase even if jumps coincide.

Cost: number of canonical cycle decompositions reduced by 2052 instances; no measured runtime or complete archive saving. Materializing outputs and coordinate relabeling incur costs. Compare original compact operator programs, not merely expanded maps. No native Rust execution, real-corpus replay, independent-seat verification, generic nonlinear or SHA fast-forward, P=NP, or new mining claim.

[Drive experiment archive](https://drive.google.com/file/d/1pM7kTWmHkG87J6wQAMmlChXGn0lHaBW6/view), SHA-256 2fe9fb542b4967f224f34a9e0e9154fd0f1eff1e972ff34f436567efc97b8e41; summary.json SHA-256 3eabb4abdf64478d8105b94e92d77bcbb26cff8dc2a8b8085ab66a3deb2f919d. Includes original source-formula copy, scripts, 96 result rows, period histograms, summary and manifest.

Next: compare native Rust 1.81/clippy cycle jump against original operator application; complete paid package including decoder and stable IDs; independent replay; investigate typed affine and conjugate nonlinear classes using the original Matrix Laws certificates rather than treating all functions as permutations.