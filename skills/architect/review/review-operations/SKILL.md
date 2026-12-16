---
description: |
  Design-review perspective on operational readiness: monitoring, disaster recovery, security
  posture and deployment safety.
model: sonnet
---

# Operational Readiness Review

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Review Dimensions

### 1. Monitoring and Observability (weight: 0.30)
- SLI/SLO definitions, distributed tracing, alert thresholds, health checks

### 2. Disaster Recovery (weight: 0.30)
- RTO/RPO definitions, backup strategy, failover design, recovery procedures

### 3. Security Posture (weight: 0.20)
- Authentication and authorization design, secret management, network isolation, audit logging

### 4. Deployment Safety (weight: 0.20)
- Deployment strategy (blue-green/canary), rollback procedures, DB migration safety

## Execution

### Step 1: Collect Input File Paths

Glob for all available design documents:
- `reports/03_design/**/*.md`
- `reports/01_analysis/**/*.md`

Record the full list of found file paths — these will be passed to sub-agents.

### Step 1b: Separate What Was Not Designed From What Was Designed Badly

Each dimension reviews a design that a skill outside the automated pipeline writes
(`/architect:pipeline` is core-only):

| Dimension | Its design document | Written by |
|-----------|--------------------|------------|
| Monitoring and Observability | `reports/08_infrastructure/observability-design.md` | `/architect:design-observability` |
| Disaster Recovery | `reports/08_infrastructure/disaster-recovery-design.md` | `/architect:design-disaster-recovery` |
| Security Posture | `reports/08_infrastructure/security-design.md` | `/architect:design-security` |
| Deployment Safety | `reports/08_infrastructure/infrastructure-architecture.md`, `deployment-guide.md` | `/architect:design-infrastructure` |

Add the documents that exist to the file list. For a dimension whose document does not exist,
the skill that writes it has not run: that is a design not yet done, and scoring it as a design
done badly fails the quality gate on work the run was never asked to do (#366). For such a
dimension:

- its Task still runs over the documents that do exist, and says so in its prompt: an operational
  defect in what was designed — a timeout with no basis, a recovery path that cannot work, a secret
  in a diagram — is a finding; the absence of the document, and of the content only it would hold
  (the SLO table, the backup procedure, the rotation policy, the rollout steps), is not;
- its result carries `"not_designed": true` and its score is left out of the weighted score, the
  weights of the designed dimensions scaled to sum to 1; with none designed, `weighted_score` is
  `null`;
- `missing_inputs` gets one entry: `{"dimension": …, "artifact": …, "skill": …, "command": …}`.

`review-synthesizer` turns `missing_inputs` into the "not designed in this run" list and holds the
verdict at `CONDITIONAL_PASS` at most while it is not empty.

Before the reviewers start, discard what an earlier run saved for this perspective, as its own shell
call: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> operations begin`.

### Step 2: Spawn Four Parallel Dimension Reviewers

In a **single message**, issue all four Agent() calls simultaneously so they run in parallel:

Each call names `architect:design-reviewer`, an agent the architect plugin ships with read-only
tools: a dimension reviewer returns its findings and this skill writes the report. Where the Agent call fails because that type is
not registered, repeat it with `general-purpose` and the same prompt. Where it is refused because no
more sub-agents can run, follow @skills/common/sub-agent-patterns.md § When a sub-agent cannot be
started: issue it again after the others return, and list a dimension this skill had to score
itself under `self_scored_dimensions`.

**Task A — Monitoring and Observability (OPS-1xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Monitoring and observability dimension review",
  prompt: """
You are an SRE reviewing design documents for Monitoring and Observability readiness.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Monitoring and Observability dimension:
- SLI/SLO definitions present and measurable
- Distributed tracing design (span propagation, sampling strategy)
- Alert thresholds defined with runbook references
- Health check endpoints for all services

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Monitoring and Observability",
  "weight": 0.30,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "OPS-1<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<issue and its operational impact>",
      "recommendation": "<specific remediation>"
    }
  ]
}
"""
)
```

**Task B — Disaster Recovery (OPS-2xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Disaster recovery dimension review",
  prompt: """
You are an SRE reviewing design documents for Disaster Recovery readiness.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Disaster Recovery dimension:
- RTO/RPO targets defined and achievable with the proposed design
- Backup strategy (frequency, retention, tested restoration)
- Failover design (automatic vs. manual, detection time)
- Recovery procedures documented with ownership

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Disaster Recovery",
  "weight": 0.30,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "OPS-2<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<issue and its recovery impact>",
      "recommendation": "<specific remediation>"
    }
  ]
}
"""
)
```

**Task C — Security Posture (OPS-3xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Security posture dimension review",
  prompt: """
You are a security engineer reviewing design documents for Security Posture.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Security Posture dimension:
- Authentication and authorization design (least privilege, RBAC/ABAC)
- Secret management (no hardcoded credentials, rotation strategy)
- Network isolation (segmentation, mTLS between services)
- Audit logging (who did what, when, tamper-evident)

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Security Posture",
  "weight": 0.20,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "OPS-3<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<security issue and its risk>",
      "recommendation": "<specific remediation>"
    }
  ]
}
"""
)
```

**Task D — Deployment Safety (OPS-4xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "sonnet",
  description: "Deployment safety dimension review",
  prompt: """
You are an SRE reviewing design documents for Deployment Safety.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Deployment Safety dimension:
- Deployment strategy (blue-green/canary defined with traffic shift plan)
- Rollback procedures (automated triggers, estimated time)
- DB migration safety (backward-compatible migrations, no locking operations)
- Feature flags for gradual rollout

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Deployment Safety",
  "weight": 0.20,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "OPS-4<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<deployment risk and its impact>",
      "recommendation": "<specific remediation>"
    }
  ]
}
"""
)
```

### Step 3: Merge and Write Output

After all four Tasks complete, write the report with the assembler. It copies the findings as the
reviewers worded them and computes the score; do not write them out again
(@skills/common/sub-agent-patterns.md § Writing a Review From Its Reviewers' Results: the fields,
and what to do for a dimension it names as missing):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> operations write not_designed='<dimension of Step 1b>' summary='<2-3 sentences>'
```

`not_designed=` is repeated for each dimension of Step 1b without a design, and left out when every
one was designed: the assembler flags the dimension, leaves its score out and writes its
`missing_inputs` entry.

The score and the shape it writes, which are also yours to follow where that section has you write
the file yourself:

```
weighted_score = round(0.30 × scoreA + 0.30 × scoreB + 0.20 × scoreC + 0.20 × scoreD, 2)
```

Over the designed dimensions only (Step 1b): drop each `not_designed` term and divide by the sum of
the weights that remain.

`reports/review/individual/review-operations.json`:
```json
{
  "perspective": "operations",
  "reviewer": "review-operations",
  "timestamp": "<ISO-8601 now>",
  "dimensions": [<Task A result>, <Task B result>, <Task C result>, <Task D result>],
  "self_scored_dimensions": [],
  "weighted_score": <computed, or null when no dimension was designed>,
  "missing_inputs": [<one entry per dimension not designed, Step 1b; [] when all were>],
  "summary": "<2-3 sentences synthesizing operational readiness gaps and overall verdict>"
}
```

## Output Format

Finding ID prefix: **OPS-**
- OPS-1xx: Monitoring and Observability
- OPS-2xx: Disaster Recovery
- OPS-3xx: Security Posture
- OPS-4xx: Deployment Safety
