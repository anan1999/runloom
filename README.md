# Harness Workbench

Run a task with one harness, save its checked files and remaining budget, then
continue the same task with another harness. Python 3.10+, standard library only.
Work is local to a selected host; model weights and large outputs stay outside the portable capsule.

This repository connects [agentctl](https://github.com/anan1999/agentctl) for
role/difficulty/model planning and [skillctl](https://github.com/anan1999/skillctl)
for pinned skill installation. It does not require the older Agent Control service.

## What is shared

- One SQLite task ID and event history, independent of native chat/session IDs.
- Versioned role profiles in `agents.json` and actual agentctl plan references.
- A real `skillctl.lock.json`, managed installed skill, and hash-bound task context.
- Exact owned paths, compare-and-swap source writes, and fixed external checks.
- One request ledger: a harness change never resets the Gateway budget.
- A UTF-8 JSON capsule with checked files and history; no native chat, keys or model weights.

The native Goose adapter runs a scoped stdio MCP and a transient loopback Gateway
proxy only for that run. Neither remains a management daemon. A Codex continuation
uses the same CLI in its existing authenticated chat; it does not change Codex login.

## Start locally

Clone the two dependencies at the commits in `deps.lock.json` into your own tool directory.
From this checkout, configure their explicit locations:

```sh
python -B -m harness_workbench bootstrap --agentctl /tools/agentctl --skillctl /tools/skillctl
python -B -m harness_workbench install-skills
python -B -m harness_workbench demo-init
```

`bootstrap` uses private project-local configuration; it leaves global settings alone.
`install-skills` is an explicit mutation command: it previews and applies the named
demo skill and lockfile to the project's `.agents/skills`. Existing drift is blocked.
The lockfile contains complete skill content: review before sharing a real private skill.

`demo-init` calls real agentctl and skillctl, selects a role/model/effort from the
explicit capability set and creates a task. Its current live-demo profile is
`gemini-3.8-flash` / `medium`; it does not imply support by other providers.
`default` is not an effort supported by the pinned agentctl version, so it is never
silently relabeled as `medium`. Registry versions and skills are frozen at task creation.

For a general workflow, inspect `agents`, use `plan --task-file TASK --models-file CAPABILITIES`
to obtain an actual agentctl proposal, then `create --request-id ID --spec TASK_SPEC.json`
to freeze your reviewed phases and checks. A phase declares `role`, `agent_version`,
`instruction`, `write_paths` and a pinned `check`; it may override the task's Gateway
`selection` with its own supported model/effort pair. See `docs/task-spec.example.json`.
`plan` does not dispatch or approve side effects. `run-goose --all-stages` explicitly
continues successful phases with the same task budget; it never retries a blocked phase.
Existing lockfiles are restored instead of regenerated. Dependencies must match their
clean Git revisions in `deps.lock.json`; host paths remain private.

## Goose → Codex on one task

The demo implements a small benchmark metadata API, then independently reviews it.
No model conversion, HTP inference, AI Hub job or HF upload is performed.

Use an existing installed native Goose binary and a **host-local** configuration:

```json
{
  "goose_executable": "/tools/goose",
  "gateway_loader": "/existing/gateway-delegate/scripts/delegate.py"
}
```

The credential loader must be trusted and explicitly configured. This adapter
expects its `configuration(with_key=True)` interface; no credential values are
saved in this repository. Other provider adapters are future work.

```sh
python -B -m harness_workbench run-goose TASK_ID --config /private/goose.json
python -B -m harness_workbench status TASK_ID
python -B -m harness_workbench export TASK_ID --output /private/checkpoint.json
```

The live demo is bounded to **8 requests**, 4096 maximum output tokens per request,
and a 240-second native process deadline. An upstream failure/truncation blocks
future paid calls. Reservations survive interruption. There is no automatic retry.

From Codex (or another supported file/CLI harness), continue that ID:

```sh
python -B -m harness_workbench claim TASK_ID --harness codex
python -B -m harness_workbench context TASK_ID --token LEASE
python -B -m harness_workbench write TASK_ID --token LEASE --path demo/review.md --file /private/review.md
python -B -m harness_workbench check TASK_ID --token LEASE
python -B -m harness_workbench checkpoint TASK_ID --token LEASE
```

Keep the lease private. The review stage cannot edit the implementation. For a
read-only archive, start from an empty target workspace and use `restore --file CAPSULE`.
Restored tasks cannot acquire a lease or spend budget: live continuity uses the same
canonical host database (for example via SSH to PING). Administrative relocation of
that live authority is not implemented. This avoids cloned databases becoming two writers.
Conflicting files, active ownership, changed checks or tampered hashes block continuation.
Native sessions stay host-local. Expired/crashed leases are not automatically stolen;
manual process reconciliation is required before any recovery implementation.

## Limits and evidence

- This is trusted-host coordination, not an OS sandbox. A harness with arbitrary
  shell access can bypass the CLI; workbench MCP itself exposes no shell/network tool.
- Hard request accounting covers calls through the scoped Gateway proxy. Native
  Codex subscription calls are not intercepted and their model/cost remain unknown.
- Requested effort is recorded; provider-internal thinking enforcement is unverified.
- Source/skill hashes and file checks do not prove model quality or device compatibility.
- Goose's Linux process adapter is the live target. Other native harness launchers
  and their automatic skill discovery need separate validation.
- Agentctl execution records are linked evidence; core task/checkpoint state is authoritative.
- Raw sessions, private host paths, tokens and SQLite state are ignored by Git.

## Checks

```sh
python -B -m unittest discover -s tests -v
```

Core tests are model-free. Integration and live results are recorded separately in
`docs/VALIDATION.md`; no fixture is counted as a real Goose/Codex task.
