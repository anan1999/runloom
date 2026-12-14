---
name: quantization-validation
description: Prepare and audit Linux full-INT8 HTP model experiments with held-out quality, matched latency and three-runtime evidence before a Hugging Face release.
---

Bind the exact checkpoint SHA-256, upstream weight license, input/output contract,
calibration split and disjoint held-out split before selecting a candidate. Preserve
the original FP32 quality baseline. Tune only on calibration/selection data.

For this profile, require Linux, full learned-graph INT8 and HTP execution for
TFLite, ONNX and QNN native. Inspect compiled graphs and backend partition logs;
successful inference alone does not establish either condition. Record any host
pre/postprocessing explicitly and include it in matched end-to-end timings.

Freeze task-specific quality metrics and allowed losses before experimentation.
Use the same checkpoint, data, board, power/performance settings, warmup and timing
boundary for the baseline and candidate. Label a reconstructed Qualcomm default
baseline as reconstructed; do not claim it is an official published model.

Keep work and bulky assets on the configured remote workspace. Measure free space
before materialization. Retain original weights, calibration provenance, the best
candidate and verification records; delete only scoped, authorized failed or
superseded artifacts after checking references. Never delete Git or the only copy
of a retained asset. Report unknown/missing measurements as missing, never zero.

Before HF upload require all three runtime checks, quality and speed gates,
redistribution rights, downloadable models, reproducible inference examples,
I/O and postprocessing specs, provenance and measured quality/latency reports.
Publish private first under the task's authorization. Cloud compilation and device
operations need their own existing authorization; never retry a paid request
automatically. An unbound profile is not an accepted experiment.
