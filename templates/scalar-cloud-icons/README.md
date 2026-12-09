# Scalar クラウド構成図アイコン＆標準構成図

## 中身

```
icons/<aws|azure|gcp|oci>/svg/       … 7 アイコン × 4 テイスト（SVG）
icons/<aws|azure|gcp|oci>/png/64/    … PNG 64px
icons/<aws|azure|gcp|oci>/png/256/   … PNG 256px
drawio/libraries/Scalar_<Cloud>_library.xml … draw.io のカスタムライブラリ
drawio/diagrams/Scalar_on_<Cloud>.drawio    … 標準構成図（1 ページ目 ScalarDB／2 ページ目 ScalarDL）
previews/icon-sheet.png              … 全アイコンの一覧
ICON_GUIDELINES.md                   … アイコンのルール
```

## draw.io での使い方

- 構成図：`.drawio` を draw.io（デスクトップ版／app.diagrams.net）で開く。AWS・Azure・Google Cloud のネイティブサービスは draw.io 標準のシェイプを使っている。
- ライブラリ：「ファイル → ライブラリを開く」で `Scalar_<Cloud>_library.xml` を開くと、左パネルに Scalar のアイコンが並ぶ。
- OCI：draw.io には OCI の公式シェイプが標準搭載されていないため、OCI のサービスは OCI ツールキットの配色（Bark／Sienna／Neutral）に合わせた枠で表している。公式アイコンが必要な場合は Oracle の「OCI Architecture Diagram Toolkit」の draw.io ライブラリを読み込み、枠を差し替える。

## 調査結果：各クラウドにデプロイされるコンポーネント

本番環境の Scalar 製品は Kubernetes 上で Helm Chart を使って動かすのが前提。EKS と AKS には公式のデプロイガイドがあり、GKE と OKE の図は汎用 Kubernetes のガイドに沿った参考構成（要検証）。

| 製品 | Kubernetes 上にデプロイされるもの | クラウド側に必要なもの |
| --- | --- | --- |
| ScalarDB Cluster | ScalarDB Cluster Pod（商用ライセンス上 1 Pod＝2vCPU／4GB、3 Pod 以上推奨）、indirect モード時は Scalar Envoy、Schema Loader（Coordinator テーブル作成） | プライベートな K8s クラスタ、バックエンド DB、indirect 時は内部 LB、踏み台、コンテナイメージ（Marketplace） |
| ScalarDB Saga | Saga サーバー（コンテナイメージ `scalardb-saga-server`、REST＋gRPC）、Saga 定義（JSON／YAML）を ConfigMap 等でマウント | Saga の状態は ScalarDB 経由で既存 DB に保存（専用のブローカー・DB は不要）、参加サービスへの HTTP 到達性 |
| ScalarDB Analytics | ScalarDB Analytics サーバー（カタログ 11051／メータリング 11052、Helm） | マネージド Spark（Amazon EMR on EC2 または Databricks）＋ Analytics ライブラリ、分析対象のデータソース |
| ScalarDL Ledger | Ledger Pod＋Envoy（50051 要求／50052 特権） | Ledger 専用の K8s クラスタ・DB・LB |
| ScalarDL Auditor | Auditor Pod＋Envoy（40051／40052） | Ledger とは別の管理ドメイン（別クラスタ・別ネットワーク・別 DB）、ネットワークピアリング |
| 共通 | kube-prometheus-stack（Prometheus／Grafana／Alertmanager）、Loki＋Promtail、Scalar Manager（任意） | クラウドの監視・ログ、シークレット管理 |

### クラウドごとの対応サービス（図で使ったもの）

| 役割 | AWS | Azure | Google Cloud | OCI |
| --- | --- | --- | --- | --- |
| Kubernetes | Amazon EKS | AKS（user ノードプール） | GKE（private） | OKE |
| RDB（業務データ／Coordinator） | Aurora PostgreSQL | Azure Database for PostgreSQL | Cloud SQL for PostgreSQL | Base Database（Oracle Database） |
| NoSQL（マルチストレージ時） | DynamoDB | Cosmos DB for NoSQL | （マネージドの対応 NoSQL なし） | MySQL HeatWave（RDB として） |
| Spark（Analytics） | EMR on EC2 | Azure Databricks | Databricks on Google Cloud | 公式サポートなし（要確認） |
| 内部 LB | NLB | Internal Load Balancer | Internal passthrough NLB | Network Load Balancer |
| イメージ | Marketplace／ECR | Marketplace／ACR | Artifact Registry | OCIR |
| ドメイン間接続 | VPC Peering | VNet Peering | VPC Network Peering | LPG／DRG |

### 注意点（構成図に反映済み）

- ScalarDB Cluster はインターネットに出さず、プライベートネットワークに置く。クラスタ外のアプリは indirect モード（Envoy＋内部 LB）で接続する。
- ScalarDL は Ledger・Auditor・アプリを別々の管理ドメインに置かないとビザンチン障害検知が機能しない。
- ScalarDB Analytics の公式対応 Spark は Amazon EMR（EMR on EC2）と Databricks。OCI と、Google Cloud の Dataproc は公式対応表にないため確認が必要。
- 公式ドキュメントのサポート DB 一覧に AlloyDB・Cloud SQL・Autonomous Database の個別記載はない。図では PostgreSQL／Oracle Database 互換として置いているので、採用前にサポート範囲を確認すること。

## 出典

- Deploy ScalarDB Cluster on Amazon EKS／Guidelines for creating an EKS cluster for ScalarDB Cluster（scalardb.scalar-labs.com）
- Deploy ScalarDL Ledger and ScalarDL Auditor on AKS／Guidelines for creating an AKS cluster for ScalarDL Ledger and Auditor
- Production checklist for ScalarDB Cluster／ScalarDL Auditor
- Deploy ScalarDB Analytics in Public Cloud Environments
- Monitoring／Collecting logs from Scalar products on a Kubernetes cluster、Deploy Scalar Manager
- github.com/scalar-labs/scalardb-saga（README、v3.20.0-rc.1 リリースノート）
- AWS／Azure／Google Cloud のアイコン仕様は draw.io 標準ライブラリ（jgraph/drawio）と Google Cloud product icons（2025 年改訂）、OCI は OCI Architecture Diagram Toolkit の配色ガイド
