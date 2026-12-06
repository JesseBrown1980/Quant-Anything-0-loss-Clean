# CIPC-02 full-volume master-key result — 2026-12-05

Accepted run: [47553340221](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47553340221). Both full-source-core and native-live-pilot succeeded.

Source aggregate: b7419346497fd83c3eb6db5069b6c5f001fd28f6ff3791bbb08c29cd21c6a729 (exact match to the December 1 receipt). All 48 GGUFs authenticated. Full freezes include all 10 GB Wiki10 and 1,037,169,360 bytes GGUFs. Separate evaluation keys exclude the held-out 500 MB Wiki10 partition and Fable-named GGUFs; the Wikipedia-derived GGUF is also excluded. Related artifact overlap is not ruled out.

| Stack | W payload | A payload | WA payload | Frozen key bytes |
|---|---:|---:|---:|---:|
| cold | 500000003 | 266905567 | 766905567 | 5016 |
| W | 196220087 | 306689228 | 502909313 | 2706236 |
| A | 427449914 | 446255 | 427896165 | 2560060 |
| WA | 196225113 | 491643 | 196716752 | 4893852 |

Decoder charge: 492400 bytes. Test sizes W=500000000, A=266905564, WA=766905564. All 12 exact in the source-aware evaluator. Joint total measured member bytes 202103004; best single-specialist total 430948625; improvement 228845621 bytes (~53.10%). Joint does not win on either individual domain. Known-boundary routed specialist estimated total member bytes 202425038, just 322034 above joint. This arithmetic is not a measured physical package; PR103 tests actual physical packages and separate isolated playback. No claim of general routing or neural weight retraining. No production promotion.

Artifacts:
- [Combined constellation and source boundary manifest](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47553340221/artifacts/15947922533)
- [Frozen keys and evaluation receipt](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47553340221/artifacts/15947659314)
