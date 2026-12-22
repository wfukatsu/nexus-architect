---
type: Technology Guide
title: Kubernetes の設計・構築・運用
description: managed Kubernetes 上で安全で可用性のあるワークロードと共通基盤を設計する知識。
resource: "https://kubernetes.io/docs/home/"
tags: [kubernetes, workloads, networking, security, operations]
generated: { by: codex/gpt-5, at: "2026-08-19T00:00:00+09:00" }
verified: { by: "process:official-document-cross-check", at: "2026-12-23T00:00:00+09:00" }
status: stable
stale_after: 2027-02-28
sources:
  - { id: k8s-workloads, resource: "https://kubernetes.io/docs/concepts/workloads/", title: Workloads, author: "team:kubernetes" }
  - { id: k8s-prod, resource: "https://kubernetes.io/docs/setup/production-environment/", title: Production environment, author: "team:kubernetes" }
  - { id: k8s-security, resource: "https://kubernetes.io/docs/concepts/security/cloud-native-security/", title: Cloud Native Security and Kubernetes, author: "team:kubernetes" }
  - { id: k8s-version-skew, resource: "https://kubernetes.io/releases/version-skew-policy/", title: Version skew policy, author: "team:kubernetes" }
  - { id: infrastructure-repo, resource: "https://gitlab.com/scalar-labs/ai-driven-devops/ai-devops-project-template/aidd-infrastructure", title: aidd-infrastructure }
---

# 対象実装

- EKS、AKS、GKE の managed control plane を Terraform で作成する。
- Kubernetes 共通コンポーネントは主に Terraform `helm_release`、staging アプリは Argo CD、test は `kubectl apply` で管理する。
- Kubernetes 1.35 系に合わせた kubectl を CI で利用する。

# Workload 設計

Pod を直接運用せず、Deployment、StatefulSet、DaemonSet、Job 等の controller を利用して desired state を維持する。[k8s-workloads]

- stateless service は複数 replica、readiness/liveness/startup probe、requests/limits を定義する。
- PDB は voluntary disruption に対する可用性を表す。replica 数、rollout strategy、node upgrade と整合させる。
- topology spread/anti-affinity で zone/node failure domain に分散する。
- stateful workload は storage class、backup、restore、volume expansion、zone constraint を設計する。
- Job は retry、deadline、idempotency、cleanup を明示する。

# Namespace と権限境界

- namespace は環境、チーム、ワークロードの信頼境界として使い、命名、quota、limit、default deny policy をセットで提供する。
- 人と workload の権限を分離し、ServiceAccount ごとに RBAC とクラウド workload identity を割り当てる。
- `cluster-admin`、wildcard verb/resource、default ServiceAccount token の使用を避ける。
- namespace-scoped RBAC と cloud IAM の両方が必要な操作では、片側だけ広くしない。

# Network と公開

- Service は安定した service discovery を、Gateway API/Kong は north-south routing を担当する。
- ingress/egress は default deny から必要通信を許可する NetworkPolicy を設計する。
- TLS の終端位置、再暗号化、certificate ownership、DNS ownership を明示する。
- control plane endpoint、node、DB、Vault、observability endpoint の到達元を制限する。

# Configuration と Secret

- ConfigMap は非機密設定、Secret は機密値の参照に使う。ただし Secret の base64 は暗号化ではない。
- Git に平文 Secret を置かず、Vault と [External Secrets Operator](/secrets/external-secrets.md) で同期する。
- secret rotation 時に Pod が volume/env を再読込する挙動を確認し、必要なら rollout automation を設ける。
- CRD と Custom Resource の lifecycle owner、upgrade ordering、backup 対象を明記する。

# Security

Kubernetes の security は Develop、Distribute、Deploy、Runtime の lifecycle phase ごとに考え、Runtime は access（API 保護）、compute、storage に分けて対策する。[k8s-security]

- Pod Security Standards を基準に non-root、capability drop、seccomp、read-only filesystem を適用する。
- admission policy は [Kyverno](/security/kyverno.md) で Audit から Enforce へ段階導入する。
- image tag ではなく digest と署名 identity を検証する。
- node pool と runner を workload の信頼度に応じて分離する。
- audit log、admission rejection、RBAC change、privileged workload を監視する。

# Upgrade

- control plane、node、kubectl、Provider、add-on、CRD/chart の互換表を作る。
- Kubernetes は component ごとに許容 version skew が異なるため公式 policy を確認する。[k8s-version-skew]
  - kubectl は kube-apiserver の前後 1 minor まで。kubelet と kube-proxy は kube-apiserver より新しくできず、3 minor 古いものまで。
- kube-apiserver は minor version を飛ばして upgrade できないため、複数 minor の遅れは 1 minor ずつ段階的に解消する。順序は kube-apiserver、次に kube-controller-manager/kube-scheduler/cloud-controller-manager、その後に kubelet と kube-proxy。[k8s-version-skew]
- deprecated API を事前スキャンし、Pod disruption と capacity headroom を検証する。
- managed cluster の upgrade 前に backup/restore と rollback/forward-fix 方針を確認する。

# 運用信号

- API server、scheduler、node、CNI、DNS、storage、admission webhook の health を監視する。
- workload は availability、latency、error、saturation を SLI として持つ。
- Events は短期診断、metrics/logs/traces は長期分析として保持設計を分ける。

# 確認事項

- 対象実装の基準は Kubernetes 1.35 系で、version はクラスターごとに異なる。2026-12-23 時点の最新 stable は 1.38.0（2026-12-16、minor 3 つ差）。[k8s-version-skew]
  - 公式 policy が保守対象に挙げる release branch は直近 3 minor の 1.38、1.37、1.36 で、1.35 はこの一覧から外れた。[k8s-version-skew]
  - endoflife.date は 1.35 の EOL を 2027-02-28 としており、本書の `stale_after` はこの日に合わせている。この日までに提供される patch の範囲を確認する。
  - CI の kubectl 1.35 が対応する kube-apiserver は 1.34〜1.36。1.35 から 1.38 へ進む場合は 1.36、1.37、1.38 の順に上げ、1.37 に進む前に kubectl の互換性を確保する。[k8s-version-skew]
  - EKS、AKS、GKE それぞれの 1.35 標準サポート終了日と追加の制約を確認し、1.36 以降への upgrade 計画（kubectl、Provider、add-on、CRD/chart の互換を含む）をクラウドごとに決める。
