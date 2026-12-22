---
type: Technology Guide
title: External Secrets Operator の設計・運用
description: Vault の secret を Kubernetes Secret に同期する際の store、lifecycle、権限、rotation の知識。
resource: "https://external-secrets.io/latest/"
tags: [external-secrets, vault, kubernetes, secrets]
generated: { by: codex/gpt-5, at: "2026-08-19T00:00:00+09:00" }
verified: { by: "process:official-document-cross-check", at: "2026-12-23T00:00:00+09:00" }
status: stable
stale_after: 2027-03-23
sources:
  - { id: eso-api, resource: "https://external-secrets.io/latest/api/externalsecret/", title: ExternalSecret API, author: "team:external-secrets" }
  - { id: eso-lifecycle, resource: "https://external-secrets.io/latest/guides/ownership-deletion-policy/", title: Lifecycle ownership and deletion, author: "team:external-secrets" }
  - { id: eso-security, resource: "https://external-secrets.io/latest/guides/security-best-practices/", title: Security best practices, author: "team:external-secrets" }
  - { id: infrastructure-repo, resource: "https://gitlab.com/scalar-labs/ai-driven-devops/ai-devops-project-template/aidd-infrastructure", title: aidd-infrastructure }
---

# 対象実装

External Secrets Operator（ESO）が Vault の値を Kubernetes Secret として同期する。Terraform module で operator、Vault auth、Store、policy を構成し、アプリ側は ExternalSecret を宣言する。

# リソースモデル

- `SecretStore`: namespace-scoped。アプリ/tenant 境界では原則こちらを優先する。
- `ClusterSecretStore`: cluster-wide。共有する場合は namespace 制限と controller class、RBAC を設計する。
- `ExternalSecret`: 取得 key、変換、target Secret、refresh/lifecycle を宣言する。[eso-api]

# Refresh policy

- `Periodic`: 既定。`refreshInterval` ごと、または spec 変更時に同期する。
- `OnChange`: ExternalSecret の metadata/spec 変更時だけ同期する。
- `CreatedOnce`: ExternalSecret object ごとに初回同期する。ただし object の再作成で再同期され得る。[eso-api]

アプリが初回 secret を DB 等へ永続化し、その後 Vault 値を変えてはいけない場合は、`CreatedOnce` に target の `immutable: true` を組み合わせる。`CreatedOnce` は ExternalSecret object の再作成で再同期され、`creationPolicy`（`Orphan` を含む）は既存 target の上書きを防がないため、上書きを防げるのは `immutable: true` だけである。[eso-api]

`immutable: true` が守るのは、すでに存在する target の内容である。[eso-lifecycle]

- target が存在する間、ESO は template を適用しない。data に加えて、ExternalSecret 側で変更した labels、annotations、finalizers も target に届かない。ESO 自身の管理用 label/annotation と owner reference は、この場合も更新される。
- target が無いときの作成・再作成は `creationPolicy` と `refreshPolicy` で決まり、`immutable` では止まらない。Password のような stateless generator を source にしている場合、作り直された target は別の値になり得る。

# Lifecycle

`creationPolicy`、`deletionPolicy`、`refreshPolicy` の組合せで target Secret の生成、更新、削除が変わる。[eso-lifecycle]

- GitOps prune/recreate が ExternalSecret status をリセットする影響を確認する。
- `Orphan` は削除時に Secret を残すが、再作成時の上書きを防ぐものではない。
- source secret 削除時に target を削除するか保持するかを、availability と revocation の要件で決める。
- ESO が管理する key の手動変更は、次の同期で上書きされ得る。`Orphan` では target の変更だけでは再同期されず、`Periodic` の同期時刻や `OnChange` での ExternalSecret 更新時に再同期される。[eso-lifecycle]
- `deletionPolicy: Delete` が働くのは `creationPolicy: Owner` のときだけである。ESO は削除前に、target が現在の ExternalSecret を指す controller ownerReference を持つことを確認し、通らない target は削除しない。照合は API group、kind、name で行うため、同名で作り直した ExternalSecret も自分の target を削除できる。[eso-lifecycle]

## Field ownership

ESO は target への書込みで ExternalSecret ごとの Kubernetes field manager を宣言し、次の同期で、前回その ExternalSecret が設定した labels/annotations を `managedFields` から判別する。[eso-lifecycle]

- template の適用時には、template（無ければ ExternalSecret 自身）から削除した label/annotation を target からも外す。他の controller や別の ExternalSecret が所有する key には触れない。
- name が 27 文字を超える ExternalSecret の Secret と `spec.target.manifest` の target では、以前の version はこの削除を行わず、外した key が target に残っていた。
- `spec.target.manifest` で core の `v1` `Secret` を指定する書き方は、admission webhook と controller の両方で拒否される。Secret は既定の target 経路で作る。

# Security

- operator の Vault policy は必要 path の read/list のみにする。
- namespace ごとに Vault role、ServiceAccount、Store を分離し、cross-namespace 参照を抑止する。
- ESO controller は多くの Secret を読める高権限 workload として、node、RBAC、NetworkPolicy、image、audit を保護する。[eso-security]
- `GeneratorState` は controller だけが書く管理者用リソースとして扱う。`create`/`update`/`patch` を持つ主体は cleanup に使う manifest を選べるため、その namespace の Secret を読めるのと同等になり、`update`/`patch`/`delete` は workload が使用中の credential を失効させ得る。これらの verb を利用者や workload に与えない。chart の `generatorStatePolicy`（既定は無効）は作成と spec の変更を controller に限定するが、これらの verb を配ってよいことにはならない。[eso-security]
- ESO で同期する Secret について、workload や他の ServiceAccount に不要な書込み・削除権限を外す。Secret の metadata を変更できる権限は、ownerReference を設定して削除させられるため、削除権限と同等に扱う。[eso-security]
- template function や `dataFrom` で意図せず広範囲の値を Kubernetes Secret に複製しない。
- Kubernetes Secret は最終的に etcd と Pod/node に現れるため、Vault を使うだけで露出が消えるわけではない。

# Rotation

1. Vault の source を更新。
2. ESO Ready condition と refresh time を確認。
3. target Secret の resource version/hash を確認。
4. アプリが volume/env の変更を再読込できるか確認。
5. 必要なら controlled rollout。
6. 古い credential を grace period 後に revoke。

監視対象は reconcile error、provider latency/auth failure、SecretSynced condition、長時間 refresh されない ExternalSecret である。

# 確認事項

- 対象実装が運用する ESO の version と upgrade の計画を確認する。2026-12-23 時点の最新 stable は 3.0.0（2026-12-18）。本書の Lifecycle、Field ownership、Security の記述は `latest` の公式文書に基づくため、運用中の version で同じ挙動になるかを、その version の文書と release notes で確かめる。
- core の `v1` `Secret` を `spec.target.manifest` で指定している ExternalSecret があるか、移行が必要かを確認する。初回値を失えない credential の Secret に影響しない移行手順を、公式の移行手順に照らして決める。
- `refreshPolicy: CreatedOnce` や `creationPolicy: Orphan` を使う ExternalSecret があるか、GitOps の prune/recreate の対象になるか、`immutable: true` を併用しているかを確認する。
- generator を使っているか、`generatorstates` への書込み verb を誰が持つか、`generatorStatePolicy` を有効にするか、同期対象の Secret に対する workload 側の書込み・metadata 変更権限をどうするかを決める。
