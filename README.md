# Runloom

This is the **quantization specialization**. Start with [main](https://github.com/anan1999/runloom/tree/main)
for other projects. Read [the quantization binding guide](profiles/quantization/README.md)
before using the unbound profile; it does not run models or publish by itself.

**Switch tools. Keep the work moving.**

Runloom keeps a project's task, agent definitions, pinned skills, acceptance evidence
and remaining Gateway budget outside any single coding harness. One selected harness
can work through a task; another can claim its next checked phase on the same host.

[Architecture](docs/ARCHITECTURE.md) · [Current checks](docs/VALIDATION-v0.2.md) · [Historical live validation](docs/VALIDATION.md)
· [Quantization branch](https://github.com/anan1999/runloom/tree/codex/quantization)

## Branches

| Branch | Purpose |
|---|---|
| `main` | Project-neutral task state, agents, skills, adapters and configurable acceptance commands |
| `codex/quantization` | Optional quantization-specific profiles, skills and evidence requirements on top of the same core |

The core has no mandatory ML framework, model family, accelerator or calibration dataset.
It uses Python 3.10+ and the standard library. Project commands and dependencies remain
the project's responsibility; this does not mean every language/toolchain has been tested.

Runloom integrates [agentctl](https://github.com/anan1999/agentctl) for difficulty,
roles, model/effort proposals and execution records, and [skillctl](https://github.com/anan1999/skillctl)
for skill installation, conflict handling and portable locks. Their exact revisions
are in `deps.lock.json`. User-global settings stay unchanged.

## Start from a checkout

```sh
git clone https://github.com/anan1999/runloom.git
cd runloom
python -B -m harness_workbench bootstrap --agentctl /tools/agentctl --skillctl /tools/skillctl
python -B -m harness_workbench install-skills
python -B -m harness_workbench profile-init software --models-file /private/available-models.json
```

First obtain clean dependency checkouts at the commits in `deps.lock.json`.
Supply the models and requested effort levels your actual harness/provider supports;
`profiles/models.example.json` is a placeholder, not a live model capability claim.
`profile-init` calls real agentctl with strict no-downgrade selection. It does not
dispatch an agent. Repeating the same unchanged profile attaches to its task.

The Python module `harness_workbench`, `.hwb/` private state and `hwb` command remain
compatible identifiers from v0.1.0. The distribution and new console command are
named `runloom`. From a source checkout use `python -m harness_workbench` as above.

## Use your own project

- Version role definitions in `agents.json` and project-specific instructions in skills.
- Copy/adapt a profile under `profiles/NAME/profile.json`, or use `create --spec FILE`.
- Put acceptance scripts and their inputs under `protected_paths`; worker-owned paths
  cannot overlap those files. Phases can use Python checks or explicit named `argv`
  commands for other project tools. No shell concatenation is performed.
- Use `plan --task-file TASK --models-file CAPABILITIES` for agentctl's actual proposal.
  Unknown registry roles must be defined before using them in a profile.
- Native provider configuration is private and explicit. No model/provider is silently
  substituted when a harness lacks the requested capability.

See [task spec example](docs/task-spec.example.json). A named check can be configured as:

```json
{"argv":["npm","test"],"inputs":["package.json","package-lock.json"],"timeout":120}
```

Declare those inputs in `protected_paths`, include the named check under `checks`, and
set the phase's `check` to its name. Add all relevant acceptance scripts/dependencies
to the pinned input set. This example illustrates the interface; Node/npm execution
has not been exercised by the included Python fixture.

## Goose and Codex

The Goose Linux adapter uses a scoped stdio MCP and a transient loopback Gateway
proxy. Neither remains a management daemon. Configure an existing Goose executable
and trusted host-local credential loader; do not put credentials in Git:

```json
{"goose_executable":"/tools/goose","gateway_loader":"/existing/gateway-delegate/scripts/delegate.py"}
```

The current adapter expects `configuration(with_key=True)` from that explicitly
configured loader. Other provider integrations need their own validated adapter.

```sh
python -B -m harness_workbench run-goose TASK_ID --config /private/goose.json
# Optional: continue successful phases with the same task budget.
python -B -m harness_workbench run-goose TASK_ID --config /private/goose.json --all-stages
python -B -m harness_workbench status TASK_ID
```

Each native run has a 240-second deadline and 4096 maximum output tokens per call;
the task's shared request ledger is never reset on handoff. Upstream failures and
truncation stop further paid calls. No automatic paid retry occurs.

From an existing Codex chat, use `claim TASK_ID --harness codex`, read `context`,
write only owned files, run `check` and then `checkpoint`. Keep the returned lease
private. This uses the existing session and login; it does not spawn a Codex CLI.

## State and portability

- One canonical host database owns task identity, phase, source ownership and budget.
- Checked files, registry/skill versions and prior artifacts are supplied at handoff.
- `export TASK_ID --output CAPSULE` saves a stopped checkpoint. `restore --file CAPSULE`
  creates a **read-only archive**, so copying it cannot create a second spend authority.
- Live harnesses continue through the canonical host CLI, for example over SSH.
  Administrative relocation of the live database is not implemented.
- Native chats, raw reasoning, credentials, leases and SQLite state stay private.

## Verification and limits

```sh
python -B -m unittest discover -s tests -v
```

The v0.1.0 live pilot used four real Gateway requests for Goose implementation,
followed by this existing Codex chat reviewing the same task. Its immutable source
and evidence remain in Git history and `examples/benchmark-summary/`; those historical
measurements do not automatically validate later releases or actual model quantization.

Runloom coordinates trusted-host tools; it is not an OS sandbox. Hard request accounting
covers the scoped Gateway proxy, not opaque native Codex subscription calls. Requested
effort is recorded; provider-internal thinking enforcement and unknown costs remain unknown.
