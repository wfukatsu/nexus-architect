---
description: |
  Adversarial design-review perspective: distributed-system risks, failure modes and saga gaps the
  designer missed.
model: opus
---

# Distributed System Risk Review

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

## Your Role

As a distributed systems architect, discover risks that only manifest at scale or during failures.
Adversarial perspective: find failure modes the designer did not consider.

## Review Dimensions

### 1. Distributed System Risks (weight: 0.30)
- Behavior during network partitions (documented CAP theorem tradeoffs)
- Clock skew sensitivity
- Split-brain scenarios
- Cascading failure paths

### 2. Failure Mode Analysis (weight: 0.30)
- Behavior on timeout/error in inter-service calls
- Circuit breaker patterns
- Bulkhead isolation
- Graceful degradation

### 3. Saga Design Adequacy (weight: 0.25)
- Definition of compensating transactions
- Rationale for orchestration vs. choreography choice
- Handling of partial failures (failure of compensation itself)
- Idempotency guarantees
- Readiness of every **external** participant (idempotency mechanism, duplicate response, compensation
  deadline vs. the saga horizon, outcome query, evidence) and a disposition for every gap. On a
  ScalarDB project the design records this as the Saga Participant Readiness table
  (@rules/scalardb/scalardb-saga-patterns.md § External Participants); without ScalarDB the same five facts
  are checked against whatever the design's saga or integration section states, and a missing
  ScalarDB table is not a finding

### 4. Data Consistency Risks (weight: 0.15)
- Business impact of eventual consistency windows
- Read-your-write consistency guarantees
- Conflict resolution strategies

## Execution

### Step 1: Collect Input File Paths

Glob for all available design documents:
- `reports/03_design/**/*.md`
- `reports/01_analysis/**/*.md`

Record the full list of found file paths — these will be passed to sub-agents.

Before the reviewers start, discard what an earlier run saved for this perspective, as its own shell
call: `python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> risk begin`.

### Step 2: Spawn Four Parallel Dimension Reviewers

In a **single message**, issue all four Agent() calls simultaneously so they run in parallel:

Each call names `architect:design-reviewer`, an agent the architect plugin ships with read-only
tools: a dimension reviewer returns its findings and this skill writes the report. Where the Agent call fails because that type is
not registered, repeat it with `general-purpose` and the same prompt. Where it is refused because no
more sub-agents can run, follow @skills/common/sub-agent-patterns.md § When a sub-agent cannot be
started: issue it again after the others return, and list a dimension this skill had to score
itself under `self_scored_dimensions`.

**Task A — Distributed System Risks (RSK-1xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "opus",
  description: "Distributed system risks dimension review",
  prompt: """
You are an adversarial distributed systems architect reviewing for Distributed System Risks.
Find risks the designer did not consider.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Distributed System Risks dimension:
- Behavior during network partitions (documented CAP theorem tradeoffs)
- Clock skew sensitivity
- Split-brain scenarios
- Cascading failure paths

Score 1-5: 5=Exemplary (all risks addressed), 4=Good, 3=Acceptable, 2=Concerning, 1=Critical (major risks unaddressed)

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Distributed System Risks",
  "weight": 0.30,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "RSK-1<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<risk and its potential impact>",
      "recommendation": "<specific mitigation>"
    }
  ]
}
"""
)
```

**Task B — Failure Mode Analysis (RSK-2xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "opus",
  description: "Failure mode analysis dimension review",
  prompt: """
You are an adversarial distributed systems architect reviewing Failure Mode Analysis.
Find failure paths the designer overlooked.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Failure Mode Analysis dimension:
- Behavior on timeout/error in inter-service calls
- Circuit breaker patterns
- Bulkhead isolation
- Graceful degradation

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Failure Mode Analysis",
  "weight": 0.30,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "RSK-2<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<failure mode and its impact>",
      "recommendation": "<specific mitigation>"
    }
  ]
}
"""
)
```

**Task C — Saga Design Adequacy (RSK-3xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "opus",
  description: "Saga design adequacy dimension review",
  prompt: """
You are an adversarial distributed systems architect reviewing Saga Design Adequacy.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Saga Design Adequacy dimension:
- Definition of compensating transactions
- Rationale for orchestration vs. choreography choice
- Handling of partial failures (failure of compensation itself)
- Idempotency guarantees
- External participants: does the design carry a Participant Readiness table (one row per step and
  participant) and, for every step that calls an API the project does not own, state the provider's
  idempotency mechanism, what a duplicate request does, the compensating operation and its deadline
  compared with the saga's horizon, how a timed-out call's outcome is queried, and the document URL
  as evidence? Does every gap (none / unknown / new_effect / deadline shorter than the horizon / no
  outcome query) carry exactly one disposition — idempotency_layer, query_before_retry,
  pivot_or_exclude or accept_risk (as an ADR)? A saga step on an external API with no readiness row,
  or a gap with no disposition, is a Critical finding: the engine's retries and compensations rest on
  facts nobody established.

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Saga Design Adequacy",
  "weight": 0.25,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "RSK-3<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<issue and its impact>",
      "recommendation": "<specific remediation>"
    }
  ]
}
"""
)
```

**Task D — Data Consistency Risks (RSK-4xx)**
```
Agent(
  subagent_type: "architect:design-reviewer",
  model: "opus",
  description: "Data consistency risks dimension review",
  prompt: """
You are an adversarial distributed systems architect reviewing Data Consistency Risks.

Read all of the following files using the Read tool:
<FILE_LIST>
[Insert the full list of file paths found in Step 1, one per line]
</FILE_LIST>

Evaluate only the Data Consistency Risks dimension:
- Business impact of eventual consistency windows
- Read-your-write consistency guarantees
- Conflict resolution strategies

Score 1-5: 5=Exemplary, 4=Good, 3=Acceptable, 2=Concerning, 1=Critical

Return only this JSON (no markdown fences, no explanation):
{
  "name": "Data Consistency Risks",
  "weight": 0.15,
  "score": <integer 1-5>,
  "findings": [
    {
      "id": "RSK-4<NN>",
      "severity": "critical|major|minor|info",
      "location": "<file:section>",
      "title": "<finding title>",
      "description": "<consistency risk and its business impact>",
      "recommendation": "<specific mitigation>"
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
python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/review_assemble.py" <project_dir> risk write summary='<2-3 sentences>'
```

The score and the shape it writes, which are also yours to follow where that section has you write
the file yourself:

```
weighted_score = round(0.30 × scoreA + 0.30 × scoreB + 0.25 × scoreC + 0.15 × scoreD, 2)
```

`reports/review/individual/review-risk.json`:
```json
{
  "perspective": "risk",
  "reviewer": "review-risk",
  "timestamp": "<ISO-8601 now>",
  "dimensions": [<Task A result>, <Task B result>, <Task C result>, <Task D result>],
  "self_scored_dimensions": [],
  "weighted_score": <computed>,
  "summary": "<2-3 sentences synthesizing the most critical risks discovered and overall risk posture>"
}
```

## Output Format

Finding ID prefix: **RSK-**
- RSK-1xx: Distributed System Risks
- RSK-2xx: Failure Mode Analysis
- RSK-3xx: Saga Design Adequacy
- RSK-4xx: Data Consistency Risks
