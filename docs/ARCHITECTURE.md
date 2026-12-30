# Architecture

How the repository is built now. The planned system is in [the design document](design/2026-12-31-production-rag-design.md).

## Current state

No application code yet.

```
README.md       project entry point
TASK.md         task backlog
CLAUDE.md       rules for AI coding agents
LICENSE         Apache 2.0
.env.example    names of the required keys
docs/           design, architecture and work log
```

Local only, ignored by Git: `.env` (keys) and `data/` (downloaded documents, once they exist).
