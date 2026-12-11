---
type: Technology Guide
title: Kyverno の Policy as Code 設計
description: Kubernetes admission、image verification、policy report を安全に段階導入する知識。
resource: "https://kyverno.io/docs/introduction/"
tags: [kyverno, kubernetes, policy, admission, cosign]
generated: { by: codex/gpt-5, at: "2026-08-19T00:00:00+09:00" }
verified: { by: "process:official-document-cross-check", at: "2026-12-11T00:00:00+09:00" }
status: stable
stale_after: 2027-03-01
sources:
  - { id: kyverno-overview, resource: "https://kyverno.io/docs/policy-types/overview/", title: Policy types overview, author: "team:kyverno", last_modified: 2026-11-09 }
  - { id: kyverno-overview-1-19, resource: "https://release-1-19-0.kyverno.io/docs/policy-types/overview/", title: "Policy types overview (Kyverno 1.19 docs)", author: "team:kyverno" }
  - { id: kyverno-release-1-20, resource: "https://kyverno.io/blog/2026/11/12/announcing-kyverno-release-1.20/", title: "Announcing Kyverno 1.20!", author: "team:kyverno" }
  - { id: kyverno-migration, resource: "https://kyverno.io/docs/guides/migration-to-cel/", title: Migrating to CEL Policies, author: "team:kyverno" }
  - { id: kyverno-validate, resource: "https://release-1-18-0.kyverno.io/docs/policy-types/cluster-policy/validate/", title: Validate rules, author: "team:kyverno" }
  - { id: kyverno-reports, resource: "https://kyverno.io/docs/guides/reports/", title: Policy reports, author: "team:kyverno" }
  - { id: infrastructure-repo, resource: "https://gitlab.com/scalar-labs/ai-driven-devops/ai-devops-project-template/aidd-infrastructure", title: aidd-infrastructure }
---

# 対象実装

Terraform の Kyverno module が chart と ClusterPolicy 群を導入し、registry credential と Cosign 署名済み image の検証等を行う。CI の image inventory と Kyverno の許可 repository/identity を一致させる必要がある。

# 重要な非推奨情報

Kyverno v1.18（2026年4月）で CEL ベースの `policies.kyverno.io/v1` の ValidatingPolicy、MutatingPolicy、GeneratingPolicy、DeletingPolicy、ImageValidatingPolicy が stable になり、従来型は critical fix only となった。v1.19（2026年8月）で従来型は正式に deprecated となった（full support の最終 release）。[kyverno-overview-1-19] v1.20（2026-11-12）で CEL ベースの policy type が唯一の engine となり、従来型はどの controller でも CLI でも実行されなくなった。ただし CRD は削除されず、schema を固定し Helm の prune から保護したまま残る（既存 object は not ready と表示される）。従来型の新規作成と spec 更新は拒否され、CLI の `kyverno apply` / `kyverno test` も従来型 manifest を受け付けない。CRD の完全な削除は v1.21 に予定されている（release 日は未公表）。[kyverno-release-1-20]

- 対象は `kyverno.io/v1` の ClusterPolicy / Policy、`kyverno.io/v2` の CleanupPolicy（ClusterCleanupPolicy を含む）、従来の `kyverno.io` PolicyException。PolicyException は `policies.kyverno.io/v1` へ移る。[kyverno-overview-1-19][kyverno-release-1-20]
- v1.20.0 は 2026-11-12 に GA となった。[kyverno-release-1-20] kyverno.io の最新ドキュメントは従来型の記載を落とし、CEL ベースの 5 type とその namespaced variant だけを policy type として掲げる（旧 release の reference は version selector から辿る）。[kyverno-overview]
- v1.19 以降、従来型の作成・更新は admission warning を返し、`kyverno_deprecated_api_requests_total` metric（group/version/kind/field 別）で利用状況を追える。Kyverno CLI の `kyverno apply` / `kyverno test` も同じ警告を出し、`--warnings-as-errors` で CI を失敗させられる。[kyverno-migration] v1.20 では警告ではなく、作成・spec 更新の拒否と CLI の読み込み拒否になる。[kyverno-release-1-20]
- `kyverno_deprecated_api_requests_total` は作成・更新の要求だけを数えるため、cluster に残っている従来型 policy は `kyverno_legacy_policies_total` gauge（group/kind 別、移行か削除が終わると 0）で数え、`sum(kyverno_legacy_policies_total) > 0` を alert にする。従来型が残ったまま install/upgrade/restart すると、`kyverno-pre` init container が error を log し、admission controller の Deployment に `LegacyPolicyPresent` warning event が出る。[kyverno-migration]
- v1.20 の Helm chart は既定で upgrade gate を持ち、従来型 policy が残っていると install/upgrade を止めて一覧を出す。`upgrade.acknowledgeLegacyPoliciesNotEnforced=true` で先へ進めるが、移行も削除もしない（読み出し・export・削除はできるまま残り、downgrade も可能）。YAML manifest による install は止まらず、従来型は NotReady となり warning が出る。uninstall/reinstall で CRD を消すと保存済み object も消えるため、事前に退避する。[kyverno-release-1-20]
- `kyverno migrate` は保存済み object を現在の storage version に書き換えるだけで、policy logic を type 間で変換しない。v1.20 で `policies.kyverno.io` の storage version が `v1beta1` から `v1` に変わるため、upgrade 時に CEL 型の保存済み object へ `kyverno migrate`（例: `--resource validatingpolicies.policies.kyverno.io`）を実行する。[kyverno-release-1-20]移行は migration guide の field 対応表に従って行う。ClusterPolicy の `validate.podSecurity`、`validate.allowExistingViolations`、`validate.failureActionOverrides`、`mutate.patchStrategicMerge`、`validate.manifests` には直接の対応が無い（順に、control ごとの `validations`、PolicyException、PolicyException、`patchType: ApplyConfiguration` / `JSONPatch` へ置き換え、manifests 検証は非対応）。[kyverno-overview][kyverno-migration]
- v1.19 で CEL ベースの policy type は従来型と機能 parity に達した。PolicyReport / ClusterPolicyReport（`wgpolicyk8s.io/v1alpha2`）は継続される。[kyverno-overview-1-19] ただし v1.20 への upgrade 時に、従来型 policy の結果は report から削られ、従来型の結果だけを持つ report は削除される。処理待ちの従来型 UpdateRequest も処理されずに削除される。必要な report の履歴は upgrade 前に外部へ保存する。[kyverno-release-1-20]

対象リポジトリは現時点で `ClusterPolicy` を使用しているため、以下を早急に行う。

1. 利用 chart/Kyverno version と、従来型 CRD を削除する v1.21 の release 日を再確認（v1.20 は 2026-11-12 に GA 済みで、従来型を実行しない）。[kyverno-release-1-20]
2. policy inventory と対応する新 policy type を作成。CEL へ直接写せない rule（`podSecurity` 等）は設計し直す。
3. test cluster で evaluation/report/admission behavior を比較。既存の Kyverno CLI test はそのまま流用でき、Chainsaw test は policy type と status の assertion を書き換える。[kyverno-migration]
4. Audit で並行観測してから切替。CI では Kyverno CLI の `--warnings-as-errors` で従来型の新規追加を止める。
5. Terraform state/resource と CRD の移行順を定義し、`kyverno_legacy_policies_total` が 0 になったことを確認してから v1.20 へ上げる。Helm の upgrade gate を acknowledge flag で迂回しない。upgrade 手順に CEL 型の storage version 移行（`kyverno migrate`）を含める。[kyverno-release-1-20]

# Policy 設計

- validate: 必須 label、resource limit、Pod security、禁止 field 等を検証。CEL 型には ClusterPolicy の `podSecurity` rule に相当する一括指定が無く、Pod security の各 control を個別の `validations` として書く。[kyverno-migration]
- mutate: default を補完する。ただし入力が暗黙に変わるため、重要 security field は validate を優先。
- generate: namespace ごとの NetworkPolicy/RBAC 等を配布。ownership と同期/削除を設計。
- image verification: Cosign identity、issuer、attestation、repository を検証。

policy は小さく単一目的にし、対象 kind/namespace/user/service account と例外を明示する。

# Audit から Enforce

validate failure action は Audit なら resource を許可し report、Enforce なら admission を拒否する。[kyverno-validate] CEL ベースの ValidatingPolicy では同じ切替を `validationActions`（`Audit` / `Deny`、警告だけ返す `Warn`）で行う。[kyverno-reports][kyverno-migration]

1. Audit で既存違反と false positive を収集。
2. policy report を owner/severity/期限付き backlog に変換。
3. CI の `kyverno test` 等で新 manifest を事前検査。
4. namespace/workload 単位で Enforce。
5. rejection metric、Event、admission latency を監視。

# PolicyReport

PolicyReport は現在の resource に対する評価結果であり、過去の拒否履歴ではない。blocked admission の調査には Event、execution metric、audit log を併用する。[kyverno-reports]

- report の pass/fail/warn/error/skip を収集し、policy/namespace/owner で可視化する（reports controller の `--allowedResults` の既定はこの 5 種で、絞ると etcd 使用量を減らせる）。[kyverno-reports]
- background scan の権限と対象を確認する。
- report 消失を historical compliance の消失と理解し、必要なら外部保存する。

# Image verification

- tag でなく digest を検証対象にする。
- GitLab の OIDC issuer と許可 project/ref identity を明示する。
- CI verify と admission verify の policy を同一 source から管理する。
- private registry の credential scope、rotation、failure mode を検証する。
- registry/Sigstore endpoint 障害時の fail-open/fail-closed と availability impact を決める。

# Kyverno 自体の可用性

- admission controller replica、PDB、anti-affinity、resource、webhook timeout/failurePolicy を設計する。
- policy error が cluster-wide deploy outage になり得るため、canary namespace と rollback path を用意する。
- controller image/chart/CRD を固定し、Kubernetes upgrade 前に互換性を確認する。
- policy/exception 変更を protected MR と approval で管理し、break-glass に期限を付ける。

# 確認事項

- 対象実装は ClusterPolicy を使っている。Kyverno 1.20.0 は 2026-11-12 に GA となり、従来型を実行しない（CRD の削除は v1.21 の予定で、release 日は未公表）。1.19 が従来型を full support する最終系統であり、v1.20 以降へ上げる前に CEL ベースの policy type への移行を終える必要があるため、移行完了の期限と、それまで 1.19 系以前に留める判断を決める。minor version を飛ばして上げられるか、1.19 系以前の support 終了時期は、確認した公式ページに明記が無い。v1.21 の release 前に本書を再確認する（`stale_after` を 2027-03-01 に置いているのはそのため）。[kyverno-overview-1-19][kyverno-release-1-20]
- 従来型 CRD を削除する Kyverno v1.21 の release 日と削除対象の CRD、v1.21 へ上げる前に従来型 object の export・削除が必要かを確認する。[kyverno-release-1-20]
- v1.20 以降へ上げる際、Terraform の Kyverno module が Helm の upgrade gate（`upgrade.acknowledgeLegacyPoliciesNotEnforced`）をどう扱うか、従来型の結果が削られる前に PolicyReport の履歴を保存する必要があるかを確認する。[kyverno-release-1-20]
- 対象実装が利用する chart/Kyverno の version（対象実装の記述からは特定できない）と、`kyverno_deprecated_api_requests_total` による従来型の利用状況を確認する。
- PolicyReport / ClusterPolicyReport（`wgpolicyk8s.io/v1alpha2`）は Stable として継続されるが、Kyverno 1.15 以降は `openreports.io/v1alpha1` による report（alpha、controller の `--openreportsEnabled` で有効化）が代替として提供され、公式はこれを将来 `wgpolicyk8s` を deprecate して openreports.io に一本化する第一歩と位置付けている。report を読む dashboard・外部保存・CI の連携先が API group の切替に追従できるかを確認する。[kyverno-reports]
