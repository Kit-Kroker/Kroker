# Identity — a stand-in spec for the permissions check

A table above the heading is not the matrix:

| Permission | What it allows | Owner |
|---|---|---|
| `not.in.matrix` | a decoy above the heading | ● |

### Permission matrix

- **FR-ID-030** Every API operation MUST declare exactly one required
  permission; the server MUST check it against the caller's role.

Legend: ● allowed · ○ allowed with the noted limit · — refused. "Own" = the
caller's own object.

| Permission | What it allows | Owner | Tech lead | Product owner | Developer | Designer | QA | Viewer |
|---|---|---|---|---|---|---|---|---|
| `project.read` | see the project | ● | ● | ● | ● | ● | ● | ● |
| `company.update` | company name and company-level settings | ● company Owner | — | — | — | — | — | — |
| `work.cancel` | cancel a run | ● | ● | ○ own | ○ own | ○ own | ○ own | — |
| `work.pull` | pull a task to local, push back, release | ● | ● | — | ● | — | — | — |
| `member.manage` | invite, change role, remove | ● | ○ not Owner | — | — | — | — | — |
| `audit.read` | read the audit log | ● | ○ own project | — | — | — | — | — |
| `brain.write` | edit documents in spaces open to people | ● | ● | ● | ● | ● | ● | — |
| `brain.revert` | revert an edit (unprotected spaces) | ● | ○ unprotected | ○ unprotected | ○ unprotected | ○ unprotected | ○ unprotected | — |
| `agent.edit` / `agent.measure` / `agent.publish` | same split as pipelines | ● / ● / ● | ● / ● / ● | — | ● / ● / — | — | — | — |
| `agentsession.create` | connect an agent for me / for the project | ● / ● | ● / ● | ● / — | ● / — | ● / — | ● / — | — |

- **FR-ID-035** Reads MUST still respect chat visibility.

### Sessions

A table under a later heading is not the matrix either:

| Permission | What it allows | Owner |
|---|---|---|
| `not.in.matrix` | a decoy below the matrix | ● |
