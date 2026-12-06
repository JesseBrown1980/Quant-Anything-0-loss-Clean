# CIPC21 — persistent Brown Round Ledger

## Mathematical and source contracts

The matrix law essentials:
- [Power of three jump law](https://github.com/JesseBrown1980/The-matrix-law-essentials/blob/main/docs/LAW-POWER-OF-THREE-JUMP.md), inspected blob 37c2b86922c5ae5703ff12bf0996dfd5548bc246.
- [Nonlinear exact and bounded jumps](https://github.com/JesseBrown1980/The-matrix-law-essentials/blob/main/docs/LAW-NONLINEAR-EXACT-AND-BOUNDED-JUMPS-20261112.md), inspected blob 559691df712bea1cbd808938f0e295e5604c0780.
- [Frozen-trial parameter replay](https://github.com/JesseBrown1980/The-matrix-law-essentials/blob/main/docs/LAW-FROZEN-TRIAL-PARAMETER-REPLAY-20261114.md), inspected blob 8e2554466d3926c4e473501dc01ac50d056715b2.

For a fixed permutation p, its disjoint cycles have lengths m. On each cycle, p^(3^k) is a rotation by 3^k modulo m. Freeze the exact cycles, then reuse them at different k. For a coordinate conjugate T p T^-1, its powers are T p^j T^-1, so the original Brown selectors remain valid. No claim that arbitrary changing predictor states or nonlinear training can be skipped. This adapter is a new application of the fixed-map jump and frozen parameter replay contracts, not an original code port of the NTT solver.

## Prior accepted results: do not double count

CIPC18: 3209 CONCAT occurrences, 27 unique ordered definitions, 3182 cache hits, 426 exact original bank hashes. CIPC19: 76800 ordered coordinate pairs, 33416 redundant occurrences within fixed contexts, 14116 identity pairs; identity pairs overlap other categories and must not be added as extra savings. CIPC20: 38400 pairs, 21412 exact distinct maps, 20320 Brown centers across 24 contexts. Direct map representation 19008312 B, exact pool 13801104 B, Brown pool 13724160 B. Incremental Brown savings 76944 B; these are map representation costs, not full payload compression or compressed archive sizes.

## Round protocol

Round one downloads accepted Brown maps plus independent evidence, builds one cycle plan per canonical center, emits jump at 3^80, frozen plans and executable, manifest and counters. Round two receives ONLY the first round artifact; executes the same frozen binary, reads the existing plans and computes 3^81 without rebuilding them. Round two is not a retraining run. The independent job authenticates both packages and checks every cycle against accepted source map, both modular powers and the relation p^(3^81)=(p^(3^80))^3; a deterministic subset also uses repeated cubing and direct stepping for small exponents.

The ledger records source/manifest SHA, scope, round ID, predecessor, operation counts, output bytes, retained bytes, theoretical counterfactual, and actual plan builds. Only verified rounds are credited. Duplicate IDs and reordered chain are rejected. The hash chain is integrity evidence, not a signature; trusted external anchors remain necessary. Plan construction is charged once; replay still pays lookup, plan validation, output materialization and verification. Actual runtime improvement is not yet measured. Do not sum storage savings across overlapping baselines or add unlike work units.

## Persistence contract

Every completed native job emits an immutable SHA256SUMS artifact; independent acceptance emits a hash-linked round ledger. GitHub Actions artifacts currently expire after 14 days, so they are staging, not permanent storage. Accepted receipt roots should be committed to the repository's durable ledger via reviewed PR; complete binary artifacts archived to Google Drive with read-back verification. Never store credentials in git. Automated Drive archival and GitHub publication require separately configured authorized credentials, a protected publication path, idempotent uploads and verified read-back; they are not established by this workflow. Retention depends on the services and backups. Never delete a parent plan until successors are independently reconstructable from retained artifacts. A failed job or missing artifact earns no credit. No claimed perpetual guarantee or infinite free information.

The next gate measures end-to-end timing and packed plan costs versus fixed-map direct and ordinary exponentiation controls, and ports the registry into native live learning where contextual identity is proven.
