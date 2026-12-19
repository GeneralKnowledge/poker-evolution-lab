# Provenance

Moved out of GeneralKnowledge/1060 (`poker-evolution-lab/`, PR #59) with `git subtree split`, so the history
below is the original history with the directory prefix removed. Source commit: `2f89fce4419f7a8dbab52b1939591ff1274199e7`.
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

Latest sync: 1060 jiim6c 2f89fce (label corrections, ABR exploitability round 1, PPO s48 vs router comparison; before that 81237aa: router confirmed, 10-round M3 overhead, PPO s48 held-out; a57fc7e: 48-sample alignment, router, pre-registration). First move: 11c61a7.

| Gate | Before (1060 at 2f89fce) | After (this repo) |
|---|---|---|
| Lab tests | 35 passed, 3 skipped | 37 passed, 3 skipped (+ 2 PCM1 gate tests; the 3 skips need a local sharingan-serve) |
| E1-A fingerprint | 5cabe30562e51f0f | 5cabe30562e51f0f |
| E1 short session, seeds 1-3 (250 decks, 4 workers) | reference | identical JSON except the wall-clock `minutes` field (also identical to 11c61a7) |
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
| 54560a6 | ? | 2026-12-19 | Add LICENSE |
| 1122f9a | af28004 | 2026-12-19 | PHH Zenodo manifest + filtered-size sample; SHARINGAN hybrid agent, adversarial opponents,... |
| 19e904b | 5c7937c | 2026-12-19 | SHARINGAN hybrid exploratory screen (dev seeds 400-405, 12K hands per lineup) |
| 57dba62 | 86a42e3 | 2026-12-19 | Versioned equity-sample features (default 48), neural feature reuse in the recorder, 48-vs... |
| a158bf2 | a0e8bfc | 2026-12-19 | Selective fallback: router fit, exploratory evaluation on monitor seeds 6000-6104, pooled ... |
| ae6704e | a57fc7e | 2026-12-19 | Fallback router: training labels (train seeds 10400-10601, train opponents) and pre-regist... |
| 2f908df | ? | 2026-12-19 | Sync from 1060 a57fc7e: PROVENANCE history map, checksums and gates |
| 2d0b21d | dfb6af2 | 2026-12-19 | M3 at 48 samples: 10-round interleaved overhead (median 6.2% compute, 8.5% stored; per-rou... |
| f33d806 | 81237aa | 2026-12-19 | Router fallback CONFIRMED under the pre-registered rule: +38.4 [21.0, 55.8] bb/100 vs E1-A... |
| e85406d | 366613d | 2026-12-19 | Evaluation tools: approximate best-response exploiter (research/exploit_abr.py) and paired... |
| 87b1e1d | ? | 2026-12-19 | Sync from 1060 81237aa: PROVENANCE history map, checksums and gates |
| 890f07e | bebbc9d | 2026-12-19 | Pre-register PPO s48 vs router comparison and ABR exploitability runs |
| d264cd9 | 5cc50c9 | 2026-12-19 | PPO s48 vs router fallback (pre-registered, confirm seeds 460-464/480-484): PPO s48 better... |
| 606734c | 8f5d2ff | 2026-12-19 | ABR exploitability at the pre-registered budget (about 23K training hands per target): E1-... |
| 05a3b84 | f79635b | 2026-12-19 | Pre-register ABR round 2 (576K hands per target + untrained control) |
| 12b8046 | 2f89fce | 2026-12-19 | Label corrections: fallback confirmation note says confirmation seeds 450-454/470-474; con... |

## Checksums at extraction (results, seeds, checkpoints)

SHA-256 of every result, reference, checkpoint and seed file as it was at `2f89fce`.
`sha256sum -c` against this block (paths relative to the repo root) shows whether any have changed.

```
5de7ff222f39ab22b9be8db28856346070dc582bec7ed9d88f3c855dccb73b21  compression/reference/bc.pcm
8b122f03918e7648b8019ff1695008b9471a4245be73f2095fba166003714ede  compression/reference/bc_outputs.npz
6a12f29c3be50fb2b97c5fb538fa6c3d287fc6dc834221d65ab4df6f66c6e7de  compression/reference/ppo_cloud_it115.pcm
d2c9a1da7ecfb30645dcf6a66a126d607b4415d44b36408b1d83863b795af57b  compression/reference/ppo_cloud_it115_outputs.npz
76c29f5e007f0788cc48dcdc0c68576bcdce3b89626cc257d1eb7480ac20b94d  experience/seeds.py
9136d72ba5f3754441e60c7043f33f3a88c1521b2bacf7a0d626ba319ca80ab5  experiments/e1_six_max.json
52888bfc93ccd7baee5b37a70d308e1d07725fa1a2aeff93aa81017629516bfc  results/abr_fallback.json
f3fd660a4556a7586069935320e978348014f11c20a410fe2c11481f2884bd4e  results/abr_mathematical.json
a5d529197e8ab4ba3c040cbcbe7bc866ad0d2effc1656807268c7e2dd58ebf97  results/abr_ppo_s48.json
9f8ff73ba6535ea9db5639fd287b0ba860e0d697319e1e8a702378c9b129babc  results/c0_decisions.npz
3dc797cdacc77a9704ae66e8c1e0e41a480f1d606d1d4507db3e17271353c154  results/c1_features.json
ececbac885224be11da1cc09fc834d9b3f2cdf176cddc8caf18c41bc668272b2  results/c1_features.md
1f967a033279cec398803aa0d29a6578f3590269c370cdbfae267db1efd0e5c3  results/challengers_compare.json
e541a60a7932451c1f59e90610bfaa1b1fe4a5c348979ad1209559b411568480  results/challengers_compare.log
fbec68468dfd1efc2e21172ac1530247afbbb96364acd53fddbd1842a289021d  results/challengers_prereg.json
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
ff660c291edece346025e910c49ae51825122a0b73d8b47773d8f1fd9b290386  results/fallback_confirm.json
aade91545b41e67bbde3ba0d5a64f1b1ea99cf2c8ec6777af38673fe93f527fd  results/fallback_confirm.log
32af53506ff2ec403a64f306f69c81e58d830fcc7f10983761ecbdadc95bd490  results/fallback_confirm_prereg.json
c9454287ac7ecc259d7633ddeafd4b6a58fb4672876f8da8a3b8d80fa44b0bfd  results/fallback_confirm_summary.json
b2d079abdeb41ca9de032fec9b17fbab5eadca234504d7bfe256a462f55b9e4c  results/fallback_eval.json
ca534070b207f014092d0e84e9b8f9f0235a78fce7fc36199fd1ae04851c2293  results/fallback_eval.log
8551fd519594a9238254a17b60bab3220000c53a89d0c8c8ddb97827a34c8845  results/fallback_eval_summary.json
5a05f7e9561b9c421cd9e91e69c4a59d40fc27afc41928d9df549abc5f6bd1bb  results/fallback_labels.json.gz
763f7f1f1cb225293b4d9d3b605c8ffd612a9f0a81195744c25fdfb2ebe9a1dd  results/fallback_router.json
93302fe11d64c2e0adee2a538a962243a48e967162b1be5f296e2a5554dcd429  results/feature_samples_compare.json
4be814fd55a3033b4d8221027748d7272289ee1a0810ddeb6598f17ee2fee164  results/feature_samples_training.log
6f166ab408195b589f59e82926d30e54945916d04c013c7562c4ed2c92fcb346  results/hall_of_fame.json
851e2e918a80c0bbdb64c71a3b36c0094b3a9b6bdfed1fe4cba41e190f9ba81c  results/m0_throughput_cloud.json
0ee059eeae4622179880e0dc6af2eda5786e714e261b5f5ebafb95ecb24dbfa8  results/m1_dev_tuning.md
9fc569809a34fc2ef6068d780171912d8b0a874552cf5924488e9ff14500c13f  results/m2_confirm_style_aggressive.json
1bf4d3f61fbd85915934f1d3853dd71d105c5b281088cb08af0527c029d2371b  results/m2_leaderboards.json
d81bf6fb07d2acdb2a3fae3dafff2a9da8e79cea023045dd525fda1b4bd5c443  results/m2_leaderboards.md
9456f6f76011daf6942a513345ea90595d8474db1862128dd0e1ec77454b11b2  results/m3_overhead_modes.json
c52016ca749c41018c7b2f904f8d142086a2e2eb82b8f731598e723b25dbf6c7  results/m3a_gate.json
47213b101f1a4f344880d64b26230fc7d83d22745b3be5582cb9bf499bbb06ca  results/m3b_gate.json
34a3d6274b25e4125c937bb8942c61ca85deb1c478eb0cf18dd584445378afb2  results/m3b_overhead.json
f02fffe432945cb34b4b75ccff684aef395b2b74b4892838ad61a0a7a55c7d58  results/m5_ppo_cloud.md
afd5f81a67d541a84d916f4df7c5f71d1a6d3e5439925d6ba6c96ac35027c849  results/m5_ppo_cloud_confirm.json
a9ddbbf86ebb38b39b2c355370c8bb4d32b11ee37b09fb60347371a116b5991e  results/m5_ppo_cloud_heldout.json
df3185eb81fdefcfeb4e20ea5a5e12cf43ebdc723bde6c502dcf17a4d649bea4  results/m5_ppo_cloud_log.jsonl
4463f994dc1c8fb0d5a27e51f9ec95ae1889fea394df1968dfa2ad6e8bac87ef  results/pc0_baseline.json
a80c81e8a3c0825804bda55189adc3c18e4a25d08b76ea5d5b1b08d44d40d827  results/pc0_divergence_ppo_vs_bc.json
ec92004f7091c6f17b7e9add6ed03ea0d9bd6fc6a7f2abc6db26a32830bb945c  results/phh_audit.md
ed5a52ea24e2aaf99e0b12a2db5aaeb75a9ea2dffe7c1eb33c6c947cc15a52f6  results/phh_audit_github.json
654e7e052ab3ec0eec5e1872c785d92b80ecc12afe24bd7b8d02818261a47926  results/phh_zenodo_manifest.json
0f66eb7ce620a4a902da1e96dfe49374d83d55b6ccaaae7d2852fd4e96d30c03  results/phh_zenodo_manifest.md
91a789aa8ead42d0193d7e55501b2f88642c1aca1683b1b21f017023e7b368af  results/phh_zenodo_sample.json
2cb1ae3d034ae9ce3bc1f86f1fe3e75588eddee83fb1b3abb3519c33bb23e02b  results/ppo_s48_heldout_507.json
3ca89f20d344ca7501ca71173e8d85e82b2d1ef98c4c762ce4839cf2f39b3519  results/ppo_s48_heldout_508.json
596cdbf9a1270f79beaad5324c2a509828d0ee052e40cd968057307e2b5a957a  results/ppo_s48_heldout_509.json
9aedbeea44435e4f2a0e423bbd1ad590c613b104db53c0c35fc3fe3e8955b245  results/sharingan_hybrid_screen.json
99df2d5cb55070047aca54832e8af17ca37fd54f1ee1c086101d87ecd8254fbc  results/sharingan_hybrid_screen.log
e24590c08084cb014909f229446e9ee024766267b5430a1806ac45162570065b  results/sharingan_screen_8090.json
7981eea4e469dcdd1721409ae3bf81ed719f979581881ff56d6c5257069261e6  results/sharingan_stage1_8090.json
1d4d66d27563bedc50b6d1dcd00443d347282f0c1c16b673bdf98cb317ba151f  training/checkpoints/bc.npz
274d7b94db9e1d628a71abb0017f514195b21415d12b47d6fd231b9f5dd432b0  training/checkpoints/bc.pt
11f56b71f28f360e7200426ae4d0dc1cc478c3e43a0552ff0a4dc58a689ddf34  training/checkpoints/bc_s100.npz
7cfecd9013720c3b4bb097f5df4c842fc38448c072aebcec5e5ecd96ac8b821d  training/checkpoints/bc_s100.pt
f8e6a41222fc0d98c5057184180283055ce7ad35ead31489505ae9f589bd9218  training/checkpoints/bc_s48.npz
aa49591a263f03be234a2f34224aed41acc3baf3c4284b15f00b44de3566b717  training/checkpoints/bc_s48.pt
e66aa671a5bd1cf3f16b2fb1ecc107592de3a2072366cf86f0c67612fdbd0a1a  training/checkpoints/ppo_cloud_it115.npz
672e60782030723c22515716c01dfcf1d29401fa0264f665d9907ebc71894afa  training/checkpoints/ppo_s100.npz
66541959a50bcb0a91243db408e89843afd6fe0472f62902f7974a210410061d  training/checkpoints/ppo_s48.npz
```
