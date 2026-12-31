---
description: |
  Design the logical infrastructure: Kubernetes, Terraform, networking and per-environment
  configuration. For a concrete multi-cloud setup, infra:design follows.
model: opus
---

# Infrastructure Design

Shared files: a path written `@rules/…`, `@skills/…`, `@templates/…` or `@docs/…` is relative to the
plugin root, `${CLAUDE_PLUGIN_ROOT}` — not to the project being worked on. Read it from there.

Apply @rules/design/cross-artifact-consistency.md and @rules/reports/decision-lifecycle.md.
Apply @rules/design/operational-completeness.md. Compare first deployment with updates.
Show approvals, connection measurements, isolated load tests and recovery drills in dependency
order. Separate a planned result from a measurement tied to the deployment target.

## Desired Outcome

Design a production-grade infrastructure configuration:
- Kubernetes cluster configuration (node pools, resource quotas, namespace strategy)
- Container orchestration (deployment strategy, HPA, PDB)
- Network design (mTLS, NetworkPolicy, Ingress/Gateway)
- IaC configuration (Terraform modules, state management)
- Multi-environment strategy (dev/staging/prod, Kustomize overlays)
- When using ScalarDB Cluster: Helm chart configuration, Coordinator placement

## Platform Versions

Where the design names a version — Kubernetes, the Helm chart, ScalarDB Cluster, a managed database
engine — look it up rather than recalling it, and choose a **stable, non-EOL** release per
@rules/delivery/dependency-versions.md (`endoflife.date` for support windows, the chart/registry APIs for what
is published). State the version *and* its support horizon in the design, so
`/architect:generate-infra-code` pins the same set and the reader knows when it expires.

Trace each rollout and recovery prerequisite to its producing stage. Bind the candidate
used in rehearsal to the artifact accepted for rollout. Keep pending measurements visible.
Use the stages declaration in @docs/local-audit.md for machine checks.

## Prerequisites

| File | Required/Recommended | Source |
|------|---------------------|--------|
| reports/03_design/target-architecture.md | Required | /architect:design-microservices |
| Engineering standards | Optional | the conventions and the software stack in force (`python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/engineering_standards.py" <project_dir> list`): `required` entries bind, `allowed` ones are the choices, anything better is advice, not a deviation — @rules/delivery/engineering-standards.md |

## Progress Registry

Before the first step, record `design-infrastructure` in the project's `work/pipeline-progress.json` as
`in_progress` (`plugin: architect`, `started_at`); at the end, `completed` (or `failed`) with
`outputs` and a one-line `summary` (@skills/common/progress-registry.md § The `in_progress`
Contract). The status dashboard, the token-usage ledger and the audit log read nothing else: a
phase that skips the first write has its spend recorded as `_unassigned` and never shows as
running. A project without the registry (`/architect:init-output` never ran) gets none from this
skill; the hooks are inert there.

## Output

Output language and frontmatter: @rules/reports/output-conventions.md.

| File | Content |
|------|---------|
| `reports/08_infrastructure/infrastructure-architecture.md` | Overall infrastructure design |
| `reports/08_infrastructure/deployment-guide.md` | Deployment procedures |

When `reports/03_design/scalardb-analytics-design.md` exists, the infrastructure includes what it
names — the ScalarDB Analytics server (one instance: it has no clustering feature, so plan a restart,
not a failover), its metadata database with backups, the Apache Spark cluster, and the network path from
Spark to each registered data source, which for a ScalarDB data source goes to the backing databases
directly, not through ScalarDB Cluster. An icon on the diagram without these is incomplete.

A system configuration diagram that shows a Scalar product — ScalarDB Cluster, ScalarDB Saga,
ScalarDB Analytics, ScalarDL Ledger / Auditor, Scalar Envoy, Scalar Manager — draws it with the
product's icon, in the style of the cloud the diagram depicts: @rules/reports/scalar-product-icons.md.

## Related Skills

| Skill | Relationship |
|-------|-------------|
| /architect:design-microservices | Input source |
| /design-security | Related |
| /generate-infra-code | Output consumer |
