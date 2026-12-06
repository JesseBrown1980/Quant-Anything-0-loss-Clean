# CIPC23 — compact paid matrix jumps

The accepted CIPC22 source (blob 4cee28c883017516706041f6f7576f3af0f4d47d) supplies the integer-only NTT and exact modal algorithms. This gate tests fixed source and exponent reuse across different initial states; it does not jump arbitrary adaptive learners.

## Targets

The modulus 1299079 fits 21 bits. Each affine matrix has two variable coefficients, with the bottom row known as (0,1); each nonlinear matrix retains four coefficients. Encode the six field words per site using exactly 126 bits, with length, modulus/source/exponent context hash and full plan SHA. Compare against two full 64-bit 2x2 matrices with identical metadata. No omitted source-dependent state. Decoder and plan receipt/transport overhead are separate. The header and trailer total 148 bytes. The asymptotic matrix-body reduction is 75.390625%, not a measured full-archive saving.

Four contexts (27,81,243,6561 sites), original fixed affine force, horizons 6561/6561/6561/243. One freeze job; fresh replay job reads only the retained plans and executable, never rebuilds modal powers for its three initial states per context. Independent runner verifies all modal matrices using closed-form force transform and binary matrix powers and checks all 12 output states with direct equations.

## Paid output and original Brown source

Extract the exact CenterColumn and BrownSlice encoding/reconstruction core from P-NP 8ff8dfe5d80f8b6ae023c8f21116a9e80743ea33, native/src/brown_ledger.rs (blob 7636a50f3602d6707d9d2b46c69ff5d34130bb61); omit unrelated navigation, BrownDelta, matrix/fabric dependencies. Adapt only imports and 27-cell constant. Original SHA implementation is copied unchanged from blob 0ad5c7422d4c57a52edf099d34ee4e914cce7bf7. The original slice's [i,i+9,i+18] columns and ASCII source hash remain intact. This is the original serialization core, not the complete P-NP ledger module.

Both direct and replay arms produce three rotated views of affine output and both nonlinear fields. Compare original BrownSlice versus 21-bit packed literal field values with the same per-slice length/version/full SHA and global header. Select actual smaller wire, tie goes to packed. Both candidates are encoded and decoded inside timing. Timings single-sample per seed, separate load/setup, no cross-hardware speedup claims. Archive cost of all three views is intentionally charged for this gate; canonical single-view storage with selectors is a separate next comparison. Reject changed force/exponent, corrupted plan, damaged output. Independent decoder checks selected wires and direct state truth, not merely receipt hashes.

The next stage may compare a recipe-only (recompute) plan, compact retained plans, and direct evaluation by measured amortized time and stored bytes. Keep the adaptive learner memory budget separate; its predictive gain cannot be assumed to pay its checkpoint. Never count unaccepted work in the cumulative ledger.
