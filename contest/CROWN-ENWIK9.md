# Full enwik9: continuous learning across four Crown floors

Operator decision: small sources are correctness smoke tests only; do not reject the multi-floor architecture from their compression results alone. Use the full canonical enwik9 (1,000,000,000 bytes, SHA-256 159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc). No 10GB relaunch.

Five full matched arms at 26-bit context-table width, repaired bounded 2^20 match dictionary:
- mode 10: corrected Crown, no calibration floors
- mode 14: 256 active correction slots
- mode 15: 256 + 1024 active correction slots
- mode 16: 256 + 1024 + 4096 active correction slots
- mode 11: 256 + 1024 + 4096 + 16384 active correction slots

All calibrated modes allocate the same four arrays and five mixture components, with unused corrections equal to base Crown. This isolates enabled predictive depth, not separate memory costs. Each arm processes one uninterrupted ordered source with no resets, independent sharding, or externally trained weights. Record emitted range bytes and calibration mass at 10M, 100M, 250M, 500M, 750M, 1B bytes. These prefix checkpoints are unflushed range-stream counters, not standalone archives. Final scores count actual paid FNL1 archives, with executable size and process RSS/time separate. Source checked on acquisition and on every encode worker. Every full archive is sent to a fresh inverse worker that receives no source artifact; exact SHA, length, and final encoder/decoder model meters must match. Separate encode/decode jobs avoid treating their combined runtime as one job deadline. Each full arm must complete and the fan-in must pass before claiming a complete tournament.

Small calibrated tests on PR #9 remain correctness checks. This is a new hypothesis of better scale-dependent calibration, not a guaranteed win. Original Crown and Q-PRISM sources pinned; no Hutter eligibility claim (whole-file memory and legacy floating initializer remain, binary and submission costs separate, execution time not measured yet). A full billion-byte run is not the suspended 10GB run.
