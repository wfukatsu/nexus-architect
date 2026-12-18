# 目的別の使い方

目的ごとのコマンドの実行順序をまとめます。各節に、成果物、必要な入力、実行順のコマンドを記載します。内部の仕組みは[アーキテクチャ](architecture_ja.md)、インストールは[はじめに](getting-started_ja.md)、全コマンドとフラグは[スキルリファレンス](skill-reference_ja.md)を見てください。

## エントリポイントの選択

```mermaid
flowchart TD
    Q(["最終的に何がほしいか"]) --> Unsure["決まっていない、または複数ある<br/>/nexus:start"]
    Q --> New{"既存のシステムはあるか"}
    New -->|"ない。アイデアだけある"| Prod["検証済みの製品の方向性<br/>/product:start"]
    New -->|"ない。要件はある"| Green["システムの設計<br/>/architect:start"]
    New -->|"ある"| Exist{"それをどうしたいか"}
    Exist -->|"理解して採点したい"| Assess["評価<br/>/architect:start --profile=analysis"]
    Exist -->|"作り直したい"| Refactor["目標のアーキテクチャと計画<br/>/architect:start"]
    Exist -->|"データベースを ScalarDB に移したい"| DbMig["/architect:migrate-database"]
    Exist -->|"証拠を示して置き換えたい"| SysMig["/architect:migrate-system"]
    Q --> Other{"もっと限られた作業"}
    Other -->|"インフラのコード"| InfraS["/infra:start"]
    Other -->|"ScalarDB アプリケーション"| Sdb["/scalardb:build-app"]
    Other -->|"完成した設計からコード"| Gen["コード生成の一連のコマンド"]
```

`/nexus:start` は、以下のすべての目的に対応します。ゴール、到達点、重点領域を選択式で収集し、順序付きのステージ、各コマンド、人が判断するゲートを `work/workflow-plan.json` に書きます。プランが承認されるまで、何も実行しません。再度起動すると、プランの続きから再開します。詳しくは[ワークフローの入口](workflow-entry_ja.md)を見てください。

| `/nexus:start` のゴール | 構成されるステージ |
|------------------------------|--------|
| 新しいシステムを作る | アイデアから始める場合は製品の方向性、続いてアーキテクチャ。設計、実装仕様、コードのどこまで進めるかを選ぶ |
| 既存のシステムを評価、改善する | 調査と評価。希望すれば再設計と仕様まで |
| 既存のシステムを移行する | データベース、アプリケーションの SQL、またはシステム全体。全体の場合は動作の検証と切り替え計画まで |
| インフラを整える | `/infra:start` |
| ScalarDB アプリケーションを作る | `/scalardb:build-app` |

## 1. どんな製品を作るかを決める

**成果物:** 製品のビジョン、成功指標、スコープ、検証した仮説、ペルソナ、UI モック、機能、データモデル、ドメイン、API の構成、SLA と非機能要件。

**入力:** アイデア。市場のデータや制約があると役に立ちます（[product の入力要件](product-input-requirements_ja.md)）。

```mermaid
flowchart LR
    V["ビジョン、指標、収益、スコープ"] --> Gate{"validate-assumptions<br/>Go か No-Go か"}
    Gate -->|"Go"| UX["ペルソナ、ジャーニー、ポジショニング"]
    Gate -->|"No-Go"| Stop(["最もリスクの高い仮説を見直す"])
    UX --> Spec["UI モック、機能、データモデル"]
    Spec --> Dom["ドメイン、API、SLA と非機能要件"]
    Dom --> Rep["レビューとレポート"]
    Rep --> Hand(["/architect:define-requirements"])
```

```bash
/product:start                      # パイプライン全体を対話で進める
/product:start --profile=mvp        # 範囲を小さくする
/product:adapt-change               # 後から: 変更を、影響する文書に反映する
```

`validate-assumptions` は、UX と仕様のフェーズより前に置いたゲートです。リスクの高い仮説ごとに検証方法と中止のしきい値を定め、Go または No-Go を返します。システム設計へのハンドオフは、同じプロジェクトディレクトリで `/architect:define-requirements` を実行して行います。このスキルは product のレポートを検出し、再度のヒアリングなしで `FEAT-` を `FR-` に対応付けます。

## 2. 要件から新しいシステムを設計する

**成果物:** 具体例付きの要件、境界づけられたコンテキストと集約、目標のアーキテクチャ、データ設計（ScalarDB を使う場合も使わない場合も）、API 契約、判定付きの設計レビュー、1 つにまとめたレポート。

**入力:** 要件の文書、または product パイプラインの出力（[architect の入力要件](architect-input-requirements_ja.md)）。

```bash
/architect:define-standards         # 任意、最初に: 規約とソフトウェアスタック
/architect:start                    # 対話: 質問してから、フェーズを順に実行する
/architect:report                   # まとめたレポートを HTML と Markdown で出す
```

`/architect:define-standards` は、コーディング規約、命名規則、ソフトウェアスタックを記録します。スタックの各項目は必須または選択可能のどちらかで、バージョンも指定できます。以降の設計スキルと生成スキルはこれを適用します。より適した代替があると判断した場合は、置き換えずに報告します。

## 3. 既存のシステムを評価する

**成果物:** 技術スタックと構造の一覧、技術的負債、モジュールごとのモジュール性スコア（MMI）、DDD スコア、任意の UX 評価、優先順位を付けた 1 つの改善計画。

**入力:** チェックアウトしたソースコード。

```bash
/architect:start ./path/to/system --profile=analysis # 調査と評価だけ
/architect:pipeline ./path/to/system --analyze-only  # 同じ内容を無人で実行する
/architect:investigate-security                      # 任意: セキュリティの状態
```

## 4. レガシーシステムをサービスに作り直す

**成果物:** 3 の内容に加えて、再設計したコンテキスト、マイクロサービスのアーキテクチャ、段階的な移行計画、データと API の設計、レビュー済みのレポート。

```mermaid
flowchart LR
    I["調査と分析"] --> E["評価: MMI、DDD、UX"]
    E --> R["コンテキストと集約の再設計"]
    R --> M["目標のアーキテクチャと移行計画"]
    M --> D["データと API の設計"]
    D --> Rev["設計レビュー"]
    Rev -->|"PASS"| Out["レポート"]
    Rev -->|"FAIL"| Fix["/architect:revise-design"]
    Fix --> Rev
```

```bash
/architect:start ./path/to/system          # 途中の判断を自分で行う
/architect:pipeline ./path/to/system       # 無人で実行する。質問は聞かずに記録する
/architect:report-status                   # 実行の進み具合を見る
/architect:revise-design                   # レビューが不合格のとき、人の手を借りずに直す
```

`/architect:start` は対話型で、対話が必要なフェーズをインラインで実行します。`/architect:pipeline` は非対話で、質問を `unasked` として記録します。どちらも `work/pipeline-progress.json` から再開します。

変換計画のステップがモジュールを変更する前に、現在の挙動をゴールデンマスターテストとして記録します。

```bash
/architect:generate-characterization-tests
```

## 5. 設計をコードにする

**成果物:** コンテキストごとの Spring Boot サービス（ドメイン層、リポジトリ、API 層、テスト）、インフラのコード、ドキュメント、検証レポート。

**入力:** `reports/03_design/` にある完成した設計。

```mermaid
flowchart TD
    S1["/architect:design-implementation<br/>コーディングできる仕様"] --> S2["/architect:generate-test-specs<br/>コードより先にテストを決める"]
    S2 --> S3["/architect:generate-scalardb-code<br/>ドメインとインフラストラクチャ"]
    S3 --> S4["/architect:generate-api-code<br/>または generate-graphql-code"]
    S4 --> S5["/architect:generate-contract-tests<br/>/architect:generate-acceptance-tests"]
    S5 --> S6["/architect:generate-infra-code"]
    S6 --> S7["/architect:generate-docs"]
    S7 --> S8["/architect:verify-implementation --gate"]
```

この順序は依存関係の順序です。`generate-api-code` は `generate-scalardb-code` が出力する型を import し、2 つのテスト生成スキルは `api-contract-map.json` を読みます。出力先は `generated/` で、再生成でき、マージ対象ではありません。

`generate-scalardb-code` は、トランザクションキット（`TransactionTemplate`、例外階層、トランザクション境界、Fake）を生成せず、`tools/transaction-kit.py` でコピーします。

## 6. レビュー付きのプルリクエストでコードを届ける

**成果物:** GitHub または GitLab の Issue。Issue ごとに、実際のソースツリーへの実装、レビュー、あなたの承認を経たマージ。

```mermaid
flowchart LR
    X["/architect:export-backlog<br/>レポートを Epic と Issue にする"] --> Im["implement-backlog<br/>テストを先に書き、ソースツリーに実装する"]
    Im --> Rv["review-issue"]
    Rv --> Ap{"あなたの承認"}
    Ap -->|"承認"| Mg["merge-issue"]
    Ap -->|"修正を求める"| Im
    Mg --> Nx(["次の Issue"])
```

```bash
/architect:export-backlog --target=github --repo=<owner>/<name>
/architect:deliver-backlog --epic=E1       # Epic の下の Issue を順に進める
/architect:report-backlog-status
```

5 との違いは次のとおりです。TDD ワークフローに従ってマージ対象のコードをプロジェクトのソースツリーに書き、人が判断するゲートで必ず停止します。また `block-on-gate-fail.sh` の対象となり、品質ゲートの判定が FAIL の間は push とマージが拒否されます。

## 7. データベースを ScalarDB に移す

**成果物:** 取り出したスキーマ、互換性の分析、ScalarDB のスキーマ、変換したストアドプロシージャとトリガー、移行計画。

```bash
/architect:investigate-db-design     # DDL と設計書から、オフラインで調べる
/architect:investigate-db-live       # 稼働中のデータベースのカタログから調べる
/architect:migrate-database          # Oracle、MySQL、PostgreSQL のどれかを聞かれる
```

アプリケーションが発行する SQL を移すときは、次の 3 つを使います。

```bash
/architect:design-sql-migration      # 洗い出した SQL ごとに移行の方法を決める
/architect:implement-sql-migration   # 移行用のモジュールを生成する
/architect:verify-sql-migration      # 決めた方法をデータで確かめる
```

ガイド: [データベース移行](database-migration_ja.md)。

## 8. 振る舞いの同等性のエビデンスを伴うシステム置き換え

**成果物:** レガシーシステムの動作の一覧、記録した基準、移行先の動作の契約、1 つのシナリオを両方のシステムで実行するアダプター、同等性のレポート、準備状況の判定。続いて、共存、データ移行、切り替え、廃止の計画。

```mermaid
flowchart LR
    Dis["動作を洗い出す"] --> Base["基準を記録する"]
    Base --> Con["契約を定める"]
    Con --> Ad["アダプターを生成する"]
    Ad --> Eq["同等性を確かめる"]
    Eq --> Rd{"準備状況のゲート"}
    Rd -->|"準備完了"| Wave["橋渡し、データ移行、切り替え"]
    Rd -->|"未完了"| Dis
    Wave --> Dec["廃止を計画する"]
```

```bash
/architect:migrate-system            # オフラインの 6 ステップを順に実行し、ゲートごとに止まる
/architect:design-migration-bridge
/architect:design-data-migration
/architect:design-cutover
/architect:plan-decommission
```

ガイド: [システム移行](system-migration_ja.md)。

## 9. インフラを構築する

**成果物:** AWS、Azure、GCP と、local、test、staging、production の 4 環境にわたる設計。続いて、インフラのリポジトリに書く Terraform、Kubernetes、Helm、GitOps のコードと、そのレビュー。

```bash
/infra:start        # 環境とクラウドを決めてから、次のスキルに進む
/infra:design
/infra:implement
/infra:review
```

ガイド: [マルチクラウドインフラ](infrastructure_ja.md)。

## 10. ScalarDB アプリケーションを作る、レビューする

| 目的 | コマンド |
|------|----------|
| 説明からアプリケーション全体を作る | `/scalardb:build-app` |
| アクセスパターンに合うテーブルとキーを決める | `/scalardb:model` |
| 空のスタータープロジェクトを作る | `/scalardb:scaffold` |
| 設定ファイルを作る | `/scalardb:config` |
| 試すためのローカルのデータベースを用意する | `/scalardb:local-env` |
| 例外処理と再試行を正しく書く | `/scalardb:error-handler` |
| 既存のコードをレビューする | `/scalardb:review-code` |
| 使っているバージョンのドキュメントから答えを得る | `/scalardb:docs` |

ガイド: [ScalarDB 開発](scalardb-development_ja.md)。

## 11. 工数と費用を見積もる

| 知りたいこと | コマンド |
|--------------|----------|
| 人の作業は何時間か | `/architect:estimate-effort` |
| コーディングエージェントが作る場合は何時間か | `/architect:estimate-ai-effort` |
| バックログの Issue ごとの時間と、完了の見込み | `/architect:estimate-backlog` |
| クラウド、ライセンス、運用の費用 | `/architect:estimate-cost` |
| このツールキットの実行にかかるトークンの費用 | `/architect:estimate-token-cost` |
| 実績は見積もりからどれだけずれたか | `/architect:collect-delivery-metrics`、続いて `/architect:analyze-estimate-variance` |

ガイド: [工数見積もり](effort-estimation_ja.md)。

## 12. できたものを読む、確かめる、説明してもらう

| 目的 | コマンド |
|------|----------|
| 実行の進み具合を見る | `/architect:report-status` |
| 全体を 1 つのレポートにする | `/architect:report` |
| レポートをサイトとして閲覧する | `tools/docs-site.sh`（[レポートのドキュメントサイト](docs-site_ja.md)） |
| 文書やコードのファイルを説明してもらう | `/architect:explain <path>` |
| セキュリティ、可観測性、災害復旧の設計を加える | `/architect:design-security`、`/architect:design-observability`、`/architect:design-disaster-recovery` |

## トラブルシューティング

| 状態 | 対処 |
|------|----------|
| 実行が途中で止まった | 同じ入口のコマンドをもう一度入力する。進捗レジストリを読んで続きから進む |
| コマンドが認識されない、フックが動かない | `/architect:doctor` |
| SQL 移行のスイートが SKIP になる、図が描画されない、自分の言葉で頼んでもスキルが選ばれない | `/architect:doctor`。environment の節が、足りない Python パッケージ、`node`、`mmdc`、`0.02` 未満のスキル一覧の予算を、直すコマンドとともに示す |
| 設計レビューが不合格だった | `/architect:revise-design`。または指摘を読み、それぞれが名指しするスキルを再実行する |
| スキルが「前提が足りない」と言う | 示されたコマンドを実行する。各スキルは、前のステップのレポートを必要とする |
| 無人実行で、質問が「未質問」として記録された | `work/context.md` の Open Questions に載っている。そのフェーズのコマンドをセッションで入力すると、そこで質問される |
| push が拒否された | 品質ゲートが FAIL になっている。`reports/09_verification/quality-gate.json` に載っている点を直し、`/architect:verify-implementation --gate` を再実行する |
| レポートを日本語にしたい | `/architect:start` で言語を選ぶ。`/architect:pipeline` には `--lang=ja` を付ける |
