# G2: Ranked refinement and continuous geometry, v0.10.1

MAB-1.1 remains the controlling specification. The user's requested additional acceptance dimension is **cross-scale geometric fidelity and stable local detail**: the scene is not tied to one image pixel grid. This is part of G2, not a replacement for M1, M2, or G1–G5. A high resolution image, a larger mesh, or passing unit tests alone is not a G2 pass. No parameter budget or external tool defines the ultimate ceiling. Changes in this iteration are restricted to GRE, its CLI, its tests, docs and version metadata. Existing world, renderer, semantic, physics, emotion and memory implementations remain unchanged. New object definitions can still be registered after training; an unknown object's morphology and visual detail cannot be inferred reliably from an unseen text description alone.

## Problem and intervention

- The original critic regresses an absolute IoU on corrupted and repaired fields, and uses a tiny score increment for acceptance. The previous 20/20 rejection result was reproduced on a newly trained same-config base (100 synthetic assets, 24³, 60/20/20, seed 300, base seed 42; channels 16, latent 8; codec 35 epochs, flow 60 epochs). Legacy refiner 20 epochs, 2 pairs, seed 90210. 10 test assets × 2 seeds at 32 steps; all 20 rejected. Initial IoU 0.4657196, surface F-score 0.7076098, Chamfer L1 0.0854002.
- `ranking.py`: spatial conditional field prior, independent residual proposal; bounded candidate line search. Independent critic has a separate spatial prior and 4 learned quality outputs (occupancy IoU, near-surface field fit, 3-axis silhouette overlap, near-surface gradient agreement). Weighted objective is a replaceable METHOD, not the G2 terminal metric. Pairwise gain supervision on actual proposals, independent proposal/critic training; validation-only acceptance margin. Candidate topology, exact voxel lock and immutable prior checks are hard gates. Predicted gain is never a proof of true quality; measure test gain, false accepts and regressions separately. The target never enters `ranked_refine`.
- `continuous.py`: coordinate-conditioned signed-field correction with bounded residual near surfaces; same coordinate is evaluated from the same field/checkpoint/prompt, regardless of sample grid and query chunk. Correction vanishes at coarse lattice nodes. A point query can target a small region without allocating a complete dense fine field. Full mesh extraction is still dense marching cubes, has a face limit and a RAM estimate; not sparse octree, not infinite resolution or guaranteed new detail. An extracted higher-resolution asset is a new immutable revision, not an in-place change of world identity. Source field/checkpoint hashes are recorded. Dynamic GPU/CPU memory policy reused, no fixed hardware SKU. CPU verified only.

## Detail experiment

50 analytic signed fields, 64³; 30 train/10 validation/10 test; five shape families (fluted vase, ribbed ring, ribbed ellipsoid, grooved double lobe, smooth ellipsoid); independent seed per asset, same families across splits. Coarse input obtained by trilinear resampling of the corresponding high-resolution target to 24³. Training 15 epochs, 2,048 queried coordinates per asset, seed 77, width 64. Both inference paths receive identical coarse samples; the target is used only for scoring the output. This is a supervised super-resolution comparison, not open-world text generation or real scanned assets.

| Metric | Trilinear 24→64 | Learned continuous correction |
|---|---:|---:|
| IoU | 0.910580 | 0.917869 |
| F-score (0.025 normalized units) | 0.596062 | 0.599284 |
| Chamfer L1 | 0.023687 | 0.023386 |
| Normal angle mean | 14.9121° | 14.5296° |
| Field MAE | 0.004261 | 0.004170 |
| Valid topology (edge/degenerate checks) | 10/10 | 10/10 |

Some individual examples regress (e.g. first fluted vase IoU), and the gain is small; no claim of photo realism or unseen topology generalization. Training inputs are analytic fields, not necessarily metric distance fields. Test F-score/Chamfer use sampled mesh points, thus a sampling-dependent statistic. Coarse node and common-coordinate consistency use floating point tolerance, not bitwise equality across GPU devices. Fine geometry still needs true high-resolution scans/teacher meshes, multi-resolution supervision, adaptive extraction, topology-aware refinements and close-range clay blind tests. A fixed grid upsample is a baseline, not learned detail. A neural prior does not certify an unseen species; explicit external rule/geometry registry remains available and weight hashes stay unchanged.

Reference direction: DeepSDF (Park et al., CVPR 2019, https://arxiv.org/abs/1901.05103), continuous implicit geometry; the implementation here is independently designed, not the DeepSDF model or pretrained weights.

## Critic result and selected method

The simpler alternative `expected.py` is recommended for this release: two independently parameterized spatial predictors trained on the same training split, one proposes a field, the other predicts an expected field for quality comparison. The critic is not given any test ground truth. The candidate rank uses the same four metric utilities as the pairwise approach, and topology/lock gates remain independent. The expected field is a learned prior, not a measurement of the real object. Two networks total 180,802 parameters; with the existing 112,593-parameter base, 293,395 geometry parameters (excluding the optional continuous detail model and other experts). Previous refiner had 24,242 additional parameters, so gains cannot be attributed solely to the critic: proposal architecture, supervision and extra capacity changed together. No same-capacity ablation yet.

Training: same 100-asset 24³ dataset and base checkpoint as reproduced legacy; 20 epochs, batch 8, seed 90210, AdamW .002. Calibration on 20 validation cases uses four refinement iterations, compares margins 0/.005/.015/.03; selected .015 (mean validation utility gain .099464, 20/20 accepted, 0 harmful beyond .005). Test: first 10 independent test assets, seeds 42/43, 32 geometry steps, no reference image/depth. Test target used only after inference. `expected_eval.json` labels the generic candidate ranker as `ranked`; this report corresponds to the ExpectedFieldRefiner, not the unfinished learned pairwise head.

| Metric | Legacy | Expected field (1/4/8 max iterations) |
|---|---:|---:|
| Mean IoU | .465720 | .644256 |
| Surface F-score (threshold .10) | .707610 | .829986 |
| Chamfer L1 | .085400 | .063855 |
| Composite utility | .669263 | .780792 |
| Accepted cases | 0/20 | 20/20 |
| Accepted iterations (4-budget) | 0 | 20 |
| Beneficial accepted (utility gain > .005) | 0 | 18 |
| Neutral accepted (abs utility gain <= .005) | 0 | 1 |
| Harmful accepted (utility gain < -.005) | 0 | 1 |
| IoU regressions > .005 | 0 | 0 |
| Valid topology (edge/degenerate checks) | 20/20 | 20/20 |

The all-reject failure is resolved in this limited test; **G2 is NOT passed**. There was one harmful case (shape_00022, vase, seed 42: IoU +.00556, utility -.01201, F-score -.17688), and one near-neutral case (shape_00047, vase, seed 42: utility +.00268, F-score -.09370). The 1/4/8 max iteration results are identical: all 20 accepted once and stopped. This is not a demonstrated ability to improve indefinitely or a complete solution to fine topology. Need stronger multi-scale proposals, topology-specific critics, true scanned/teacher assets and held-out families. A full pairwise critic long-run was stopped after the last logged critic epoch 5 (requested 12); no checkpoint or formal quality result. Its short CPU training/load path is tested; it is not the recommended model. The raw partial log is retained. The expected-field result is not a controlled isolate of the critic alone.

CLI text-only ring generation and 24→64 extraction succeeded (1,420 to 11,364 triangles; zero tested boundary/nonmanifold/degenerate edges). Triangle count is not fidelity. Detail checkpoint trained on a different synthetic prompt distribution; no ground truth exists for this generated ring, so no fidelity claim for its enhanced mesh. Registration test creates a novel three-axis cross asset after training, uses it in a World, and verifies both base and critic checkpoint SHA-256 unchanged. Existing runtime biology rules remain outside weights.

## Engineering evidence

77 passed, 3 skipped (MuJoCo, Mitsuba, CUDA unavailable). Original 69 pass retained; eight added tests. One initial test failure was a mistyped expected tensor shape (missing one spatial dimension), corrected without changing solver acceptance criteria. See `TEST_RESULTS_v0.10.1.txt` and `results_v0.10.1/`. No real teacher models, real scanned assets, GPU measurements or photo-realism comparison executed. Final geometry architecture is not restricted to these two methods, the five synthetic families, or the current dense resolution budget; keep G2 as the next priority until real-quality gate passes.
