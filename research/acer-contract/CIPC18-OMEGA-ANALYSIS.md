# Candidate Omega law — collective certificate analysis

Status: bounded structural finding and native reuse experiment, not a universal computational theorem.

## Evidence reviewed

The 142-participant accepted catalogs (CIPC05/CIPC12), immutable union receipt (CIPC17), native pilot, generation tournament, real-source resume, catalog migration, compact-memory, four-participant warm collective, 128 MB continuity, budgeted-memory and generation-four continuation were examined. Ten saved catalog-bearing ZIP bundles supplied 522 bank instances (including repeated copies), 23 distinct bank hashes, one common 3080-byte glyph foundation, 27 distinct additional ordered CONCAT operations, and 27 distinct expanded values. Counts are not 522 independent discoveries. The common foundation contains 256 literal symbols and 768 recursively composed definitions. Its SHA-256 is 2eb8f14a9d19bc13decd495767367aa936e100b6ca2b79487ab37f36a19f4fae.

The six inherited operations are common by construction, not evidence of independent discovery. CIPC17 independently verified 426 banks; 139 newly admitted G1 occurrences are seven exact operations, of which 132 occurrences repeat. No claim that those 132 discoveries could have been avoided without lookup and validation.

## Complete additional operation inventory (hexadecimal)

Counts below refer to the 142-participant catalog cohort, not the overlapping 522 bank instances. Left and right operands are exact bytes; order matters.

| Left | Right | G1 | G2 isolated | G2 exchange |
|---|---|---:|---:|---:|
| 05 | 00 | 142 | 142 | 142 |
| 0d | 2d | 142 | 142 | 142 |
| 2f | 3139 | 142 | 142 | 142 |
| 3e | 3c | 142 | 142 | 142 |
| 636f6e74 | 656e74 | 142 | 142 | 142 |
| 69 | 3e | 142 | 142 | 142 |
| 00 | 00 | 76 | 97 | 107 |
| 0000 | 0000 | 34 | 44 | 81 |
| 0000 | 00 | 20 | 20 | 32 |
| 00 | 01 | 4 | 4 | 4 |
| 3d | 41 | 3 | 3 | 3 |
| 07 | ae | 1 | 1 | 1 |
| 36 | 3d | 1 | 1 | 1 |
| 45 | 00 | 0 | 12 | 12 |
| 01 | 00 | 0 | 6 | 6 |
| 01 | 0100 | 0 | 6 | 6 |
| 01 | 02 | 0 | 6 | 6 |
| 01 | 03 | 0 | 6 | 6 |
| 44 | 00 | 0 | 6 | 6 |
| 00000000 | 000000 | 0 | 0 | 4 |
| 80 | ab | 0 | 0 | 4 |
| 02 | 03 | 0 | 3 | 3 |
| 03 | 02 | 0 | 3 | 3 |
| 00000000 | 00000000 | 0 | 0 | 1 |
| 30 | 7c | 0 | 1 | 1 |
| 0000 | 000000 | 0 | 4 | 0 |
| 7f | 80 | 0 | 4 | 0 |

The strongest newly recurring family is Z(a) || Z(b) = Z(a+b), where Z(n) means n zero bytes. The admitted lengths are 2,3,4,5,7,8 (5 appears in isolated G2 only). This is an ordinary concatenation monoid law, not a new universal function. More generally x^a || x^b = x^(a+b) for a fixed byte string x. Different operands may produce the same expansion (e.g. 00||0000 and 0000||00); output equality alone does not authorize rewriting operation identity.

## Distinct algebraic layers

- Immutable discovery: F union F = F; multiplicities are evidence, not duplicate definitions. Permanent address extension is append-only and order-dependent; set membership is order-independent.
- Recursive composition: CONCAT is associative and generally noncommutative. It is not invertible without boundaries or definition metadata.
- Reversible views: the existing omega_operator_catalog.rs specifies 40 operators: 8 commuting RNQ involutions, 12 sector rotations, 20 radial/lens permutations. For RNQ, composition corresponds to XOR of masks and applying a mask twice restores input. This is not the same algebra as idempotent catalog union. The sector/lens transforms have explicit inverses; no claim that all 40 form one closed group.
- Exact adaptive checkpoint deltas: target = cold XOR delta. Sparse blocks omit zero differences. Predictor state depends on history; matching function definitions do not imply matching predictor states.
- Trial, rollback, commit: actual packed payload plus marginal catalog cost selects admissible extensions. Budgeted memory correctly selected cold on CIPC13; retained memory has no automatic value.
- Neural/Quant8 ranking is proposal machinery; the 3200-byte Quant8 tuple is not a reversible arbitrary source representation.

## Candidate typed Omega operator

Given a verified immutable registry F, adaptive state S, a typed operation key k (operator/version, ordered operands, all relevant context), and evidence e, define the admission transition:

- Known and exact: reuse the permanent ID; append evidence only.
- Unknown and valid: compute, verify the result and inverse where applicable, and append a permanent ID only if the relevant acceptance policy passes.
- Invalid/conflicting: reject; leave F and S unchanged.

The operation cache is idempotent with respect to definition membership, not necessarily evidence or adaptive updates. Correct contextual keys are essential. This is a generic software dispatch/admission rule, not a demonstrated universal arithmetic operator, universal lossless compressor, or complexity-class proof.

## CIPC18 native test

The native Rust prototype replays G1, G2 isolated, and G2 exchange catalogs using an append-only registry of exact ordered operand pairs. It compares uncached expansion to registry reuse and requires exact expanded values. A separate verifier reconstructs all 426 original bank hashes from snapshots and maps, checks first-seen stable IDs and rejects malformed maps. Expected workload: 3209 additional CONCAT occurrences, 27 unique ordered operations and 3182 cache hits; inherited definitions included. These are operation counts, not wall-clock speedups. The original 768 foundation compositions are common setup and excluded. Full native live admission, contextual operation memoization and time/byte-cost evaluation remain open. Generation four of CIPC14 independently passed; generation eight and the full-population shared learner remain in progress at this checkpoint.
