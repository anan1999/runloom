# Runloom architecture

```mermaid
flowchart TB
    U[User task] --> C[Workbench CLI and task state]
    C --> A[agentctl difficulty and role plan]
    S[skillctl pinned skill content] --> C
    A --> R[Versioned agent registry]
    R --> H[One selected native harness]
    H --> T[Scoped workbench tools]
    T --> V[Immutable external checks]
    V --> P[Stopped checkpoint and capsule]
    P --> N[Next harness claims same task]
    N --> C
```

`agentctl` owns planning and its role execution records; `skillctl` owns installation
and skill lock receipts. Workbench owns task IDs, source ownership, verification,
Gateway reservation history and portable checkpoints. Native sessions are opaque.
Do not dispatch both `agentctl run` and the native launcher for the same role; this
version uses agentctl planning/records with one workbench-controlled launcher.

Agent definitions are reused by role/version/hash. A session is not reused just
because it has the same role name. Switch at a verified stopped boundary; a new
harness receives the locked task context and files, not copied hidden reasoning.

Policy evolution is Git plus fixed-case comparison. A new role/skill version only
affects new tasks; a passing process exit alone is never task acceptance.
This initial version supplies a registry and locked role bindings, not an automatic
agent optimizer or a concurrent native-session pool.

`main` provides a project-neutral core. Profiles carry application-specific phases,
owned paths, skill sets and acceptance commands. Named argv checks allow a project to
use its existing build/test tools. `codex/quantization` supplies an optional domain layer;
it must not make the shared core depend on ML runtimes or device-specific paths.
