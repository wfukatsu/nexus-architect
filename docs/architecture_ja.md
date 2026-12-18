# アーキテクチャ

Nexus Architect がどう組み立てられているか、コマンドを実行すると何が起きるか、それぞれの部品が何をするかを説明します。目的ごとにどのコマンドを使うかは[目的別の使い方](usage-by-goal_ja.md)を、全コマンドとフラグは[スキルリファレンス](skill-reference_ja.md)を見てください。

## ひとことで言うと

Nexus Architect はアプリケーションではありません。AI のコーディングエージェントが従う指示書（スキル）の集まりです。エージェントはスキルに従って、システムの分析、設計、コード生成、デリバリーを進めます。スキルは 1 つが作業の 1 ステップです。前のステップがプロジェクトに書いた文書を読み、自分で決められないことはあなたに質問し、結果を文書として書きます。

ルールが各ステップに基準を与え、バージョンを固定した知識バンドルが事実を与えます。フックは書かれたファイルを検査し、プロジェクト内の状態ファイルが作業の進み具合を記録します。サーバーで動くものはありません。すべてエージェントのセッションと、あなたのプロジェクトのディレクトリの中で起こります。

## 部品の全体像

```mermaid
flowchart TB
    User(["あなた"]) --> Runtime["ランタイム<br/>Claude Code、Codex、Omnigent"]
    Runtime --> Entry["AGENTS.md<br/>唯一の入口となる文書"]
    subgraph Toolkit["このリポジトリ"]
        Entry --> Plugins["5 つのプラグイン<br/>nexus、product、architect、scalardb、infra"]
        Plugins --> Skills["スキル<br/>コマンドごとに SKILL.md が 1 つ"]
        Skills --> Rules["ルール<br/>必要なときに読む基準"]
        Skills --> Manifests["マニフェスト<br/>フェーズの順序とモデルを表すデータ"]
        Skills --> Tools["ツール<br/>正確さが必要な処理を行うスクリプト"]
        Rules --> Knowledge["知識バンドル<br/>バージョンを固定した製品ドキュメント"]
        Hooks["フック<br/>書き込みのたびに行う検査"]
    end
    subgraph Project["あなたのプロジェクト"]
        Reports["reports/<br/>分析と設計の文書"]
        Generated["generated/<br/>サービスごとのコード"]
        Work["work/<br/>進捗、追跡、質問"]
    end
    Skills --> Reports
    Skills --> Generated
    Skills --> Work
    Tools --> Work
    Hooks -.->|"検査"| Reports
```

| 部品 | 場所 | 何をするか | どう動くか |
|------|------|------------|------------|
| **プラグイン** | `.claude-plugin/marketplace.json` | スキルを 1 つのコマンド接頭辞にまとめる | Claude Code が各プラグインをインストールし、スキルを `/プラグイン:名前` のコマンドとして登録する。5 つとも同じバージョン番号で公開する |
| **スキル** | `skills/<plugin>/…/<name>/SKILL.md` | 作業の 1 ステップを行う | 短いヘッダー（説明、モデルの段階、引数）が付いた Markdown の指示書。コマンドを入力するか、依頼の内容が説明に合うと、エージェントが読み込んで手順に従う |
| **ルール** | `rules/<area>/*.md` | 複数のスキルが同じように適用する基準を持つ | スキルが必要なルールを名指しし、エージェントはそのとき読む。まとめて読み込むことはないので、ScalarDB を使わない作業では ScalarDB のルールは読まれない |
| **リファレンス** | `skills/common/references/` | 参照用の資料を持つ。API の表、コードのパターン、工数モデル、トランザクションキットの説明など | 引用するスキルが読む |
| **マニフェスト** | `skills/common/skill-dependencies.yaml`、`skills/product/common/skill-dependencies.yaml` | 各パイプラインのフェーズ、順序、出力、モデルの段階、実行条件を宣言する | 進行役のスキルと進捗ダッシュボードが読む。順序を変えるときは、文章ではなくこのデータを変える |
| **ワークフローの目的** | `skills/common/workflow-goals.json` | `/nexus:start` で選べる目的と、回答から決まるステージを宣言する | `tools/lib/workflow_plan.py` が回答から `work/workflow-plan.json` を作る |
| **フック** | `hooks/hooks.json`、`hooks/*.sh`、`hooks/*.py` | 書き込みのたびに、頼まれなくても検査や記録を行う | Claude Code がツールの実行に合わせて起動する。ほかのランタイムでは同じスクリプトを手で実行する |
| **ツール** | `tools/`、`tools/lib/` | 正確さが必要な処理を行う。HTML レポートの組み立て、OpenAPI 契約の検証、トランザクションキットのコピー、ダッシュボードの表示など | スキルが呼び出す Python とシェルのスクリプト |
| **エージェント** | `skills/common/agents/design-reviewer.md` | 読み取り専用の独立したレビュアー | レビューのスキルが観点ごとに 1 つ起動し、返ってきた指摘をまとめる |
| **知識バンドル** | `knowledge/okf-scalardb-scalardl/`、`knowledge/okf-k8s-tf/` | プロジェクトが使うバージョンに合った製品の事実を与える | スキルはまずバンドルを調べ、答えがないときだけ公開ドキュメントを参照する |
| **契約テスト** | `*.test.py`、`*.test.sh` | ツールキット自体の整合性を保つ | `bash tools/run-tests.sh` で全部を実行する。CI も push のたびに同じものを実行する |
| **サンプル** | `samples/` | 例となるプロジェクトと、実行して動作を確かめたコード | 生成コードの手本と、評価実行の入力に使う |
| **評価** | `evals/` | スキルが正しく選ばれるか、実行して何ができるかを測る | 有料で、必要なときだけ実行する |

### 5 つのプラグイン

```mermaid
flowchart LR
    Nexus["nexus<br/>目的を聞き、計画を立て、ほかを起動する"]
    Product["product<br/>ビジョンから SLA と非機能要件まで"]
    Architect["architect<br/>分析、設計、コード、デリバリー、移行"]
    ScalarDB["scalardb<br/>ScalarDB アプリケーションの開発"]
    Infra["infra<br/>Terraform、Kubernetes、GitOps"]
    Nexus --> Product
    Nexus --> Architect
    Nexus --> ScalarDB
    Nexus --> Infra
    Product -->|"引き継ぎ: 機能が要件になる"| Architect
    Architect -.->|"論理的なインフラ設計"| Infra
    Architect -.->|"同じ ScalarDB のルールを使う"| ScalarDB
```

- **nexus** のスキルは `/nexus:start` の 1 つだけです。ほかのプラグインの上に立ち、計画を立ててスキルを起動します。それ自体はパイプラインではありません。
- **product** と **architect** は、それぞれパイプラインを持ちます。パイプラインは、マニフェストで宣言した順にフェーズを進める仕組みです。2 つは同じプロジェクトのディレクトリと状態ファイルを共有します。
- **scalardb** と **infra** にパイプラインはありません。スキルを 1 つずつ使うか、それぞれの入口から使います。

## コマンドを入力すると何が起きるか

```mermaid
sequenceDiagram
    participant U as あなた
    participant A as エージェント
    participant S as SKILL.md
    participant R as ルールと知識
    participant P as プロジェクト
    participant H as フック
    U->>A: /architect:design-api
    A->>S: スキルを読み込む
    S-->>A: 成果、判断基準、前提、手順
    A->>P: 前のステップが書いたレポートを読む
    A->>R: スキルが名指しするルールを読む
    A->>U: 文書から決まらないことを質問する
    U-->>A: 回答
    A->>P: レポートを書く
    H-->>A: frontmatter、図、秘密情報を検査する
    A->>P: 進捗レジストリに記録する
    A->>U: 要約と次のステップ
```

どのスキルも同じ構成なので、上の流れはすべてのスキルに当てはまります。

1. **Desired Outcome（成果）**: スキルが終わったときに存在するもの。
2. **Decision Criteria（判断基準）**: 選択肢からどう選ぶか。
3. **Prerequisites（前提）**: 必要なレポートと状態。足りないときは、それを作るコマンドと一緒に知らせます。
4. **手順**: 何を読み、何を質問し、何を書くか。

この構成から、次の 3 つの性質が生まれます。

- **スキルは会話ではなくファイルを読みます。** あるステップの決定は、`reports/` と `work/` を通じて次のステップに伝わります。途中で止めて、新しいセッションで続けられます。
- **分からないことは推測せず質問します。** スキルが決められないことはあなたに聞きます。その場で答えられないときは、未解決の質問（Open Question）として記録します。「TBD」とは書きません。
- **ファイルはステップが終わった時点で書きます。** 実行が途中で止まっても、書き終えた文書はそのまま残ります。

## パイプラインの動き方

パイプラインは、決まった順に並んだスキルの列です。進行役のスキルがマニフェストを読み、開始できるフェーズを判断して実行します。

```mermaid
flowchart TD
    Start(["/architect:pipeline または /architect:start"]) --> Read["マニフェストと進捗レジストリを読む"]
    Read --> Ready{"依存するフェーズが完了したフェーズ"}
    Ready -->|"残りなし"| Done(["最後のメッセージ: できたものと次に実行するもの"])
    Ready --> Spawn["開始できるフェーズをサブエージェントで起動する<br/>モデルはマニフェストの指定、同時に 3 つまで"]
    Spawn --> Phase["フェーズは自分の SKILL.md に従い<br/>レポートを書く"]
    Phase --> Check["フックがレポートを検査する"]
    Check --> Stamp["完了、失敗、スキップを記録する"]
    Stamp --> Ready
```

| | `/architect:pipeline` | `/architect:start`、`/product:start` |
|---|---|---|
| 対話 | なし。フェーズが聞くはずの質問は「未質問」として記録する | あり。あなたの回答が必要なフェーズはメインのセッションで実行する |
| フェーズの実行場所 | すべてサブエージェント | 対話が必要なフェーズはその場で、ほかはサブエージェント |
| 範囲 | マニフェストのフェーズだけ。`--profile` と `--depth` で絞る | 同じ。依頼の内容から提案する |
| 再開 | レジストリを読み、最後に完了したフェーズの次から続ける | 同じ |

### architect パイプラインのフェーズ

```mermaid
flowchart LR
    Inv["investigate"] --> Ana["analyze"]
    Ana --> Eval["evaluate-mmi<br/>evaluate-ddd<br/>evaluate-ux"]
    Eval --> Integ["integrate-evaluations"]
    Integ --> Redesign["redesign"]
    Redesign --> Model["create-domain-story<br/>design-aggregate<br/>design-state-machine"]
    Model --> Micro["design-microservices"]
    Micro --> Data["design-scalardb<br/>または design-data-layer"]
    Data --> Api["design-api<br/>design-graphql"]
    Api --> Review["レビューの観点<br/>整合性、API セキュリティ、データ、<br/>運用、リスク、ビジネス"]
    Review --> Synth["review-synthesizer"]
    Synth --> Report["report"]
    Report --> RevRep["review-report"]
```

新規開発では、`investigate` の代わりに `define-requirements` から入ります。任意のフェーズ（`analyze-ui`、`evaluate-ux`、3 つのモデリングフェーズ）は、根拠があるとき、または深さの指定があるときに実行します。

`review-report` より後の作業は**拡張ティア**です。実装仕様、コード生成、セキュリティと運用の設計、見積もりが入ります。拡張ティアのスキルは、1 つずつ自分で実行するか、承認した計画に沿って `/nexus:start` に実行させます。一覧は [Pipeline Map](pipeline-map.md) にあります。

### サブエージェントとモデルの段階

作業は、必要な能力に応じてモデルを使い分けます。

| 段階 | 使う場面 | 例 |
|------|----------|----|
| **opus** | アーキテクチャの決定、トレードオフ、リスク、戦略 | `analyze`、`redesign`、`design-microservices`、`review-risk` |
| **sonnet** | 標準的な分析、生成、レビュー、実装 | `investigate`、`evaluate-mmi`、`review-consistency` |
| **haiku** | テンプレートの展開、状態の確認、単純な変換 | `init-output`、`report`、`report-status` |

段階はデータで決まります。パイプラインのフェーズはマニフェスト、それ以外は各スキルの `model` です。サブエージェントの呼び出しには必ずモデルを書くので、意図しない既定のモデルでフェーズが動くことはありません。

## プロジェクトに残る状態

出力は、作業対象のプロジェクトにある 3 つのディレクトリに書きます。どれも git の管理対象外です。

| ディレクトリ | 内容 |
|--------------|------|
| `reports/` | 分析と設計の文書。段階ごとの番号付きフォルダーに入り、YAML の frontmatter が付く |
| `generated/` | 生成したコード。サービスごとに 1 フォルダー。作り直せる |
| `work/` | ステップ同士をつなぐ状態 |

```mermaid
flowchart LR
    subgraph WorkDir["work/"]
        Plan["workflow-plan.json<br/>承認した計画"]
        Reg["pipeline-progress.json<br/>全フェーズと状態"]
        Trace["traceability.json<br/>ID をつなぐグラフ"]
        Ctx["context.md<br/>決定と未解決の質問"]
        Tok["token-usage.json<br/>フェーズごとのトークンと費用"]
        Audit["audit/events.jsonl<br/>誰が何をいつ決めたか"]
    end
    NexusStart["/nexus:start"] --> Plan
    ProductP["product パイプライン"] --> Reg
    ArchitectP["architect パイプライン"] --> Reg
    ProductP --> Trace
    ArchitectP --> Trace
    ProductP --> Ctx
    ArchitectP --> Ctx
    HooksN["フック"] --> Tok
    HooksN --> Audit
    Reg --> Dash["/architect:report-status<br/>ダッシュボード"]
```

- **進捗レジストリ**（`pipeline-progress.json`）は、全フェーズの状態、出力、要約と、プロジェクトの設定（言語、ScalarDB を使うか、プロファイル、深さ）を持ちます。実行の再開と、ダッシュボードの表示に使います。
- **追跡グラフ**（`traceability.json`）は、文書をまたいで ID をつなぎます。機能（`FEAT-`）から要件（`FR-`）へ、さらに設計の要素とテストへとたどれます。
- **コンテキストファイル**（`context.md`）は、決定事項と、未解決の質問の唯一の置き場所です。
- **トークンの台帳と監査ログ**は自動で書かれます。フックがトークン、費用、フェーズの開始と完了を記録します。スキルは、ゲートの判定、質問、決定を監査ログに追記します。
- **2 つのパイプラインは同じ 3 つのファイルに書き、書き込みは必ず追記です。** architect パイプラインを実行しても、product パイプラインの記録は消えません。

## フック: 自動で行う検査

```mermaid
flowchart LR
    Write["スキルがファイルを書く、または編集する"] --> Mermaid["validate-mermaid.sh<br/>すべての Markdown"]
    Write --> Front["validate-frontmatter.sh<br/>レポートの frontmatter と ELI5"]
    Write --> Mask["validate-security-masking.sh<br/>レポートに秘密情報がないか"]
    Write --> Token["record_token_usage.py<br/>トークン、費用、フェーズのイベント"]
    Push["git push、プルリクエストの作成とマージ"] --> Gate["block-on-gate-fail.sh<br/>品質ゲートが FAIL の間は拒否する"]
    Rev["design-reviewer のサブエージェントが終わる"] --> Dim["record_review_dimension.py<br/>指摘をレポート用に保存する"]
```

フックは、問題を見つけるとエージェントに返します。エージェントはファイルを直して書き直します。生成したレポートの frontmatter と図がいつも正しいのは、この検査をスキルの注意力に任せていないためです。

## ルールと知識: 基準と事実の出どころ

```mermaid
flowchart TD
    Skill["スキルが判断の場面に来る"] --> Kind{"何が必要か"}
    Kind -->|"基準"| Rule["スキルが名指しするルール<br/>たとえば API エラーの標準"]
    Kind -->|"製品の事実"| Bundle["知識バンドル<br/>プロジェクトが使うバージョンのもの"]
    Bundle -->|"答えがない"| Live["公開ドキュメント<br/>バージョン固定ではないと明記する"]
    Kind -->|"プロジェクトの規約"| Std["エンジニアリング標準<br/>/architect:define-standards で設定する"]
    Kind -->|"過去のレビューの教訓"| Learned["学習済みルール<br/>review-synthesizer が提案する"]
```

| ルールの分野 | 扱う内容 |
|--------------|----------|
| `rules/reports/` | レポートの名前と構成、平易な説明の ELI5 セクション、未解決の質問、Mermaid |
| `rules/design/` | 集約、状態モデル、決定記録、評価のフレームワーク |
| `rules/api/` | API スタイルの選択、契約への忠実さ、エラーの標準、セキュリティの検査 |
| `rules/scalardb/` | スキーマ設計、CRUD と JDBC のパターン、例外処理、サービスをまたぐトランザクション |
| `rules/delivery/` | テストファーストの進め方、品質ゲート、依存バージョン、エンジニアリング標準、工数見積もり |
| `rules/migration/` | データベースの調査、SQL の移行、証拠に基づくシステム移行 |
| `rules/product/` | product のスキルが使うフレームワーク。スキルごとに 1 ファイル |
| `rules/infra/` | 環境とマルチクラウドの決まり |
| `rules/knowledge/` | 2 つの知識バンドルの探し方と使い方、学習済みルール |

[Rules Index](rules-index.md) に、すべてのルールと、それを読む条件の一覧があります。

**2 つの知識バンドル**は、公式ドキュメントを製品とバージョンごとに分けて収めています。1 つは ScalarDB、ScalarDL、ScalarDB Saga、もう 1 つは Kubernetes と Terraform の実践です。これらの製品に関する設計やコードの判断は、モデルの記憶ではなく、プロジェクトが使うバージョンのバンドルを根拠にします。`/architect:update-knowledge` は新しいバンドルを取得します。`/architect:revise-knowledge` は、毎週の上流の更新を受けて Kubernetes と Terraform の文書を改訂します。

## 生成コードを設計に合わせ続ける仕組み

```mermaid
flowchart LR
    Design["設計レポート"] --> Spec["design-implementation<br/>generate-test-specs"]
    Spec --> Code["generate-scalardb-code<br/>generate-api-code"]
    Kit["トランザクションキット<br/>テスト済みのコードをコピーする"] --> Code
    Code --> Tests["generate-contract-tests<br/>generate-acceptance-tests"]
    Tests --> Verify["verify-implementation --gate"]
    Verify --> Gate{"8 段階の品質ゲート"}
    Gate -->|"PASS"| Merge["push とマージができる"]
    Gate -->|"FAIL"| Block["フックが push とマージを拒否する"]
```

品質ゲートの 8 段階は、ビルド、単体テスト、契約テスト、結合テスト、静的なセキュリティ解析、依存関係のスキャン、API セキュリティ、アーキテクチャへの適合です。終了コードが 0 でも、テストが実行されたとは限りません。そのため各段階は、実行したコマンドと数えた結果を記録します（`rules/delivery/ai-code-quality-gate.md`）。

どのサービスでも同じになるコードは、毎回モデルに書かせません。トランザクションのテンプレート、例外、テスト用の Fake は、`samples/scalardb-transaction-tests` からコピーします。このサンプルのコードは、実際の ScalarDB エンジンで動作を確かめています（`skills/common/references/transaction-kit.md`）。

## 1 組のスキルを 3 つのランタイムで使う

```mermaid
flowchart LR
    SkillFiles["skills/**/SKILL.md"] --> CC["Claude Code<br/>プラグイン、スラッシュコマンド、フックは自動で起動"]
    SkillFiles --> Codex["Codex<br/>AGENTS.md を読み、SKILL.md を開き、フックは手で実行"]
    SkillFiles --> Omni["Omnigent<br/>tools/omnigent/load-skill.sh がスキルを出力"]
```

スキルのファイルは、Claude Code のツール名で書かれています。`AGENTS.md` に、それをほかのランタイム向けに読み替える表があります。質問のしかた、サブエージェントの呼び出しを順番の作業に置き換える方法、書き込みの後に実行するフックのスクリプトなどです。Codex については [Codex での利用](codex-usage_ja.md)に詳しく書いています。

## ツールキット自体の検査

- **契約テスト。** `*.test.py` と `*.test.sh` は、それぞれ 1 つの約束を守ります。たとえば、文書のコマンド数が登録と一致する、サブエージェントの呼び出しにモデルが書かれている、レポートのテンプレートが ELI5 セクションから始まる、などです。`bash tools/run-tests.sh` で実行し、CI も push とプルリクエストのたびに同じものを実行します。各テストが守る内容は [Test Suites](test-suites.md) にあります。
- **実行して確かめるサンプル。** ScalarDB のサンプルは実際に実行します。「検索条件は件数制限より先に適用される」といった記述は、コードを読んだ結果ではなくテストに基づいています。
- **評価。** トリガー評価は、普通の言葉での依頼が正しいスキルに届くかを確かめます。成果評価は、作業全体を実行し、できたものを記録済みの基準と比べて採点します。
- **doctor。** `/architect:doctor` はインストールの状態を調べます。プラグインのバージョン、フック、知識バンドル、プロジェクトのスキルが読むファイルが対象です。

## 何を変えるにはどこを編集するか

| 変えたいもの | 編集する場所 |
|--------------|--------------|
| コマンドの動作 | そのコマンドの `SKILL.md`（[Skill Authoring](skill-authoring.md)） |
| 複数のスキルが使う基準 | `rules/` のルール |
| フェーズの順序、モデル、出力 | マニフェスト |
| `/nexus:start` で選べる内容 | `skills/common/workflow-goals.json` |
| 書いたファイルへの検査 | `hooks/` |
| スキルの追加 | `.claude/skills/add-skill/SKILL.md` のチェックリスト |
