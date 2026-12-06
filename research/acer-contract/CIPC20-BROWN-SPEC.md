# CIPC20: Brown–Omega triple-shadow closure (experimental adapter)

## Source contracts
- [P-NP native ternary protocol](https://github.com/JesseBrown1980/P-NP/blob/main/native/TERNARY_ENGINE_PROTOCOL.md), inspected Git blob 6dd69a9bba5f73b8a99b7c2cb13866312682cfb4: exact ordered witness S=a+b+c, d0=3a-S, d1=3b-S, d2=-d0-d1, inverse xi=(S+di)/3 with divisibility and range checks.
- [Path2 two-shadow recovery](https://github.com/JesseBrown1980/path2-two-shadow-recovery/blob/main/README.md), inspected Git blob f8e85125d764e63b81d3bb27880c17794e9a9708: enough joint capacity or HOLD, exact recovery and full information accounting.
- Original 40 reversible operators: research/joined-quant/omega_operator_catalog.rs, unchanged. CIPC19 supplies the independent coordinate formulas.

No standalone original Brown Ledger implementation was identified under that exact name in this search. This is a new adapter using the two recovered contracts, not a source-equivalent port of that ledger.

## Experimental coordinate choice
Group adjacent symbols into ordered triples. Apply all six permutations of the three lanes; the two generators are a cyclic rotation R and reflection J. R^3=J^2=I, JRJ=R^-1. The six directions are S3, not an assertion that the original anti operators have these exact definitions.

For each fixed width w and length n divisible by 3, represent a reversible operator by its complete bit-coordinate permutation p, and define the Brown canonical center as the lexicographically least permutation in its six conjugate views. Recover each original map with the canonical center and an explicit direction selector. This is exact equality of entire maps after conjugation, not inferred from equal outputs on repetitive data. Different functions in the same orbit remain distinct in the original coordinates.

Test all 40x40 ordered forward compositions in each of 24 contexts (four widths 6/8/10/12, six lengths 3/6/12/21/60/63). For each three cyclic views verify ordered center/difference reconstruction at every coordinate. Exhaust all 27 balanced trit triples. The independent verifier derives original coordinate permutations and reconstructs every original pair from the serialized centers and selectors. Report direct maps vs exact-identity pool vs Brown orbit pool, including reference and header bytes. Decoder and receipt costs are separate; this is a map-storage experiment, not a full lossless compression benchmark. Identity pool accounting uses the same 13-byte header and 2-byte index per pair. No real-corpus payload or runtime gain is claimed. The 27 learned CONCAT operations need a separate typed operand/boundary-preserving extension; they are not silently identified with invertible coordinate maps.

The original Brown Ledger and source operators remain unchanged. Full universal-function hypothesis remains open.
