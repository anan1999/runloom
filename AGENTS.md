# Runloom

Use one selected harness for a run. Read README.md and invoke `python -B -m harness_workbench --help`.
Task state is in `.hwb/`, not this chat. `context` supplies the exact current task, owned paths,
selected role, pinned skill and immutable checks. Keep the existing task ID across harness handoff.
Do not edit `.hwb/` by hand or change the frozen checks to make a task pass.
Keep credentials and native sessions host-local. No automatic paid retry, provider switch or deployment.
Goose workers only use the workbench MCP tools. A Codex continuation can use the same CLI from its existing chat.
Record unknown model/cost as unknown. A fixture is not a live harness success.
New code must preserve existing project edits. Run `python -B -m unittest discover -s tests -v`.

`main` is project-neutral. Domain-specific recipes belong in profiles or a specialist branch.
`codex/quantization` layers quantization guidance on the same core. Do not move domain assumptions
into the shared state machine. Native sessions and private host settings are not portable credentials.
