# Asolaria novelty ledger — 2026-12-05

Status: preliminary prior-art comparison and research claims register. Not a patent search, priority claim, theorem of universal compression, or external benchmark victory.

## Established techniques and nearest documented precedents

| Component | Precedent | Boundary of our claim |
|---|---|---|
| Recursive grammar/glyph rules | [Nevill-Manning & Witten, SEQUITUR, 1997](https://doi.org/10.1613/JAIR.374); [Larsson & Moffat, Re-Pair, 1999/2000](https://avadeaux.net/larsson.dogma.net/dcc99.pdf) | Recursive pair substitution is established. Exact ordered expanded-byte identity and the live admission protocol are implementation-specific. |
| Adaptive context mixing | [Mahoney, Adaptive Weighing of Context Models, 2005](https://repository.fit.edu/ces_faculty/166/) | Causal probability learning and mixing are established. Frozen original neural ranking is encoder-only, not adaptive neural weight training. |
| Reversible trials | [Herlihy & Moss, Transactional Memory, 1993](https://courses.csail.mit.edu/6.852/08/papers/p289-herlihy.pdf) | Transactions are established; this citation is broad background, not evidence that the same compression journal has appeared before. |
| Model-cost admission | [Rissanen, Modeling by Shortest Data Description, 1978](https://doi.org/10.1016/0005-1098(78)90005-5) | Penalizing description cost is established; actual marginal native packed bytes rather than whole-bank price are our tested implementation choice. |
| Selective dictionary inheritance | [Adaptive Dictionary Sharing Method for Re-Pair Algorithm, 2014](https://ieeexplore.ieee.org/abstract/document/6824477); [Zstandard RFC 8878, 2021](https://www.rfc-editor.org/rfc/rfc8878.html) | Adaptive shared dictionaries and explicit dictionary identities already exist; not a first claim for dictionary reuse. |
| Shared computation and stable addressing | Memoization, DAG sharing, stable identifiers, paged storage | Established building blocks; exact combination needs further prior-art search. |

## Reproducible, bounded findings

* NL-01 — [PR86 persistent address acceptance](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47524457525): staged and eager archives identical, 144 segment decodes, zero reassignments, 6 to 1 predictor initializations; 216,771 byte archive savings versus reset at each epoch. Scope: authenticated predetermined banks, not online discovery.
* NL-02 — [PR87 live admission](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47525974319): one distinct naturally admitted definition reproduced in frequency and hybrid arms; separate forced control; 56 isolated segment decodes.
* NL-03 — [PR88 incremental transport](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47526599373): 912 to 523 catalog bytes, 9-byte singleton increment; complete decoder growth outweighed matched packing savings versus original deployment. No claim that nine bytes is globally optimal.
* NL-04 — [PR89](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47530271855) and [PR90](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47532297517): MR admissions 1 to 2; delta policy archive+catalog gain 711 B versus fixed and 359 B versus full-price; holdout payload gain 178 B versus fixed. SAO and X-ray no gain. Complete package unchanged between matched policies. Same source regions reused.
* NL-05 — [PR92 adaptive inheritance](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47532696470): 3 source generations, 15 calibration roundtrips, 72 isolated segment decodes, catalog pool 4 to 6, total archive+pack gains 7,387 B vs fresh, 2,412 B vs cumulative. No original training or predictor bytes in inheritance capsule; predictor resets between sources. Complete package sizes unchanged. New nonoverlapping regions of previously studied files, not an independent corpus.
* NL-06 — [PR93 paged capacity](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47535340184): 4096 global IDs, 23,040 high-page symbols in synthetic stress, 114 exact segment decodes, 7 rejection controls; matched real archive +3,100 B and package +30,720 B. Local bank limit remains 2048. Dense base table entries halved versus monolithic 4096-square design, not measured total RAM or speed.

## Candidate architectural contribution (not yet established worldwide novelty)

Let E be the append-only exact expansion table, S the complete predictor state, and B the ordered catalog list. A candidate extension c is evaluated on a fixed bounded horizon H with provisional identity |E|. A trial produces range payload P_c and post-trial state S_c; its undo journal must restore S exactly. The selected cost is

    C(c) = sum of actual range payload lengths over H + |pack(B+c)| - |pack(B)|.

Incumbent cost has zero catalog increment. Ties retain incumbent. Only after a strictly smaller cost may the candidate receive a permanent identity; recomputation must match trial payloads and state. Forced controls are explicitly excluded from natural gains. Decoder requires committed catalogs and payloads, not candidate histories, original neural weights, or encoder trial state.

The invariant follows conditionally from exact journal coverage, deterministic predictor/codec, validation of the ordered library, and identity preservation. This is a specification and bounded test target, not a claim of a new general theorem. PR94 verification is pending at ledger creation; wide live integration must separately verify both local pages and router.

## External comparison gate

Pre-register independent corpora and source splits before tuning; pin software versions, settings, hashes, resource limits and executable artifacts. Compare SEQUITUR/Re-Pair (grammar bytes plus decoding representation), zstd with and without trained dictionary, and at least one PAQ-family context mixer. Report exact raw bytes, archive bytes, dictionary/model bytes, executable and container bytes, peak RSS, wall-clock encoder and decoder time, and exact digest restoration. Include ablations: no admissions, full-bank charge, delta charge, frequency vs neural/hybrid, fresh vs cumulative vs adaptive, single vs paged predictor. Charge training/calibration and encoder costs separately. Report failure/no-gain cases. Keep external baseline software already installed and self-contained package scenarios separate and symmetric. Do not compare archive-only results with full packages. Do not multiply separate operation-count reductions into a runtime claim.

Full Wiki10 baseline: [accepted run 47136036049](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47136036049), 2,604,431,360 physical package bytes for 10,000,000,000 source bytes (2.083545088 bits per input byte). Integrated target 0.7 bits per input byte remains unachieved. No claim of arbitrarily compressing every input to a fixed-size payload; Quant8 ranking sketch is lossy, while the committed codec must remain lossless.

Ledger updates require linked acceptance evidence and explicit scope. External novelty search is preliminary; independent external reproduction and a fair benchmark suite remain open.
