# アーキテクチャ

Nexus Architect の構造、コマンドとパイプラインの実行モデル、各コンポーネントの責務を説明します。目的ごとのコマンドの順序は[目的別の使い方](usage-by-goal_ja.md)を、全コマンドのシグネチャは[スキルリファレンス](skill-reference_ja.md)を参照してください。

## 概要

Nexus Architect は、スキルの指示ファイル群を成果物とするプラグインマーケットプレイスです。ビルド工程もサーバーコンポーネントもありません。スキルは、エージェントのランタイム（Claude Code、Codex、Omnigent）がユーザーのセッション内で実行します。入力はプロジェクトディレクトリのファイルとユーザーの回答で、出力は同じディレクトリのファイルです。

複数のスキルにまたがる基準はルールに、製品のバージョンごとの事実は 2 つの知識バンドルに、フェーズの順序は依存関係マニフェストに、決定的な処理はスクリプトに分離しています。フックは書き込みのたびに検証を行います。`work/` 配下の状態ファイルにより、実行は再開でき、監査もできます。

## コンポーネント

```mermaid
flowchart TB
    User(["ユーザー"]) --> Runtime["エージェントランタイム<br/>Claude Code、Codex、Omnigent"]
    Runtime --> Entry["AGENTS.md<br/>全ランタイム共通のエントリ文書"]
    subgraph Toolkit["リポジトリ"]
        Entry --> Plugins["プラグイン<br/>nexus、product、architect、scalardb、infra"]
        Plugins --> Skills["スキル<br/>skills/**/SKILL.md"]
        Skills --> Rules["ルール<br/>rules/**/*.md"]
        Skills --> Manifests["依存関係マニフェスト<br/>skill-dependencies.yaml"]
        Skills --> Tools["スクリプト<br/>tools/、tools/lib/"]
        Rules --> Knowledge["知識バンドル<br/>knowledge/okf-*"]
        Hooks["フック<br/>hooks/hooks.json"]
    end
    subgraph Project["プロジェクトディレクトリ"]
        Reports["reports/"]
        Generated["generated/"]
        Work["work/"]
    end
    Skills --> Reports
    Skills --> Generated
    Skills --> Work
    Tools --> Work
    Hooks -.->|"PostToolUse での検証"| Reports
```

| コンポーネント | 場所 | 責務 | 仕組み |
|----------------|------|------|--------|
| **プラグイン** | `.claude-plugin/marketplace.json` | スキルの名前空間と配布単位 | マーケットプレイスファイルが、各プラグインの `version` と、スキルのディレクトリを並べた `skills` 配列を持つ。Claude Code は各ディレクトリを `/<plugin>:<name>` として登録する。5 つのプラグインは同一のバージョン番号でリリースする |
| **スキル** | `skills/<plugin>/…/<name>/SKILL.md` | 成果を宣言した 1 つの作業単位 | YAML frontmatter（`description`、`argument-hint`、`model`、必要に応じて `disable-model-invocation`、`allowed-tools`）と、500 行以内の本文からなる。スラッシュコマンドで起動するか、`disable-model-invocation` がなければモデルが `description` から選択する。`name` キーはなく、ディレクトリ名がコマンド名になる |
| **ルール** | `rules/<area>/*.md` | 複数のスキルが共有する規範的な基準 | スキル本文から `@rules/<area>/<file>.md` として引用する。パスは `${CLAUDE_PLUGIN_ROOT}` を起点に解決し、引用元のステップに到達した時点で読む。事前の一括読み込みはしない |
| **リファレンス** | `skills/common/references/` | 規範ではない参照資料。API リファレンス、例外階層、インターフェース対応表、工数モデル、モデル単価、トランザクションキット | ルールと同じ方法で引用する |
| **依存関係マニフェスト** | `skills/common/skill-dependencies.yaml`（architect）、`skills/product/common/skill-dependencies.yaml`（product） | 各フェーズの `depends_on`、`parallel_with`、`outputs`、`conditional_outputs`、`model`、`id_prefix`、`optional` と、`profiles`、`depths` の表を宣言する | オーケストレーターのスキル、ステータスダッシュボード、契約テストが読む。フェーズの順序は文章ではなくデータで持つ |
| **ワークフローゴール** | `skills/common/workflow-goals.json` | `/nexus:start` のゴール、スコープの選択肢、ステージ、重点領域を宣言する | `tools/lib/workflow_plan.py` が各ステージの `when` 句を回答に照らして評価し、`work/workflow-plan.json` を書く |
| **フック** | `hooks/hooks.json`、`hooks/*.sh`、`hooks/*.py` | ツールイベントでの検証と記録 | `PreToolUse`、`PostToolUse`、`Stop`、`SubagentStop` に登録する。フックモードでは失敗時に終了コード 2 を返し、メッセージがモデルに戻る。同じスクリプトを CLI からファイル引数付きで実行した場合は終了コード 1 を返す |
| **スクリプト** | `tools/`、`tools/lib/` | 決定的な処理。レポートの組み立て、OpenAPI 契約の検証、レジストリへのスタンプ、監査ログ、トランザクションキットのコピー、ステータス TUI | スキルが Bash 経由で呼び出す。一部のスキルは `allowed-tools` で 1 つのスクリプトだけに権限を絞る |
| **プラグインエージェント** | `skills/common/agents/design-reviewer.md` | 1 つの観点に沿った独立レビュー。使えるツールは `Read`、`Grep`、`Glob` のみ | レビュースキルが `architect:design-reviewer` として起動する。結果は `SubagentStop` で保存し、`tools/lib/review_assemble.py` が組み立てる |
| **知識バンドル** | `knowledge/okf-scalardb-scalardl/`（git サブモジュール）、`knowledge/okf-k8s-tf/`（リポジトリに同梱） | 製品とバージョン系列ごとに分割した公式ドキュメント | `rules/knowledge/okf-knowledge-bundle.md` と `okf-k8s-tf-bundle.md` の手順で解決する。バンドルに裏付けのない記述には、バージョン固定でない旨を明記する |
| **契約テスト** | `*.test.py`、`*.test.sh` | コーパスに対する実行可能な不変条件 | `tools/run-tests.sh` が検出して実行する。失敗時は終了コード 1。CI は同じ一式を実行し、続けて `claude plugin validate . --strict` を実行する |
| **サンプル** | `samples/` | リファレンスプロジェクトと、ScalarDB の挙動を実行で示すコード | 成果評価の入力、およびトランザクションキットのソース |
| **評価** | `evals/` | プラグインごとのトリガー評価と、タスクごとの成果評価 | `tools/eval-plugin.sh`、`tools/eval-outcomes.sh` で必要時に実行する。モデルの利用料金がかかる |

### プラグイン

```mermaid
flowchart LR
    Nexus["nexus<br/>スキル 2 つ: ワークフローの計画と独立レビュー"]
    Product["product<br/>product パイプライン"]
    Architect["architect<br/>architect パイプライン、拡張ティア、<br/>バックログデリバリー、移行"]
    ScalarDB["scalardb<br/>ScalarDB 開発用スキル"]
    Infra["infra<br/>設計、実装、レビュー"]
    Nexus -->|"起動"| Product
    Nexus -->|"起動"| Architect
    Nexus -->|"起動"| ScalarDB
    Nexus -->|"起動"| Infra
    Product -->|"ハンドオフ契約: FEAT- から FR-、NFR- は ID を維持"| Architect
    Architect -.->|"論理インフラ設計"| Infra
    Architect -.->|"rules/scalardb を共有"| ScalarDB
```

- **nexus** は 2 つのパイプラインの上位に位置し、3 つ目のパイプラインではありません。`/nexus:start` は `work/workflow-plan.json` を書き、各ステージのエントリポイントまたはスキルを起動します。
- **product** と **architect** は、それぞれマニフェストを持ちます。同じプロジェクトディレクトリで動作し、`work/pipeline-progress.json`、`work/traceability.json`、`work/context.md` を共有します。
- **scalardb** と **infra** はマニフェストを持たず、フェーズではありません。ダッシュボードにも表示されません。

## スキルの実行モデル

```mermaid
sequenceDiagram
    participant U as ユーザー
    participant A as エージェントセッション
    participant S as SKILL.md
    participant R as ルールとバンドル
    participant P as プロジェクトディレクトリ
    participant H as フック
    U->>A: /architect:design-api
    A->>S: frontmatter と本文をロード
    S-->>A: Desired Outcome、Decision Criteria、Prerequisites、ステップ
    A->>P: 前提のレポートと work/ の状態を読む
    A->>R: 現在のステップが引用するルールを読む
    A->>U: 未決定の入力を AskUserQuestion で確認
    U-->>A: 選択または自由記述
    A->>P: レポートを Write
    H-->>A: 不備があれば終了コード 2 で返す
    A->>P: pipeline-progress.json にフェーズをスタンプ
    A->>U: 要約と次のコマンド
```

スキルの本文は、**Desired Outcome**、**Decision Criteria**、**Prerequisites**、番号付きのステップという共通の構造に従います。ここから次の不変条件が導かれます。

- **状態はファイルで受け渡します。** スキルは `reports/` と `work/` を読み、会話履歴には依存しません。そのため、新しいセッションや別のランタイムで実行を継続できます。
- **未解決の入力は、質問するか記録します。** スキルが解決できない事項はユーザーに質問します。回答が得られない場合は、Open Questions ストアの `OQ-` エントリになります（`rules/reports/open-questions.md`）。決定の代わりに `TBD` と書いたレポートは出力しません。
- **出力はステップ単位で書きます。** 各ステップは完了時にファイルを書きます。実行が中断しても、完成した文書と、不足を示すレジストリのエントリが残ります。
- **前提が欠けている場合は、それを生成するコマンドとともに報告します。** 回避はしません。

## パイプラインの実行モデル

オーケストレーター（`/architect:pipeline`、`/architect:start`、`/product:start`）は、マニフェストとレジストリからフェーズをスケジュールします。

```mermaid
flowchart TD
    Start(["オーケストレーターの起動"]) --> Read["マニフェスト、プロファイル、深さ、<br/>pipeline-progress.json をロード"]
    Read --> Ready{"depends_on がすべて完了したフェーズ"}
    Ready -->|"なし"| Done(["最終メッセージ"])
    Ready --> Spawn["フェーズごとに Agent 呼び出し<br/>model はマニフェストの値、run_in_background は false、<br/>同時実行は 3 つまで"]
    Spawn --> Phase["サブエージェントがフェーズの SKILL.md を実行"]
    Phase --> Check["Write と Edit ごとに PostToolUse のバリデーター"]
    Check --> Stamp["tools/lib/phase_stamp.py<br/>completed、failed、skipped"]
    Stamp --> Ready
```

| | `/architect:pipeline` | `/architect:start`、`/product:start` |
|---|---|---|
| 対話 | どのランタイムでも非対話。質問は `unasked` として記録する | 対話型 |
| フェーズの実行 | 全フェーズをサブエージェントで実行し、インラインでは実行しない | `model: inherit`。対話が必要なフェーズはセッションのモデルでインライン実行し、それ以外はサブエージェントで実行する |
| スコープ | マニフェストのフェーズのみ。`--profile` と `--depth` で絞る | 同じ。プロファイルは依頼内容から提案するか、承認済みのワークフロープランから取る |
| 再開 | レジストリから。`--resume-from=<phase>` で再開位置を指定できる | レジストリから |

### architect のマニフェスト

```mermaid
flowchart LR
    Inv["investigate<br/>analyze-ui（任意）"] --> Ana["analyze"]
    Ana --> Eval["evaluate-mmi、evaluate-ddd<br/>evaluate-ux（任意）"]
    Eval --> Integ["integrate-evaluations"]
    Integ --> Redesign["redesign"]
    Redesign --> Model["create-domain-story、design-aggregate、<br/>design-state-machine（任意）"]
    Model --> Micro["design-microservices"]
    Micro --> Data["design-scalardb<br/>または design-data-layer"]
    Data --> Api["design-api<br/>design-graphql（条件付き）"]
    Api --> Review["review-consistency、review-api-security、<br/>review-scalardb または review-data-integrity、<br/>review-operations、review-risk、review-business"]
    Review --> Synth["review-synthesizer"]
    Synth --> Report["report"]
    Report --> RevRep["review-report"]
```

`define-requirements` はグリーンフィールドのエントリポイントで、レガシーの経路では任意です。`map-domains` と任意の `analyze-data-model` は `analyze` に依存します。`design-scalardb` と `design-data-layer` は `options.scalardb_enabled` によって排他的に選ばれ、対応するレビュー観点も同様です。

**プロファイル**（`full`、`enterprise`、`poc`、`analysis`）は、基幹となるフェーズを選びます。**深さ**（`minimal`、`standard`、`comprehensive`）は、任意フェーズ、レビュー観点、観点ごとに独立レビュアーを起動するかどうかを決めます。実行対象外のフェーズは `skipped` としてスタンプします。

マニフェスト外のスキルは、`/architect:pipeline` では実行しません。該当するのは、**拡張ティア**（`tools/lib/pipeline_status_data.py` の `EXTENSION_PHASES`。実装仕様、コード生成、非機能設計、見積もり、SQL 移行とシステム移行）、バックログデリバリー、データベース移行、ユーティリティです。拡張ティアのスキルは、自分のレジストリエントリを自分でスタンプします。グループ分けは [Pipeline Map](pipeline-map.md) にあります。

### モデルの割り当て

| ティア | 割り当て対象 | 例 |
|--------|--------------|----|
| **opus** | アーキテクチャの決定、トレードオフ分析、リスク、戦略 | `analyze`、`redesign`、`design-microservices`、`review-risk` |
| **sonnet** | 標準的な分析、生成、レビュー、実装 | `investigate`、`evaluate-mmi`、`review-consistency` |
| **haiku** | テンプレート処理、ステータス確認、単純な変換 | `init-output`、`report`、`report-status` |

ティアは、パイプラインのフェーズではマニフェストの `model`、それ以外では frontmatter の `model` で決まります。`skills/common/subagent-model.test.py` が、すべての `Agent(...)` 呼び出しに `model` があることを検査します。`effort` を宣言するフェーズはありません。Claude Code で `model` が効く範囲の実測は [Skill Authoring](skill-authoring.md) にあります。

## プロジェクトの状態

出力は、作業対象プロジェクトの 3 つのディレクトリに書きます。いずれも git の管理対象外です。

| ディレクトリ | 内容 |
|--------------|------|
| `reports/` | 分析と設計の文書。ケバブケースの Markdown で、`schema_version` を含む YAML frontmatter と Mermaid の図を持つ。JSON のマニフェストも含む（`rules/reports/output-conventions.md`） |
| `generated/` | サービスごとの生成コード。再生成でき、マージ対象にはしない |
| `work/` | パイプラインの状態と中間ファイル |

```mermaid
flowchart LR
    subgraph WorkDir["work/"]
        Plan["workflow-plan.json"]
        Reg["pipeline-progress.json"]
        Trace["traceability.json"]
        Ctx["context.md"]
        Tok["token-usage.json"]
        Audit["audit/events.jsonl"]
    end
    NexusStart["/nexus:start"] --> Plan
    ProductP["product パイプライン"] --> Reg
    ArchitectP["architect パイプライン"] --> Reg
    ProductP --> Trace
    ArchitectP --> Trace
    ProductP --> Ctx
    ArchitectP --> Ctx
    Recorder["record_token_usage.py"] --> Tok
    Recorder --> Audit
    Reg --> Dash["tools/nexus-status.sh"]
```

| ファイル | 内容 | 書き込み元 |
|----------|------|------------|
| `pipeline-progress.json` | `options`（`scalardb_enabled`、`workflow_type`、`output_language`、`profile`、`depth`、`eli5` など）。1 つの `phases` マップに、`status`（`pending`、`in_progress`、`completed`、`failed`、`skipped`）、`plugin`、タイムスタンプ、`outputs`、`summary` を持つ。ほかに `gates`、`errors`、`warnings` | マニフェストのフェーズはオーケストレーター。拡張ティアのスキルは自分のエントリ |
| `traceability.json` | 型付き ID の単一のグラフ。`FEAT-` → `FR-` / `NFR-` → 設計要素、`RULE-` / `EX-`、移行用ノードの `BHV-`、`BCT-`、`MAP-`、`DEV-` | マニフェストで該当の `id_prefix` を宣言したフェーズ |
| `context.md` | 決定事項と、唯一の Open Questions ストア。`reports/00_requirements/open-questions.md` はここから生成する | 両方のパイプライン。ID は `max + 1` で採番する |
| `workflow-plan.json` | ゴール、到達点、重点領域、順序付きのステージとステップ | `/nexus:start` |
| `token-usage.json` | フェーズとモデルごとのトークン数と USD（`rules/delivery/token-pricing.md`） | トークン使用量のフック。フックのないランタイムでは書かれない |
| `audit/events.jsonl` | 追記専用のイベント。`PHASE_STARTED`、`PHASE_COMPLETED`、ゲートの判定、質問、決定、プルリクエストのイベント | フェーズのイベントはフック。それ以外はスキルが `tools/lib/audit_log.py` 経由で書く |

**共有ファイルへの書き込みは追記のみです。** どちらのパイプラインも、レジストリの再登録、他方のマニフェストのエントリの削除、他方の `options` のリセット、2 つ目のトレーサビリティファイルの作成、`context.md` の上書きを行いません。4 つのフェーズ名は両方のマニフェストに存在します。後から到達したパイプラインは、先のエントリの隣に `<plugin>:<phase>` として書きます（`skills/common/progress-registry.md` § One Registry, Two Pipelines）。

## フック

```mermaid
flowchart LR
    PostWE["PostToolUse: Write、Edit"] --> Mermaid["validate-mermaid.sh<br/>すべての Markdown"]
    PostWE --> Front["validate-frontmatter.sh<br/>パイプラインプロジェクトの reports/**"]
    PostWE --> Mask["validate-security-masking.sh<br/>パイプラインプロジェクトの reports/**"]
    PostAll["PostToolUse: Write、Edit、Agent、Bash<br/>Stop、SubagentStop"] --> Token["record_token_usage.py"]
    Pre["PreToolUse: Bash"] --> Gate["block-on-gate-fail.sh"]
    Sub["SubagentStop: architect:design-reviewer"] --> Dim["record_review_dimension.py"]
```

| フック | 動作 |
|--------|------|
| `validate-mermaid.sh` | 書き込まれた Markdown の Mermaid ブロックをすべて検査する |
| `validate-frontmatter.sh` | frontmatter と、`options.eli5` に応じて `## ELI5` セクションを検査する。ファイルの位置またはその上位に `work/pipeline-progress.json` がなければ動作しない |
| `validate-security-masking.sh` | レポート内のマスクされていない秘密情報を拒否する |
| `record_token_usage.py` | `work/token-usage.json` に追記し、`PHASE_*` の監査イベントを出力する。ツール呼び出しの後は非同期、`Stop` と `SubagentStop` では同期で実行する |
| `block-on-gate-fail.sh` | `reports/09_verification/quality-gate.json`（クレーム済みのバックログ項目では項目別のファイル）の判定が `FAIL` の間、`git push`、`gh pr create\|merge`、`glab mr create\|merge` を終了コード 2 で拒否する |
| `record_review_dimension.py` | レビュアーの指摘を `work/review-dimensions/` に保存する |

`hooks/hooks.json` は、有効なプラグインごとに 1 回ロードされます。そのため `hooks/claim.sh` が、`tool_use_id` ごとに 1 つのコピーだけを動作させます。バリデーターの対象は Write と Edit だけです。Bash 経由で書いたレポートは、スキルが CLI モードで検証します。フックのないランタイムでは、同じスクリプトを手動で実行します（`AGENTS.md` § Runtimes）。

## ルールと知識の解決

```mermaid
flowchart TD
    Step["判断が必要なステップ"] --> Kind{"参照元"}
    Kind -->|"規範的な基準"| Rule["@rules/area/file.md"]
    Kind -->|"製品の挙動"| Bundle["知識バンドル<br/>プロジェクトの製品とバージョン系列"]
    Bundle -->|"該当なし"| Live["Context7 または WebFetch<br/>バージョン固定でない旨を明記"]
    Kind -->|"会社またはプロジェクトの規約"| Std["work/engineering-standards.json"]
    Kind -->|"過去のレビュー指摘"| Learned["work/learned-rules.json"]
```

| 領域 | 範囲 |
|------|------|
| `rules/reports/` | 出力規約、ELI5 セクション、Open Questions、Mermaid |
| `rules/design/` | 集約設計、状態モデリング、ADR、評価フレームワーク（MMI、DDD）、UI 分析、UX 評価 |
| `rules/api/` | API スタイルの選択、契約への忠実性（REST、GraphQL）、RFC 9457 のエラー標準、セキュリティチェック |
| `rules/scalardb/` | スキーマ設計、CRUD と JDBC のパターン、例外処理、サービス間トランザクション、Saga |
| `rules/delivery/` | TDD ワークフロー、8 段階の品質ゲート、依存バージョン、エンジニアリング標準、工数見積もり、トークン単価、Claude Ship |
| `rules/migration/` | データベース調査、SQL 移行、エビデンスに基づくシステム移行 |
| `rules/product/` | product のスキルごとに 1 つのフレームワークファイル |
| `rules/infra/` | 環境、マルチクラウド |
| `rules/knowledge/` | 2 つのバンドルの解決手順、学習済みルール |

[Rules Index](rules-index.md) に、各ルールと読み込み条件の一覧があります。

ScalarDB のバンドルは、特定のコミットに固定した git サブモジュールです。`tools/update-okf-bundle.sh`（`/architect:update-knowledge`）が、解決、取得、更新を行います。Kubernetes / Terraform のバンドルは、来歴の記録とともにリポジトリに同梱しています。週次のワークフローが上流の変更を収集してプルリクエストを開き、`/architect:revise-knowledge` が文書を改訂します。

エンジニアリング標準（`/architect:define-standards`）は、規約とソフトウェアスタックを保持します。スタックの各項目は、必須または選択可能のどちらかです。学習済みルールは `review-synthesizer` が提案し、ユーザーが採否を決めます。

## 生成コードの適合性

```mermaid
flowchart LR
    Design["reports/03_design"] --> Spec["design-implementation<br/>generate-test-specs"]
    Spec --> Code["generate-scalardb-code<br/>generate-api-code、generate-graphql-code"]
    Kit["tools/transaction-kit.py"] --> Code
    Code --> Tests["generate-contract-tests<br/>generate-acceptance-tests"]
    Tests --> Verify["verify-implementation --gate"]
    Verify --> Gate{"quality-gate.json の判定"}
    Gate -->|"PASS、CONDITIONAL"| Merge["push とマージを許可"]
    Gate -->|"FAIL"| Block["block-on-gate-fail.sh が終了コード 2"]
```

品質ゲート（`rules/delivery/ai-code-quality-gate.md`）は 8 段階です。コンパイルとビルド、単体テスト（不変条件ごとのプロパティテスト、行カバレッジ、ミューテーションスコアを含む）、契約テスト、結合テスト、SAST、依存関係スキャン、API セキュリティ、アーキテクチャ適合性の順に行います。終了コード 0 はカバレッジの証拠にならないため、各段階は実行したコマンドと件数を記録します。

トランザクションキット（`samples/scalardb-transaction-tests` の `com.example.platform`）は、`tools/transaction-kit.py` がサービスのパッケージ配下にコピーします。内容は、`RetryPolicy`、`Deadline`、`TransactionOutcomeException` の階層を備えた `TransactionTemplate`、ローカルとグローバルの `TransactionBoundary` 実装、Fake です。`TransactionKitIT` が、Fake の各シナリオの結果を実際の ScalarDB エンジンの結果と照合します（`skills/common/references/transaction-kit.md`）。

バックログデリバリーは、書き込み先がコード生成と異なります。`implement-backlog` は、TDD ワークフローに従って、マージ対象のコードをプロジェクトのソースツリーに書きます。人が判断するゲートでは必ず停止します。

## ランタイム

```mermaid
flowchart LR
    SkillFiles["skills/**/SKILL.md"] --> CC["Claude Code<br/>マーケットプレイスのプラグイン、スラッシュコマンド、hooks.json"]
    SkillFiles --> Codex["Codex<br/>リポジトリルートの AGENTS.md、プラグインとフックなし"]
    SkillFiles --> Omni["Omnigent<br/>tools/omnigent/load-skill.sh"]
```

スキル本文は、Claude Code のツール名で記述しています。`AGENTS.md` § Runtimes が、ほかのランタイムへの対応を定めます。`AskUserQuestion` は番号付きリスト、`Agent(...)` はメインスレッドでの逐次実行、フックは明示的なスクリプト呼び出し、`${CLAUDE_PLUGIN_ROOT}` はリポジトリルートに対応します。

コマンドからファイルへの解決は、マーケットプレイスの登録を通じて行います（`python3 tools/lib/skill_paths.py resolve <plugin> <name>`）。`CLAUDE.md` の内容は `@AGENTS.md` だけです。Codex は `project_doc_max_bytes` を超えた `AGENTS.md` を切り詰めるため、テストがファイルサイズを上限未満に保ちます。詳細は [Codex での利用](codex-usage_ja.md)にあります。

## ツールキットの検証

- **契約テスト**は、次のような不変条件を検査します。文書中のコマンド数がレジストリと一致する、引用した `@rules/…` のファイルが存在する、技術レポートのテンプレートが `## ELI5` で始まる、文書化された集合の外にある frontmatter キーがない、などです。各スイートの検査内容は [Test Suites](test-suites.md) にあります。
- **実行可能なサンプル。** `samples/scalardb-transaction-tests`（`./gradlew integrationTest`。`run-storages.sh` は PostgreSQL、Cassandra、DynamoDB Local、Azurite で実行する）と `samples/scalardb-interface-patterns` が、ルールにある ScalarDB の記述を裏付けます。
- **評価。** トリガー評価は、依頼文からのスキル選択を測定します。成果評価は、タスクを実行し、費用と時間のしきい値を持つ登録済みのリファレンス実行と比較して採点します。
- **`/architect:doctor`**（`tools/doctor.sh`）は、次の項目を検査します。インストール済みプラグインとチェックアウトのバージョンの一致、`enabledPlugins`、フックの登録とクレームガード、任意の環境（Python パッケージ、Node、`mmdc`、スキル一覧の予算）、2 つのバンドルとそのピン、プロジェクトのスキルが読むファイルです。

## 変更箇所

| 変更内容 | 場所 |
|----------|------|
| コマンドの動作 | 該当の `SKILL.md`（[Skill Authoring](skill-authoring.md)） |
| 複数のスキルが適用する基準 | `rules/` のルールと、`docs/rules-index.md` の該当行 |
| フェーズの順序、モデル、出力 | 依存関係マニフェスト |
| `/nexus:start` のゴールとステージ | `skills/common/workflow-goals.json` |
| 書き込まれたファイルの検証 | `hooks/`。`claim.sh` のガードは維持する |
| スキルの追加 | `.claude/skills/add-skill/SKILL.md` |
| リリース | `.claude/skills/release/SKILL.md` |
