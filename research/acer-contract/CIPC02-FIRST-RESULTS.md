# CIPC-02 — first native cross-training receipt, 2026-12-05

Source: [native tournament](https://github.com/JesseBrown1980/Quant-Anything-0-loss-Clean/actions/runs/47548737523).
Both native-tournament and independent-play passed. The isolated verifier
reported CIPC_INDEPENDENT_PLAY|packages=12|exact=12|status=PASS.

| Stack | Wiki10 payload | GGUF payload | Combined payload | Bank bytes |
|---|---:|---:|---:|---:|
| Control | 202077 | 6205 | 208039 | 78 |
| W | 202077 | 6205 | 208039 | 78 |
| A | 202077 | 6017 | 207891 | 90 |
| WA | 202077 | 6205 | 208039 | 78 |

Evaluation inputs: 524160 bytes per single domain; 1048320 bytes combined.
Physical TAR packages: Wiki10 and combined 737280 bytes; GGUF 542720
bytes, identical across stacks. Payload plus bank savings for A vs control:
176 bytes on GGUF, 136 on combined, -12 on Wiki10. Joint training did not
improve this bounded test. No neural weight updates; pre-existing common
prior; not a generalization or executable-function transfer proof.

Full-volume run 47548438039: 48 GGUF body ingestion and 20 individual Wiki10
part checks passed; aggregate SHA check failed because the program pinned
the historical November snapshot instead of the December 1 direct-room
snapshot. Original job 142300514337 recorded historical_match=0 and exact
restore of its own source. The corrected source manifest pins all twenty
raw/rooms/stubs digests plus the original aggregate; do not bypass either
integrity gate. Full-volume results pending. Next target: multi-generation
catalog continuation, balanced and volume-weighted exposures, frozen
holdout per generation, independently verified package accounting without
TAR rounding masking small differences.
