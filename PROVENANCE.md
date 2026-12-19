# Provenance

Moved out of GeneralKnowledge/1060 (`poker-evolution-lab/`, PR #59) with `git subtree split`, so the history
below is the original history with the directory prefix removed. Source commit: `11c61a7a7bf57b33878421493b8320d0a604197e`.
The original directory stays in 1060 until this repository's gates pass and the lab's thread switches over.

## What changed in the move (Stage 5 commit)

| Change | Why |
|---|---|
| `compression/pcm.py` removed; importers use `compression_core.packing.pcm1` | Same PCM1 reader/writer, now in compression-core (verbatim golden tests there) |
| `compression/divergence.py` now a thin wrapper over `compression_core.validation.divergence` | The metric is shared; poker keeps its own action groups (raise, all-in) and the "bluff" focus |
| `tests/test_pcm1_checkpoints.py` added | Gate: `bc.pcm` and `ppo_cloud_it115.pcm` load through compression-core, equal the `.npz` checkpoints, and re-pack byte-identical |
| `requirements.txt` pins compression-core to a commit | Re-pin to the `v0.1.0` tag once it exists |
| `LICENSE` (MIT), this file | Licence decision 2026-12-19 |

Not switched yet: promotion and Hall of Fame (`tournaments/hall_of_fame.py`, `poker/evaluation/metrics.py`)
still use the lab's own code. evolution-core reproduces them for n >= 2 blocks, but for n = 1 poker returns a
zero-width interval and the core returns none, so that switch is a separate, reviewed change.

## Gates (run before and after the switch, cloud CPU)

| Gate | Before (1060 at 11c61a7) | After (this repo) |
|---|---|---|
| Lab tests | 26 passed | 28 passed (26 + 2 PCM1 gate tests) |
| E1-A fingerprint | 5cabe30562e51f0f | 5cabe30562e51f0f |
| E1 short session, seeds 1-3 (250 decks, 4 workers) | reference | identical JSON except the wall-clock `minutes` field |
| Existing PCM1 checkpoints through compression-core | n/a | equal tensors and dtypes, byte-identical re-pack |

SHARINGAN (`poker/agents/sharingan.py`, `research/sharingan_*.py`) needs a local sharingan-serve and was left out
of the gate runs; its unit test (`tests/test_sharingan_adapter.py`) runs without a server and passed.

## Licences

Lab code: the project owner's own, MIT. Dependencies: PokerKit (MIT), OpenSpiel (Apache-2.0), phevaluator
(Apache-2.0), numpy (BSD-3), compression-core (MIT). PHH data is not included (GitHub subset MIT, Zenodo CC BY 4.0).
SHARINGAN weights are not included.

## History map (this repo -> 1060)

| Here | 1060 | Date | Subject |
|---|---|---|---|
| b6c0584 | 9f539ba | 2026-12-19 | Poker Evolution Lab: M0 six-max PokerKit simulator, M1 mathematical agent and E1 gate |
| 52a06fb | 5df41d0 | 2026-12-19 | Poker Evolution Lab: M2 population, held-out benchmark, C0 representation, C1 feature anal... |
| d1e887b | 7025585 | 2026-12-19 | Poker Evolution Lab: confirmation run for style:aggressive on fresh held-out seeds, Hall o... |
| 4795e1c | 40ff9ed | 2026-12-19 | M5: PPO training pipeline (CPU actors + batched learner), BC init, first cloud run: dev +1... |
| e88d1f8 | 6e2e444 | 2026-12-19 | PC0: PCM1 packed export format (checksummed, exact round trip), FP32 reference models, bas... |
| ae760a1 | 2d98d11 | 2026-12-19 | PC: policy-divergence metric (KL, TV, raise/all-in/bluff frequency per stratum); PPO vs BC... |
| a76a8be | 4b1092c | 2026-12-19 | M3a: experience store (SQLite index + checksummed npz shards), provenance guard, seed-rang... |
| 75d0d71 | 72bcda8 | 2026-12-19 | M3b: SQLite job queue + coordinator/worker pool; gate: identical content hash for 1/4 work... |
| 0329119 | dd8c759 | 2026-12-19 | Review fixes (PR 59 audit): seed registry with legacy 1000-2999 + monitor ranges, checkpoi... |
| 5935e7a | d1d0268 | 2026-12-19 | SHARINGAN base model challenge stage 1 (local B-local-2e10 blueprint): compatibility pass,... |
| ebcc41e | 159822f | 2026-12-19 | PHH Data Lab audit: Pluribus 10,000/10,000 hands replay in PokerKit (6-max, 100 bb); WSOP ... |
| b779ff0 | 11c61a7 | 2026-12-19 | M3 overhead: per-mode measurement (storage ~0%, features dominate); integer-card phevaluat... |

## Checksums at extraction (results, seeds, checkpoints)

SHA-256 of every result, reference, checkpoint and seed file as it was at `11c61a7`.
`sha256sum -c` against this block (paths relative to the repo root) shows whether any have changed.

```
5de7ff222f39ab22b9be8db28856346070dc582bec7ed9d88f3c855dccb73b21  compression/reference/bc.pcm
8b122f03918e7648b8019ff1695008b9471a4245be73f2095fba166003714ede  compression/reference/bc_outputs.npz
6a12f29c3be50fb2b97c5fb538fa6c3d287fc6dc834221d65ab4df6f66c6e7de  compression/reference/ppo_cloud_it115.pcm
d2c9a1da7ecfb30645dcf6a66a126d607b4415d44b36408b1d83863b795af57b  compression/reference/ppo_cloud_it115_outputs.npz
b0e7dd6d78ae348e16edf8bf5aa0f11f6a16ae5278392923feef145be010a443  experience/seeds.py
9136d72ba5f3754441e60c7043f33f3a88c1521b2bacf7a0d626ba319ca80ab5  experiments/e1_six_max.json
9f8ff73ba6535ea9db5639fd287b0ba860e0d697319e1e8a702378c9b129babc  results/c0_decisions.npz
3dc797cdacc77a9704ae66e8c1e0e41a480f1d606d1d4507db3e17271353c154  results/c1_features.json
ececbac885224be11da1cc09fc834d9b3f2cdf176cddc8caf18c41bc668272b2  results/c1_features.md
ba309d8f9ed5d86550f07fe0543ba21fdb299dcfbb8c257531e517ee06d485dc  results/e1_gate_seed1.json
a113ccb4dcfab41f7d308cff07a6c46b6c22284aff36ab71109cc43eed04fef7  results/e1_gate_seed1_control.json
776db6db4182a59ae2d8b80345ba353e951d8a82313ebd7e920c49a5692398d7  results/e1_gate_seed1_subject.json
8a2f92974398ca416662ff5bd6c91d70462ea2b75d73611f2f9499b2b9d175e3  results/e1_gate_seed2.json
7e234b04517a7cb55bbc16c25c742c1b610d3caece07b2e8f9ec7f9a7448f2c7  results/e1_gate_seed2_control.json
2df1ff62758ad8595fe7e665b549f1f25b5dca586536e084e7c3a66fe09b1cf1  results/e1_gate_seed2_subject.json
23fb0f3d177e7103caeb729c1aa73f0785e588b1d54f46c5ea01f73ca45cfacb  results/e1_gate_seed3.json
b7dc50ad507b69f63e2841f23a4029e5e7992ca3f4cf1ca17812c520615309f1  results/e1_gate_seed3_control.json
401f76c82681c789721c1c47ccb49d7d7741ab1f5ea4f9f5782fa78133809307  results/e1_gate_seed3_subject.json
136ad3d398381bad3b1a189e36f71fc3480db25213d7b9d88115b3cbe993e510  results/e1_gate_summary.md
6f166ab408195b589f59e82926d30e54945916d04c013c7562c4ed2c92fcb346  results/hall_of_fame.json
851e2e918a80c0bbdb64c71a3b36c0094b3a9b6bdfed1fe4cba41e190f9ba81c  results/m0_throughput_cloud.json
0ee059eeae4622179880e0dc6af2eda5786e714e261b5f5ebafb95ecb24dbfa8  results/m1_dev_tuning.md
9fc569809a34fc2ef6068d780171912d8b0a874552cf5924488e9ff14500c13f  results/m2_confirm_style_aggressive.json
1bf4d3f61fbd85915934f1d3853dd71d105c5b281088cb08af0527c029d2371b  results/m2_leaderboards.json
d81bf6fb07d2acdb2a3fae3dafff2a9da8e79cea023045dd525fda1b4bd5c443  results/m2_leaderboards.md
b2c063c73b59b1932f5b21f7e08eeb183506e9c0412f4371532cc4dfb70e5965  results/m3_overhead_modes.json
134ba5ca2b0ff85e7668c3313f16f861148b57b700501330cbff65c8086b35de  results/m3a_gate.json
d36c1d949a6b89b6fd8125e5a87cfebfa2718c40719de5f4560061313d2592d8  results/m3b_gate.json
d4918982005aaed3440d4fd48edc1bd3ee390b834fea40a1622b7e28489f1b8c  results/m3b_overhead.json
f02fffe432945cb34b4b75ccff684aef395b2b74b4892838ad61a0a7a55c7d58  results/m5_ppo_cloud.md
afd5f81a67d541a84d916f4df7c5f71d1a6d3e5439925d6ba6c96ac35027c849  results/m5_ppo_cloud_confirm.json
a9ddbbf86ebb38b39b2c355370c8bb4d32b11ee37b09fb60347371a116b5991e  results/m5_ppo_cloud_heldout.json
df3185eb81fdefcfeb4e20ea5a5e12cf43ebdc723bde6c502dcf17a4d649bea4  results/m5_ppo_cloud_log.jsonl
4463f994dc1c8fb0d5a27e51f9ec95ae1889fea394df1968dfa2ad6e8bac87ef  results/pc0_baseline.json
a80c81e8a3c0825804bda55189adc3c18e4a25d08b76ea5d5b1b08d44d40d827  results/pc0_divergence_ppo_vs_bc.json
ec92004f7091c6f17b7e9add6ed03ea0d9bd6fc6a7f2abc6db26a32830bb945c  results/phh_audit.md
ed5a52ea24e2aaf99e0b12a2db5aaeb75a9ea2dffe7c1eb33c6c947cc15a52f6  results/phh_audit_github.json
e24590c08084cb014909f229446e9ee024766267b5430a1806ac45162570065b  results/sharingan_screen_8090.json
7981eea4e469dcdd1721409ae3bf81ed719f979581881ff56d6c5257069261e6  results/sharingan_stage1_8090.json
1d4d66d27563bedc50b6d1dcd00443d347282f0c1c16b673bdf98cb317ba151f  training/checkpoints/bc.npz
274d7b94db9e1d628a71abb0017f514195b21415d12b47d6fd231b9f5dd432b0  training/checkpoints/bc.pt
e66aa671a5bd1cf3f16b2fb1ecc107592de3a2072366cf86f0c67612fdbd0a1a  training/checkpoints/ppo_cloud_it115.npz
```
