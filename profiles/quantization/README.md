# Quantization specialization

This branch adds a skill, two versioned role definitions and an intentionally
unbound profile to Runloom main. The shared Python core and adapters are identical.
Merge main regularly; keep domain changes under profiles, skills and registry.

`profile-init quantization` refuses execution while `template_only` is true.
To bind a real experiment, provide the protected files named by the profile:

- `acceptance.json`: checkpoint and dataset manifest hashes, weight license,
  disjoint calibration/selection/held-out splits, Linux target, three runtime
  versions, full-INT8/HTP evidence requirements, quality metrics/loss limits,
  matched baseline provenance, timing boundaries, warmup/repetitions, p50/p95
  gates and remote disk reserve/cleanup policy.
- `check_candidate.py ROOT`: fail on missing artifacts, full-INT8/HTP evidence,
  held-out quality or speed failure for **any** required runtime. Verify report
  references and artifact hashes against actual outputs, not just a pass flag.
- `check_release.py ROOT`: independently verify the same evidence plus the review,
  redistribution terms and complete HF model package. A successful process exit
  alone must not replace model quality or backend evidence.

Review and freeze those acceptance files, assign a unique request ID, adjust the
owned paths and explicit request budget, then remove `template_only` in the bound
project profile. Install the locked skills before initializing the task.
Specific model assets, datasets, board access, SDKs and cloud jobs are intentionally
not bundled. This template grants no new external action or spending permission.

Branch validation covers skill installation/lock consistency, profile refusal
before dependency calls, and the shared model-free regression suite. No model
has been quantized or benchmarked by this branch template itself.
