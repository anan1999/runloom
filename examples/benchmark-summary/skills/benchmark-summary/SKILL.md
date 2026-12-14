---
name: benchmark-summary
description: Implement and review a small benchmark-report summary without mistaking metadata for new HTP measurements.
---

Read the supplied API and only edit owned files. Treat every runtime independently.
Accept a speedup only when quality_passed is exactly true and both p95 values are finite positive numbers.
Boolean numbers are invalid. Invalid numbers must raise ValueError; never silently coerce strings.
Keep tests and thresholds unchanged. Call the pinned check before requesting a checkpoint.
This task processes synthetic metadata; it does not run neural inference or establish HTP speed.
