# Validation, 2026-12-14

This is the historical v0.1.0 pilot, before the Runloom rename and generic profiles.
Its task records, hashes and outcomes are retained without relabeling them as v0.2.0
live results. The original layout is available in the [v0.1.0 tag](https://github.com/anan1999/runloom/tree/v0.1.0).

A real native Goose 1.61.1 run on Linux used the existing company Gateway with Gemini 3.8 Flash / requested medium. It read the complete pinned skill through MCP, wrote the assigned source, passed the immutable implementation check and stopped at a checkpoint. Four actual Gateway requests reported 23,716 tokens in total; cost is unknown. No paid retry occurred.

The existing Codex chat claimed the next phase of **the same task ID**, read the saved source and skill, wrote only the review and passed the final check. Source SHA-256 was unchanged. The task completed with four of eight Gateway requests still available; the ledger was not reset. This was a real Codex chat/tool continuation, not a spawned Codex CLI or migrated native chat. Agentctl records implementation and review as succeeded and its external verification as passed.

## Separate test evidence

- 19 model-free unit/regression tests passed on PING Linux.
- A real native Goose process/MCP fixture completed both stages with eight deterministic fake HTTP responses and zero paid calls. This is transport evidence, not a live model result.
- The initial four-response fixture selected the wrong native tool and failed; the corrected fixture passed. Original failure logs remain private.
- The real implementation passed 18 fixed cases; Codex's final gate added six cases.
- Skillctl installation, lock creation, check and existing-lock restore all ran against pinned upstream code.

Machine-readable source/skill hashes and actual role/model/request records are in [validation.json](validation.json). The saved implementation and review are in [examples](../examples). Raw native reasoning, credentials, leases and local databases are excluded from Git.

## Limits

The pilot summarizes synthetic metadata. It does not quantize a neural model or measure ARM/HTP speed. Extreme integer conversion and ratio overflow beyond the fixed fixtures are not covered. The demo source is not a production benchmarking library.

A single canonical host database prevents split ownership. Exported capsules are read-only archives when restored; administrative live-database relocation is not implemented. Harness choice does not imply every harness can change its native model or enforce its LLM budget. Codex's native model/usage/cost remain unknown. No existing Codex login, production device, HF model or old Agent Control plan was changed.
