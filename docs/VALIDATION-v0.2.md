# Runloom v0.2 validation

Validated on PING Linux, 2026-12-14. No paid inference, cloud compilation or device
operation was performed for this release.

- 25 unit/regression tests passed, including generic software profile continuity
  across fixture/Codex ownership, immutable named argv checks and bounded timeouts.
- Real pinned agentctl bootstrap and software profile planning succeeded. The
  supplied capability fixture exercised selection only; it is not live discovery.
- Real skillctl preview/apply, lock creation and lock check succeeded for
  project-delivery. Lock bytes are committed; host receipts stay private.
- A real native Goose 1.61.1 process completed both historical benchmark fixture
  phases through scoped MCP and eight synthetic HTTP responses. Zero paid calls.
- Windows sandbox run: 23 passed, one symlink test skipped, one loopback socket test
  blocked by WinError 10013. The same complete suite passed on Linux.
- First direct fixture invocation lacked PYTHONPATH and failed at import. The
  corrected local fixture invocation passed; no external request was retried.

The generic profile round trip uses deterministic source and mocked dependency
responses in its unit test. It does not establish a new live Goose-to-Codex result.
The earlier live pilot remains separately recorded in VALIDATION.md.
Other project languages and toolchains have not yet been exercised. The
quantization branch supplies an unbound template, not model/device validation.

Text files use LF checkout bytes so skill locks remain stable across Git hosts.
The Python package and private state identifiers remain compatible with v0.1.
