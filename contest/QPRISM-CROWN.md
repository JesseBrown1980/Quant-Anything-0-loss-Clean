# Four-floor Q-PRISM Crown hierarchy — research gate

The proposed roughly 4,000 and 16,000 levels are implemented as exact powers of four above 256: 256, 1,024, 4,096 and 16,384. One original VC65 model and binary arithmetic coder are retained. A virtual Crown is a lightweight adaptive probability expert, not a full independent VC65 instance. Each expert has 8 bytes of state (16-bit prediction, observation count, adaptive mixing weight and reserved field). All four levels use 21,760 states, 174,080 bytes. The original memory-heavy Crown context tables, history and match map remain; this is not yet a prize-memory-compliant implementation.

The original P-NP Q-PRISM 256-to-1024 translator converts the five preceding source bytes into four exact 10-bit glyphs. The new deterministic routing hash uses those glyphs to choose a fine address, which folds into parent addresses at widths 12, 10 and 8 by dropping two bits per rung. The 8-bit part is the already observed within-byte prefix. Adaptive fixed-point blends combine the active coarse and fine experts with the existing Crown prediction. Only causal observed bytes and bits are used; no separate per-bit routing information or trained external weights are needed because the decoder regenerates state. This routing reduction is a new algorithm, not a claim that Q-PRISM discards information or performs lossless 4:1 compression. A direct byte hash routing control distinguishes representation from ordinary hashing.

## Eight modes

| Mode | Match lookup | Hierarchy |
|---:|---|---|
| 0 | Original | None; must reproduce unchanged original compress() bytes |
| 1 | Corrected ordering | None |
| 2 | Corrected ordering | 256 |
| 3 | Corrected ordering | 256 + 1024 |
| 4 | Corrected ordering | 256 + 1024 + 4096 |
| 5 | Corrected ordering | 256 + 1024 + 4096 + 16384, Q-PRISM route |
| 6 | Corrected ordering | Same four levels, direct byte route |
| 7 | Original | Same four levels, Q-PRISM route |

Original VC65 source blob 308f0aa08d248add9bd8211159fb60c5295c0283: update_symbol records the latest five-byte context with position n; begin_symbol computes that same key and requires p<n, making the original match-start condition unreachable on ordinary execution. The separate repair retains the earlier context position until lookup, then records the current position. The wrapper calls unchanged original methods and adjusts the map at the boundary. Mode 0 verifies exact payload equivalence and zero match activations; other modes meter actual activated symbols. Repair effects must be distinguished from hierarchy effects.

Two authentic historical enwik10 prefix sizes: 1,000,000 and 10,000,000 bytes. Each of eight modes must produce a paid FNL1 archive and decode in a separate process after deleting the source. Source length/hash, exact mode and full payload included; common decoder binary bytes, elapsed and peak RSS separate. The original Q-PRISM forward/inverse checks enumerate all 65,536 two-byte patterns and reject illegal glyph and padding cases. The fan-in requires sixteen verified result rows and matched encoder/decoder meters. Original source and policy files are frozen. No claim of improved BPC, Hutter eligibility, full independent Crown replication, neural inference, or native no-float certification (legacy Crown float initialization is unchanged) until appropriate evidence exists.
