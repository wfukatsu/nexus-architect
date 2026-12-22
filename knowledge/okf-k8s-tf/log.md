# 更新履歴

## 2026-08-19

- OKF v0.2 バンドルを新規作成。
- `aidd-infrastructure` の commit `ed2689dc47ade5b5ae5c0529ad39eaba403de279` を調査。
- `aidd-ci-templates` の commit `44139cad79c8d8255ef81b0109e5b10f119b1612` を調査。
- Terraform、Kubernetes、Helm、Kustomize、Argo CD、GitLab CI/CD、Docker、Cosign、Vault、External Secrets Operator、Prometheus/Grafana、Kyverno の公式資料を整理。


## 2026-09-28（自動）

- 出典ページのリダイレクトに合わせて `resource` を移転先 URL に更新（本文・出典 ID は変更なし）。
  - `delivery/argocd.md`: https://argo-cd.readthedocs.io/ → https://argo-cd.readthedocs.io/en/stable/
  - `foundation/kubernetes.md`: https://kubernetes.io/docs/ → https://kubernetes.io/docs/home/
  - `security/kyverno.md`: https://kyverno.io/docs/ → https://kyverno.io/docs/introduction/

## 2026-09-28

公開 upstream との照合（`/architect:revise-knowledge`）。対象実装の記述は変更していない。

- `security/kyverno.md`: 従来型 policy の非推奨スケジュールを公式の最新に更新（v1.19 = 2026年8月に正式 deprecated、v1.20 = 2026年11月見込みで removal。対象に Policy、CleanupPolicy、従来の PolicyException を追加）。v1.19 の admission warning、`kyverno_deprecated_api_requests_total`、CLI `--warnings-as-errors` を追記。確認事項を新設。`stale_after` は removal 前の再確認のため 2026-11-01。
- `foundation/kubernetes.md`: 出典 `k8s-security` の Cloud native security overview ページが削除され section index へリダイレクトされていたため、後継の Cloud Native Security and Kubernetes に差し替え、security の考え方を 4C の層から lifecycle phase（Develop / Distribute / Deploy / Runtime）に改訂。1.35 系と最新 1.37.1 の差、EOL 2027-02-28 を確認事項に追加。
- `delivery/docker-cosign.md`: Docker 27 の EOL と Cosign v3（新 bundle 形式・`--trusted-root`・`--use-signing-config` の既定化、v4 での旧機能削除予定）を確認事項に追加し、出典 `cosign-v3`（Sigstore Blog）を追加。改善候補の `docker:27` 固定をサポート中の系統への更新に改訂。
- `foundation/terraform.md`: 1.14.8 と最新 1.16.4 の差を確認事項に追加（設計指針は変更なし）。
- `architecture/technology-stack.md`: 固定 version と 2026-09-28 時点の最新 stable の差を確認事項の表として追加（固定値そのものは調査スナップショットの事実として維持）。`verified.by` は公開 release との照合を表す `process:official-document-cross-check` に変更。スナップショットの確認日は表のとおり 2026-08-19 のまま。

## 2026-10-09

公開 upstream との照合（`/architect:revise-knowledge`）。対象実装の記述は変更していない。

- `delivery/gitlab-cicd.md`: 出典 `gitlab-oidc`（ID token authentication）の更新に合わせ、認証の設計指針に 2 点を追記。(1) trust policy は path 系の claim だけに依存せず、対応していれば `project_id`・`namespace_id` を併用する（rename の影響を受けないため）。(2) merge request pipeline では `project_id`・`project_path`・`ref` が source project 側の値になり、job を実行する project は `job_project_id`・`job_project_path`（GitLab 18.4 以降）で識別する。出典 `gitlab-yaml`（CI/CD YAML syntax）の更新は、本書の設計指針（`rules`、`allow_failure`、`include`、resource group 等）に影響なし。
- `foundation/helm.md`: 変更なし（再確認のみ）。出典 `helm-use`（Using Helm、Helm 4.3.0 版）の更新後も、`helm get values`・`helm history`・`helm rollback` と revision の記述は本書の内容を支持する。

## 2026-11-01

公開 upstream との照合（`/architect:revise-knowledge`）。対象実装の記述は変更していない。

- `delivery/gitlab-cicd.md`: 出典 `gitlab-oidc`（ID token authentication）の更新に合わせ、merge request pipeline の認証指針に 1 点を追記。source code を持つ project を明示的に絞る claim として `source_project_id`・`source_project_path`（GitLab 19.5 以降）を挙げた。既存の `project_id`・`namespace_id` の併用と `job_project_id`・`job_project_path`（GitLab 18.4 以降）の記述は引き続き支持される。出典 `gitlab-components`（CI/CD components）と `gitlab-yaml`（CI/CD YAML syntax）の更新は、本書の設計指針（job 名衝突、version 固定、`allow_failure`、`include`、resource group 等）に影響なし。
- `delivery/docker-cosign.md`: 変更なし（再確認のみ）。出典 `docker-build`（Building best practices）の更新後も、multi-stage build、`.dockerignore`、信頼できる最小の base image、digest 固定と更新手段（Dependabot・Docker Scout）、同一 `RUN` での cleanup、non-root `USER` の記述は本書の設計指針を支持する。確認事項の最新 version を Docker Engine 29.9.2・Cosign 3.1.4（いずれも 2026-10-20 リリース）に更新。
- `architecture/design-build-checklist.md`: 変更なし（再確認のみ）。出典 `gitlab-components` の更新後も、他プロジェクトの component は `~latest` や Git 参照ではなく catalog の release か commit SHA に固定し、定期的に新しい release へ更新するという推奨は変わらず、CI template の固定と定期更新の項目を支持する。`verified` を追加し、`stale_after` を 2027-02-01 へ更新。
- `foundation/helm.md`: 変更なし（再確認のみ）。出典 5 ページ（Helm 4.3.1 版、2026-10-26 更新）を確認し、chart/release と values による環境差（`helm-intro`）、hook の失敗・削除 policy・TTL と release 非管理（`helm-hooks`）、`helm get values`・`helm history`・`helm rollback` と revision（`helm-use`）の記述はいずれも本書の内容を支持する。`helm history --show-rollback-revision` の追加は既存の指針と矛盾しない。
- `secrets/vault.md`: 変更なし（再確認のみ）。出典 `vault-policies`（Policies）の更新後も、path ベースで既定は拒否、root token は初期設定後に revoke、発行済み token の policy は変更できず revoke が必要、という記述は本書の内容を支持する（追加された list 値の照合方法（Vault 1.21.0 以降）、`deny_slash_in_templated_paths`、UI policy の事前設定は本書の指針と矛盾しない）。`vault-ha`・`vault-hardening`・`vault-k8s` の各指針も維持。
- `foundation/helm.md`（同日追記）: 確認事項を新設。Helm 4 の `helm upgrade` に `--atomic` が無く `--rollback-on-failure`・`--force-replace`・`--wait` strategy に置き換わっている点（Helm 4.3.1 版 CLI reference）と、対象実装の Terraform helm provider 2.17.0 の `atomic`・`force_update`・`wait` 属性が provider 3.x でどう対応するかを確認事項とした。出典 `helm-upgrade`（Helm Upgrade）を追加。設計指針の本文は変更なし。
- `secrets/vault.md`（同日追記）: 出典 `vault-audit`（Audit logging）を追加し、Production hardening の audit device の項に公式の根拠（2 つ以上の device を推奨、全 device に書き込めない要求は拒否される）を付けた。確認事項を新設し、対象実装の audit device の数と種類、blocked 時の運用、sensitive 値の HMAC 化の扱いを確認事項とした。
- `security/kyverno.md`（同日、`stale_after` 到来による再確認）: 設計指針は変更なし。出典 `kyverno-overview` の非推奨スケジュール（v1.19 = 正式 deprecated、v1.20 = 2026年11月見込みで removal）は変わらず、2026-11-01 時点の最新 stable は 1.19.2（2026-10-20）で v1.20 は未リリース。確認事項の version を更新し、v1.20 の release 後に再確認するため `stale_after` を 2026-12-01 とした。出典 `kyverno-reports` に追加された `openreports.io/v1alpha1`（alpha、将来 `wgpolicyk8s` を置き換える第一歩）を確認事項に追加。出典 `kyverno-validate` の Audit / Enforce の記述は本書を支持する。

## 2026-11-09（自動）

- 出典ページのリダイレクトに合わせて `resource` を移転先 URL に更新（本文・出典 ID は変更なし）。
  - `security/kyverno.md`: https://kyverno.io/docs/policy-types/cluster-policy/validate/ → https://release-1-18-0.kyverno.io/docs/policy-types/cluster-policy/validate/

## 2026-11-12

公開 upstream との照合（`/architect:revise-knowledge`、PR #121 の週次 refresh を受けて）。対象実装の記述は変更していない。

- `security/kyverno.md`: kyverno.io の最新ドキュメントが再構成され、出典 `kyverno-overview`（Policy types overview）から「Deprecated API Versions」「Deprecation Schedule for Legacy Types」の節が消え、CEL ベースの 5 type と namespaced variant だけを掲げる構成になった（従来型の reference は version selector 経由）。非推奨スケジュール（v1.18 stable / v1.19 deprecated / v1.20 removal）の根拠として、同じ内容を保持する 1.19 版 docs を出典 `kyverno-overview-1-19`（https://release-1-19-0.kyverno.io/docs/policy-types/overview/）として追加し、該当箇所の引用を付け替えた。移行手順の根拠として出典 `kyverno-migration`（Migrating to CEL Policies）を追加し、`kyverno_legacy_policies_total` gauge と alert、`kyverno-pre` の `LegacyPolicyPresent` event、`kyverno migrate` が policy logic を変換しない点、CEL に直接の対応が無い rule（`podSecurity`・`allowExistingViolations`・`failureActionOverrides`・`patchStrategicMerge`・`manifests`）、Chainsaw test の書き換えを「重要な非推奨情報」と移行手順に追記。出典 `kyverno-reports`（Policy reports）は CEL 型前提に書き直されており、`validationActions`（`Audit` / `Deny` / `Warn`）の切替と、report の結果種別に `warn` が加わった点（`--allowedResults` 既定 5 種）を反映。2026-11-12 時点の release 状況（最新 stable 1.19.2、v1.20.0 は rc.5 = 2026-11-11 で GA 未）を確認事項に反映。出典 `kyverno-validate` は 2026-11-09 の自動 refresh で kyverno.io 自身の redirect 先（1.18 版 docs）に移っており、Audit / Enforce の記述は引き続き本書を支持するため据え置き。本書の `resource`（Introduction）の変更は誤字修正のみ。`stale_after` は v1.20 GA 待ちのため 2026-12-01 のまま。
- `delivery/argocd.md`: 出典 `argocd-sync-waves`（Sync Phases and Waves）に追加された hook の注意点を「Ordering と Health」に反映。PreSync hook は同じ Application の Secret 等より先に適用されるため credential を Application 外か低い wave の hook Secret に置く、hook は毎回の sync で実行される、hook Job には `ttlSecondsAfterFinished` でなく `hook-delete-policy` を使う、Job の exit 0 だけで phase が成功になる・長い migration は operation timeout にかかる、prune は wave の逆順で進み失敗で下位 wave が止まる。出典 `argocd-security`（Security）に追加された `/swagger-ui`（設計上未認証）と `server.disable.swagger.ui` を「セキュリティ」に追記。出典 `argocd-auto-sync`（Automated Sync Policy）から、automated sync 有効時は rollback できない点と `syncPolicy.retry` を「復旧」「自動同期」に反映（旧記述「一時 rollback 後に auto-sync が再適用する」を、無効化して rollback し再有効化で再適用、に正した）。出典 `argocd-declarative`（Declarative Setup）に追加された `resource.selectors` は本書の指針に影響なし。
- `foundation/helm.md`: 出典 `helm-use`（Using Helm、Helm 4.3.1 版）に追加された uninstall の記述を反映。`helm.sh/resource-policy: keep` による resource の残置と `--cascade orphan` の意味を「CRD」に、uninstall 後は release record も消えるため rollback できない（`--keep-history` を除く）点を「Upgrade と rollback」に追記。`helm get values`・`helm history`・`helm rollback` の記述は引き続き本書を支持する。
- `delivery/gitlab-cicd.md`: 変更なし（再確認のみ）。出典 `gitlab-oidc`（ID token authentication）の `job_project_*`（18.4）・`source_project_*`（19.5）の claim 定義は本書の記述どおり。出典 `gitlab-yaml`（CI/CD YAML syntax）に追加された job keyword `description`（GitLab 19.6）と、出典 `gitlab-components`（CI/CD components）の微修正は本書の設計指針に影響なし。
- `architecture/design-build-checklist.md`: 変更なし（再確認のみ）。出典 `gitlab-components` の「他プロジェクトの component は commit SHA（推奨）か catalog の release に固定し、`~latest` を避ける」という推奨は変わらず、CI template の固定の項目を支持する。

## 2026-12-11

公開 upstream との照合（`/architect:revise-knowledge`、PR #232 の週次 refresh を受けて）。対象実装の記述は変更していない。

- `security/kyverno.md`（`stale_after` 2026-12-01 到来による再確認、v1.20 GA 後）: Kyverno 1.20.0 が 2026-11-12 に GA となった。公式の release 告知（出典 `kyverno-release-1-20` として追加）によると、v1.20 は従来型（`kyverno.io/v1` ClusterPolicy / Policy、CleanupPolicy / ClusterCleanupPolicy、従来の PolicyException）を controller でも CLI でも実行しなくなった。一方で CRD は削除せず、schema を固定し Helm prune から保護して残しており、完全な削除は v1.21 の予定である（release 日は未公表）。このため「v1.20 で removal」とした記述を「v1.20 で実行停止・作成/spec 更新の拒否、v1.21 で CRD 削除予定」に改めた。Helm の既定の upgrade gate と `upgrade.acknowledgeLegacyPoliciesNotEnforced`、YAML install 時の NotReady、`policies.kyverno.io` の storage version の `v1beta1` → `v1` 移行（`kyverno migrate`）、upgrade 時に従来型の結果が report から削られ処理待ちの UpdateRequest が削除される点を追記し、移行手順の再確認対象を v1.21 の release 日に置き換えた。確認事項は事実だけを更新し（移行期限と 1.19 系以前に留める判断は未決のまま）、v1.21 の CRD 削除と、Terraform module での upgrade gate の扱い・report 履歴の保存の確認を追加した。`stale_after` は v1.21 の release 前に再確認するため 2027-03-01 とした。
- `architecture/technology-stack.md`: 確認事項の 1 行だけを上記に合わせて訂正（「v1.20 で ClusterPolicy が removal」→「v1.20 で実行されなくなり、CRD は v1.21 で削除予定」）。本書は今回の再確認対象ではなく、`verified` と `stale_after` は動かしていない。
- `secrets/external-secrets.md`（`stale_after` 2026-11-19 到来による再確認）: 出典 `eso-api`（ExternalSecret API）と `eso-lifecycle`（Lifecycle ownership and deletion）の記述に合わせ、Refresh policy の 1 文を改訂。`CreatedOnce` は ExternalSecret object の再作成で再同期され、`creationPolicy`（`Orphan` を含む）は既存 target の上書きを防がないため、一度だけ生成して上書きさせない場合は target の `immutable: true` を組み合わせる、と明記した（旧記述は「`immutable: true` と ownership を検討する」）。Refresh policy の 3 種、許可されない `creationPolicy` / `deletionPolicy` の組合せ、Security の記述は引き続き出典に支持される。
- `delivery/argocd.md`: 変更なし（再確認のみ）。出典 `argocd-declarative`（Declarative Setup）の更新は、Bitbucket Cloud の SSH 接続先を bitbucket.org から ssh.bitbucket.org へ移す手順の注記、known_hosts 例への ssh.bitbucket.org と altssh.bitbucket.org:443 の追加、Azure Service Principal の ID キー表記の優先順位の注記で、本書の宣言的管理、AppProject による制限、Argo CD namespace への deploy を admin 相当として保護する指針はいずれも維持される。
- `delivery/gitlab-cicd.md`: 変更なし（再確認のみ）。出典 `gitlab-oidc` に追加された claim `target_audience` と `id_tokens:target_audience`・token exchange API（GitLab 19.7 GA）、出典 `gitlab-components` の spec section 256 KiB 上限（GitLab 19.7）、出典 `gitlab-yaml` の 19.5〜19.7 の追加（job `description` の表示、matrix value alias 等）は本書の設計指針（version 固定、job 名衝突、`allow_failure`、`include`、resource group、claim による絞り込み）に影響なし。
- `architecture/design-build-checklist.md`: 変更なし（再確認のみ）。出典 `gitlab-components`（CI/CD components）の更新は spec section の 256 KiB 上限（GitLab 19.7）の追加で、version 固定（commit SHA 推奨、`~latest` 回避）と定期更新の記述はそのまま支持される。
- `foundation/helm.md`: 変更なし（再確認のみ）。出典 6 ページの更新は docs の版表示が Helm 4.3.1 から 4.3.3 に変わっただけで、本文の分量と見出しは同じ。`--rollback-on-failure`・`--force-replace`・`--wait` strategy、`helm.sh/resource-policy: keep`、hook の削除 policy の記述は引き続き本書を支持する。確認事項の CLI reference の版表記を 4.3.3 に更新。
- `delivery/docker-cosign.md`: 変更なし（再確認のみ）。出典 `docker-build`（Building best practices）の更新後も設計指針は支持される。確認事項の最新 version を Docker Engine 29.10.1（2026-11-24）・Cosign 3.1.6（2026-11-25）に更新。
- `secrets/vault.md`: 変更なし（再確認のみ）。出典 `vault-policies`（Policies）に、明示的な `deny` は要求 path を大文字・小文字を区別せずに照合する、という記述が加わった。本書の deny-by-default と最小権限の指針に影響なし。
- `operations/observability.md`（`stale_after` 2026-11-19 到来による再確認）: 変更なし（再確認のみ）。出典 `prometheus-naming`（base unit と suffix）、`prometheus-rules`（`level:metric:operations`）、`prometheus-alerting`（symptom 中心の少数の alert）、`grafana-provisioning`（datasource と dashboard の file provisioning）、`loki-labels`（bounded/static な label、trace ID や order ID を label にしない）は、いずれも本書の記述を支持する。
- `foundation/kustomize.md`（`stale_after` 2026-11-19 到来による再確認）: 変更なし（再確認のみ）。出典 `kustomize-docs`（Declarative Management Using Kustomize）は 2026-11-12 以降変わっておらず、base と overlay の関係、`images` transformer、generator の記述を支持する。
- 再確認していない文書: `architecture/platform-architecture.md` と `architecture/supporting-stack.md` は `stale_after` 2026-11-19 を過ぎているが、出典が非公開の 2 リポジトリだけで、公開 upstream からは再確認できない。日付は動かさず、再確認待ちのまま残した。

リポジトリ所有者の指示による、出典が非公開のみの文書の再確認（同日、`/architect:revise-knowledge --doc` 相当）。所有者の権限で 2 リポジトリを読み取り専用で参照し、記述を 1 項目ずつ照合した。非公開リポジトリの内容は本バンドルに転記していない。

- `architecture/platform-architecture.md`（`stale_after` 2026-11-19 到来による再確認）: 変更なし（再確認のみ）。責任分界の 5 行（宣言の置き場と適用者）、適用フローの 6 段、test は直接適用・staging は GitOps という非対称性は、記録済みの snapshot と 2026-12-11 時点の両リポジトリの双方で成立している。`verified.at` を 2026-12-11、`stale_after` を 2027-03-11 に更新。
- `architecture/supporting-stack.md`（同上）: 変更なし（再確認のみ）。Kubernetes 周辺の 9 行とクラウドサービスの列挙は、いずれも現行のリポジトリに存在する。日付は同じく更新。
- 対象実装の階層は引き続き §4 の snapshot に対する記述である。snapshot 以降にリポジトリ側で増減した周辺コンポーネントは、本書の記述範囲を変えないため反映していない（snapshot の取り直しは別の判断）。
- `architecture/technology-stack.md`: 確認事項に 1 項目を追加（基準 snapshot 以降のリポジトリ更新と、snapshot を取り直すかどうかの判断）。本書は今回の再確認対象ではなく、`verified` と `stale_after` は動かしていない。

## 2026-12-16

公開 upstream との照合（`/architect:revise-knowledge`、PR #438 の週次 refresh を受けて）。対象実装の記述は変更していない。

- `delivery/gitlab-cicd.md`: 変更なし（再確認のみ）。出典 `gitlab-dind`（Docker-in-Docker）の更新は、`config.toml` の例の token を `TOKEN` から `"<runner_authentication_token>"` に改めただけで、privileged mode が container の security mechanism を弱めるという警告、image の version 固定、TLS の記述は維持されている。出典 `gitlab-yaml`（CI/CD YAML syntax）の更新は、255 文字を超える `workflow:name` の切り詰めの GA（GitLab 19.8）、job の `timeout` が runner の上限を超える場合は runner の上限が使われること、`timeout` が CI/CD variable に対応しないことの追記で、本書が触れていない機能であり設計指針に影響なし。
- `delivery/argocd.md`: 変更なし（再確認のみ）。PR #438 の後の収集で、出典 `argocd-declarative`（Declarative Setup）の更新を検出した。resource の除外を使う場面の説明 1 文の言い換えで、意味は変わらない。宣言的管理と AppProject による制限の記述は引き続き支持される。
- `architecture/technology-stack.md`: 確認事項の表の「最新 stable」を 2026-12-16 時点の公開 release に更新（`knowledge/okf-k8s-tf-upstream/REPORT.md`）。差の区分（major / minor）は変わらない。対象実装の記述、`verified`、`stale_after`（2026-12-28）は動かしていない。出典が非公開のため、再確認の完了はリポジトリ所有者の判断を待つ。

リポジトリ所有者の指示による、`architecture/technology-stack.md` の再確認（同日、`/architect:revise-knowledge --doc` 相当）。所有者の権限で 2 リポジトリを読み取り専用で参照し、本書の基準 snapshot と照合した。非公開リポジトリの内容は本バンドルに転記していない。

- `architecture/technology-stack.md`: 中核スタックの用途と Terraform、Provider、Docker、Cosign の version は snapshot と一致した。2 点を訂正。(1) Kubernetes の version はクラスターごとに異なることを明記した。(2) Kyverno の version を特定できないとする記述を削除した。具体的な version は非公開リポジトリの情報のため記載しない。`verified` を 2026-12-16（`process:repository-inspection`）に、`stale_after` を Kubernetes 1.35 の EOL に合わせて 2027-02-28 に更新。
- `foundation/kubernetes.md`、`security/kyverno.md`: 同じ 2 点の記述だけを訂正。両書は今回の再確認対象ではなく、`verified` と `stale_after` は動かしていない。

`stale_after` 2026-12-28 の到来に先立つ、公開 upstream との照合（同日、`/architect:revise-knowledge --doc` 相当）。対象実装の記述は変更していない。

- `foundation/kubernetes.md`: 設計指針は変更なし。出典 5 ページは前回の確認以降変わっておらず、controller による workload 管理（`k8s-workloads`）、RBAC・namespace の quota・ServiceAccount（`k8s-prod`）、lifecycle phase ごとの security（`k8s-security`）、component ごとの version skew と直近 3 minor（1.37、1.36、1.35）の保守（`k8s-version-skew`）の記述を支持する。確認事項の最新 stable を 1.37.4 に更新。`stale_after` は 1.35 の EOL に合わせて 2027-02-28。
- `foundation/terraform.md`: 設計指針は変更なし。出典 6 ページは前回の確認以降変わっておらず、remote backend と locking（`tf-state`、`tf-locking`）、lock file が Provider だけを記録すること（`tf-dependency-lock`）、浅い module tree（`tf-modules`）、version の固定と `sensitive` が state から値を除去しないこと（`tf-style`）の記述を支持する。確認事項の最新 stable を 1.17.3（minor 3 つ差）に更新し、確認する release notes に 1.17 を加えた。`stale_after` は 2027-03-16。

## 2026-12-23

PR #508 の週次 refresh で再確認対象になった 4 文書を、公開資料と照合した（`/architect:revise-knowledge --no-collect`）。対象実装の記述は変更していない。

- `architecture/design-build-checklist.md` は変更なし（再確認のみ）。`gitlab-components` に component の version が空になる条件と Catalog への公開方法が追記された。CI template の固定、定期更新、runner 分離の指針は引き続き有効。
- `delivery/gitlab-cicd.md` は変更なし（再確認のみ）。`gitlab-components` の更新と、`gitlab-yaml` の入力の既定値から別の入力を参照する条件や `spec:include` の変更は、version 固定、job 名の衝突回避、認証、Runner と DinD の指針に影響しない。
- `foundation/kubernetes.md` は `k8s-version-skew` の保守対象が 1.36〜1.38 に移ったため、1.35 の EOL と保守対象の一覧を分け、kubectl の互換範囲と段階的な upgrade を明記した。`stale_after` は 1.35 の EOL に合わせて 2027-02-28 に据え置いた。
- `secrets/external-secrets.md` は `eso-api`、`eso-lifecycle`、`eso-security` の更新を受け、既存 Secret の保護と再作成、削除時の所有者確認、metadata の管理、`GeneratorState` と Secret の権限を明記した。運用中の版での挙動と移行の要否は確認事項に残した。
