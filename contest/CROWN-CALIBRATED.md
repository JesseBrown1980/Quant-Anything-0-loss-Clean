# Evidence-weighted Crown calibration — experimental gate

Stacked on bounded-memory PR #8. Retain the 26-bit original Crown, the repaired tagged 2^20 match dictionary, and source-bound original Q-PRISM. Test seven modes on exactly 1,000,000 and 10,000,000 authentic historical enwik10 prefix bytes:

| Mode | Configuration |
|---:|---|
| 0 | Original Crown at 26 bits, original match lookup |
| 8 | Repaired bounded Crown + old four-floor frequency mixer |
| 10 | Repaired bounded Crown without hierarchy |
| 11 | Four-floor original-Crown logit corrections, Q-PRISM route |
| 12 | Same, but use unchanged Crown prediction whenever match pointer active |
| 13 | Same as 11, ordinary byte hash routing |
| 14 | Only 256-floor correction enabled, other mixture components equal Crown |

One original Crown range coder; no duplicated independent full Crown instances. Each expert learns a bounded signed logit correction (original stretch/squash tables) using only previously decoded bits. Eight observations before a correction is used. The baseline predictor initially receives 15/16 of mass; each of four corrections receives 1/64. Group by bit position, eight baseline-confidence bins, and active-match flag. Integer likelihood-weight updates use Q24 normalized mass, with a minimum nonzero mass for each component. Context-conditioned online finite-precision adaptation is an experiment, not a proof of nonnegative compression gain. No floor is guaranteed to beat the baseline; mode 10 is the unchanged fallback comparator. Mode 12 gates final predictions during active matches but still observes all decoded bits. Routing folds the original Q-PRISM bitstream-derived hash into 256/1024/4096/16384 slots. This is lossy routing, not a reduction of source information.

All original data removed before separate decoding; require exact source length and SHA-256, identical encoder/decoder expert and match meters, original payload parity with calibration disabled, and original Q-PRISM 65,536 two-byte inverse checks. All archive bytes charged, executable bytes and measured process memory separately recorded. Fan-in seals 14 archives and calibrated mixture mass meters. No native certification of original floating-point initialization, no bounded-history claim and no Hutter eligibility. 10 GB remains suspended.

Motivation: full-width original match repair on 1 MB achieved 219386 bytes versus original 222250; naive four floors 223131 bytes. At 26 bits the bounded no-hierarchy control achieved 219709 bytes versus 223485 with the old hierarchy. These are previous individually verified exact archive measurements, not results from this new mixer.
