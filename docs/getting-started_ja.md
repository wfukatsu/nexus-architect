# はじめに

## セットアップ

```bash
# リポジトリをクローン
git clone --recurse-submodules https://github.com/wfukatsu/nexus-architect.git
cd nexus-architect

# Python依存パッケージ：テストスイート、レポート生成、SQL 移行ツールに必要です。
# スキルそのものは、なくても動きます
pip install -r requirements.txt

# Mermaid CLI（任意、図のレンダリング用）
npm install -g @mermaid-js/mermaid-cli

# インストールの確認（セッション内では /architect:doctor --checkout=<この checkout>）
tools/doctor.sh
```

## 基本的な使い方

### 目的別クイックナビゲーション（オンボーディング）

Nexus Architect には多数のスキル（143コマンド）が用意されています。まずは以下のフローチャートまたは一覧表から、目的に合ったエントリポイントを選択してください。

```mermaid
flowchart TD
    Start(["あなたの目的は？"]) --> Choice{"やりたいこと"}
    Start -->|"迷う、または複数にまたがる"| Nexus["/nexus:start<br/>選択式で決めて計画を承認"]
    Nexus -.->|"計画が挙げるものを実行"| Choice
    Choice -->|"新規プロダクトの企画・要件定義"| Product["/product:start<br/>ビジョン〜SLA/NFR策定"]
    Choice -->|"既存コードの分析・リファクタリング"| Architect["/architect:start [path]<br/>レガシー分析・サービス分割設計"]
    Choice -->|"データベースをScalarDBへ移行"| Migrate["/architect:migrate-database<br/>スキーマ抽出・DDL/DML変換"]
    Choice -->|"インフラ（Terraform/K8s）の構築"| Infra["/infra:start<br/>マルチクラウドIaC設計・実装"]
    Choice -->|"ScalarDBアプリの新規実装"| ScalarDB["/scalardb:build-app<br/>CRUD実装・Java/Spring"]

    Product -->|"成果物を引き継ぎ"| Handoff["/architect:define-requirements<br/>システム要件・物理設計へ"]
    Handoff --> Architect
```

どれを選ぶか迷う場合は `/nexus:start` を入力してください。作業の目的、どこまで進めるか、どの領域を
深掘りするかを選択式で確認し、ステージ・判断ゲート・参考費用を含む計画を提示します。承認後、以下の
コマンドを計画の順に実行します。各質問の内容と効果は
[ワークフロー入口ガイド](workflow-entry_ja.md) を参照してください。
得たい結果ごとのコマンドの順序は[目的別の使い方](usage-by-goal_ja.md)に、部品同士の関係は
[アーキテクチャ](architecture_ja.md)にまとめています。

| あなたの目的 | 推奨コマンド | 主な成果物・内容 |
| :--- | :--- | :--- |
| **以下のいずれか（選択式で決める）** | `/nexus:start` | 承認済みのワークフロー計画（`work/workflow-plan.json`）と、計画が挙げるステージの実行 |
| **新規プロダクトの方向性・要件定義** | `/product:start` | ビジョン、ペルソナ、ジャーニー、論理データモデル、SLA/NFR |
| **既存システムの分析・リファクタリング** | `/architect:start <path>` | コード解析、技術的負債評価、DDD境界分割、新アーキテクチャ設計 |
| **バッチで自動実行したい** | `/architect:pipeline <path>` | 全フェーズ（調査〜設計〜レビュー）をサブエージェントで無人実行 |
| **データベースを ScalarDB へ移行** | `/architect:migrate-database` | RDBMS (Oracle/MySQL/PG) からのスキーマ抽出、プロファイル評価、DML変換 |
| **マルチクラウドインフラ構築** | `/infra:start` | AWS/Azure/GCP × 4環境（local/test/stg/prod）の Terraform/K8s 設計・実装 |
| **ScalarDB アプリ開発** | `/scalardb:build-app` | スキーマ設計、Spring Boot / JDBC パターン適用、例外ハンドリング |
| **会社・プロジェクトの規約と技術スタックの登録** | `/architect:define-standards` | コーディング規約・命名規則、必須または選択可能な技術。以降の設計とコード生成が従う |
| **環境・インストールの健全性診断** | `tools/doctor.sh` または `/architect:doctor` | プラグイン整合性、ランタイム互換性、任意の環境（Python パッケージ、Node、`mmdc`、スキル一覧の予算）、ナレッジ鮮度の自動診断 |

---

### Claude Code と Codex

Claude Code では plugin をインストールし、slash command を直接使います。

Codex ではリポジトリ root でセッションを開き、同じコマンド文字列をチャットで依頼してください。`AGENTS.md` が `/product:<name>`、`/architect:<name>`、`/scalardb:<name>`、`/infra:<name>` を対応する `SKILL.md` にマッピングします（`/product:<name>` は `skills/product/<name>/SKILL.md`、`/infra:<name>` は `skills/infra/<name>/SKILL.md` に解決されます。infra のコマンドはプレフィックスが必須です）。詳細は [Codex で Nexus Architect を使う](codex-usage_ja.md) を参照してください。

### 1. プロダクトの方向性を決める（グリーンフィールド）

新規プロダクトはここから始めます。ビジョンから SLA/NFR までを検証駆動で進めるパイプラインで、最終的に `/architect:define-requirements` へ引き継ぎます。

```bash
# インタラクティブなパイプライン（深い設計の前に最もリスクの高い前提を検証）
/product:start

# プロファイルでスコープを絞る
/product:start --profile=mvp

# React + Storybook のフロントエンド生成ステップを含める（--no-frontend で除外）
/product:start --frontend

# その後、システム実装設計へ引き継ぐ
/architect:define-requirements
```

UI モックの後、`/product:start` は任意で `/product:generate-frontend` を実行し、モックとアクティブなデザインシステムから実行可能な React + Storybook の scaffold を `generated/frontend/` に生成できます（Atomic Design、トークンスタイリング）。選択式で、対話的に確認するか `--frontend` / `--no-frontend` で強制できます。

プロダクトの名前が必要なときは `/product:name-product` が **アクロニム名** を作ります。各文字が英単語の頭文字になる短く発音可能なアルファベット名で、名前自体がプロダクトの価値を表すフレーズに展開されます（例: `N`ext-generation `E`xtensible e`X`change `U`nified `S`ystem）。展開に使う単語は Vision とポジショニングから取り、候補を絞り込んで 1 案を推奨します。`full` プロファイルでは Vision の後に実行され、任意のタイミングで単体実行もできます。

```bash
/product:name-product                     # 現在の Vision/ポジショニングから生成
/product:name-product --seed=SCALAR       # ベース単語の各文字に対応する英単語を探す
/product:name-product --style=initialism  # 発音可能な単語ではなく文字読み（例: SDK）
```

product スキルの全カタログは [スキルリファレンス](skill-reference_ja.md) を、パイプライン実行前に用意すべきインプットは [product インプット要件ガイド](product-input-requirements_ja.md) を参照してください。

#### ハンドオフで実際に起きること

`/architect:define-requirements` はゼロからのやり直しではありません。同じプロジェクトディレクトリで
実行すれば product のレポートを自ら検知するので、答え直しではなく**確認と拡張**になります。契約の全文は
[design.md §1](design.md#1-product--architect-handoff-contract) にありますが、実行前に知っておく価値が
あるのは次の点です。

**引き継がれるもの。** 機能は機能要件になり、そのリンクが保持されます（`FEAT-012` → `FR-007`）。
要件から画面・ジョブストーリー・ビジョンまで遡れるということです。NFR は **ID をそのまま再利用**します
（採番し直しません）。product が設定したターゲットが、そのまま architect の設計対象になります。スコープ・
制約・境界づけられたコンテキスト・検証ゲートの未検証前提もすべて引き継がれます。ペルソナはアクター一覧の
**種**にはなりますが、それだけです — ペルソナはユーザーセグメントであって、ロール/権限マトリクスでは
ありません。

**意図的に引き継がれないもの。** 3 つは architect 側でのヒアリングに委ねられています。論理的なプロダクト
仕様が決めるべきではない物理的な決定だからです — ビジネスプロセスごとの**確定的な**トランザクション整合性
分類、物理 DB インベントリ（エンジン・バージョン・データ量）、アクター/ロール/権限マトリクス。これらを
訊かれるのは契約が正しく働いている証拠であって、product の記入漏れではありません。

**部分実行でもハンドオフは成立します。** `--profile=mvp` で止めても構いません。`define-requirements` は
どの product 成果物が見つかり、どれが無かったかを明記し、新規にヒアリングした `FR-` は「新規」として記録
します — 存在しなかった機能に紐づけたことにはしません。

**以降、両パイプラインは `work/` 配下の 3 ファイルを共有します** — 進捗レジストリ、単一のトレーサビリティ
グラフ、単一の Open Questions ストア。すべてのスキルが加算的に書き込むので、architect の実行が product の
状態をリセットすることはなく、architect が答えた質問は後の product 再実行でも回答済みです。これらの
ファイルに対して独自ツールを書く場合は、先に [design.md §1.5](design.md) と
`skills/common/progress-registry.md` を読んでください。

### 2. レガシーシステムの分析

```bash
# インタラクティブワークフロー（推奨）
/architect:start ./path/to/legacy-project

# または個別のスキルをステップごとに実行
/architect:investigate ./path/to/legacy-project
/architect:analyze-ui ./path/to/legacy-project   # UI 層があるシステムの場合
/architect:analyze ./path/to/legacy-project
/architect:evaluate-mmi ./path/to/legacy-project
/architect:evaluate-ddd ./path/to/legacy-project
/architect:evaluate-ux   # UI 層があるシステムの場合
/architect:integrate-evaluations
```

移行計画のステップがモジュールに触れる前に、そのモジュールの現在の挙動を固定します — ステップはこの
スイートで前後をゲートされます（`rules/delivery/tdd-workflow.md` §5）:

```bash
/architect:generate-characterization-tests ./path/to/legacy-project --module=order
# -> 稼働中のシステムから記録したゴールデンマスターテスト（docker-compose の DB が手元になければ
#    テスト専用の H2/SQLite プロファイルで可）、reports/07_test-specs/characterization-test-coverage.md
```

手元にレガシーシステムがない場合は、同梱のサンプルモノリス `samples/ec-monolith` を
ターゲットパスに指定すると、分析ワークフローを一通り試せます。

#### `/architect:start` のセッションの進み方

`/architect:start` は、`/architect:pipeline` と同じフェーズを実行します。パイプラインが `unasked` として
記録するしかない項目を、利用者に質問する点が異なります。初めて実行する前に、次の 3 点を知っておくと
迷いません。

- **多くのフェーズは、バックグラウンドで動きます。** 対話で進める 6 フェーズ（`define-requirements`、
  `analyze-ui`、`evaluate-ux`、`create-domain-story`、`design-aggregate`、`design-state-machine`）は、
  会話の中で動きます。それ以外のフェーズは、マニフェストが指定するモデルのサブエージェントとして動きます。
  対話セッションは、これをバックグラウンドで起動します。オーケストレーターは、実行中のフェーズを伝えて
  ターンを終え、フェーズから報告が届くと自分で再開します。利用者が促す必要はありません。実行中のフェーズは、
  別のターミナルで `/architect:report-status` を実行すると確認できます。
- **質問は、そのフェーズが終わったあと、依存するフェーズが始まる前に届きます。** サブエージェントは
  利用者に質問できません。そのため、フェーズが終わってからオーケストレーターが代わりに質問し、回答を
  そのフェーズの文書に書き込みます。依存するフェーズを起動するのは、そのあとです。保留にした項目は、
  `OQ-` の ID のまま `work/context.md` の Open Questions に残ります。
- **同時に動くフェーズは 3 つまでです。** 評価と 6 つのレビューは並列グループです。レビューは 3 つずつ
  起動します。

同梱の `samples/ec-monolith` では、通しの実行に約 3 時間かかりました（Claude Code v2.1.295 で 1 回測定。
回答にかけた時間を含みます）。この実行は 23 フェーズで、質問は 51 件でした。そのうち 28 件にセッション中に
回答し、23 件を保留にしています。

レガシー／グリーンフィールド（`/architect:define-requirements`）の各パスで用意すべきインプットは [architect インプット要件ガイド](architect-input-requirements_ja.md) を参照してください。

### 3. フルパイプライン実行

```bash
# 全フェーズを自動実行
/architect:pipeline ./path/to/project

# ScalarDBなしで実行
/architect:pipeline ./path/to/project --no-scalardb

# 分析のみ
/architect:pipeline ./path/to/project --analyze-only

# 特定のフェーズから再開
/architect:pipeline ./path/to/project --resume-from=design-microservices
```

#### スクリプトや CI からパイプラインを実行する

`/architect:pipeline` は、非対話でも実行できます（`claude -p "/architect:pipeline ./path/to/project"`）。
セッションの中で実行する場合と、次の 4 点が異なります。

- **フェーズは利用者に質問できません。** 各フェーズはサブエージェントとして動きます。聞けなかった項目は、
  提示するはずだった選択肢とともに、`work/context.md` の Open Questions に `unasked` として記録されます。
  あとで `/architect:start` を実行すると、対話で答えられます。
- **許可は、実行する側が与えます。** パイプラインは `reports/` と `work/` に書き込み、同梱の検証スクリプトを
  実行します。開始するときに、ファイルの編集とシェルコマンドを許可してください。一部のコマンドが自分の
  スクリプトに対して持つ事前の許可は、コマンドを直接入力したときに効くもので、ここでは効きません。
- **費用の上限を付けると、終盤のフェーズが簡略化されることがあります。** 上限が近づくと、レビューのフェーズが
  独立したレビュアーを起動せず、観点を自分で採点する場合があります。パイプラインは止まらずに最後まで走り、
  対象のフェーズを `work/pipeline-progress.json` の `warnings` と最終報告に記載し、上限なしでやり直す
  コマンドを示します。
- **品質ゲートの不合格は、エラーではなく結果です。** パイプラインは、合否にかかわらず最後まで走って
  レポートを書きます。判定と指摘は `reports/review/review-synthesis.md` にあります。

同梱の `samples/ec-monolith` では、通しの実行に約 45 分かかりました（Claude Code v2.1.294 で 1 回測定。費用の上限つきで、レビューの後半が簡略化された実行の値です。上限なしの場合は、これより長くなります）。

### 4. レビューの実行

```bash
# 6視点並列レビュー（設計完了後）
# /architect:pipeline が自動的に実行しますが、個別に実行することも可能です
```

### 5. コードの生成

コード生成スキルは `/architect:pipeline` に**含まれていません** — パイプラインはレビューと
レポートで終わり、最後のメッセージで次のコマンドを示します。設計完了後に、次の順で自分で呼び出します。

`generate-scalardb-code` は、トランザクションのテンプレート、例外、テスト用の Fake を自分では書きません。
`tools/transaction-kit.py` でテスト済みのコードからコピーします。そのため、再試行、制限時間、コミット結果が
分からない場合の扱いが、どのサービスでも同じになります（`skills/common/references/transaction-kit.md`）。

Gherkin のシナリオの質は、その元になる例の質で決まります。例のマップがないとき、パイプラインの最後の
メッセージはそれを伝えます。そのまま進めると、`generate-test-specs` はすべてのシナリオを、誰かと合意した
例からではなく設計のマニフェストから作ります。先に `/architect:define-requirements`（Step 3b、`FR-` ごと）か
`/product:example-map`（`FEAT-` ごと）でルールと例を決めてください。

```bash
# 1. 設計をコーディング可能な仕様へ            （要: reports/03_design/）
/architect:design-implementation

# 2. テスト仕様                                （要: reports/06_implementation/）
/architect:generate-test-specs
/architect:generate-characterization-tests            # レガシーパスのみ: 移行ステップの前に現在の挙動を固定

# 3. アプリケーションコード                    （要: reports/06_implementation/ + scalardb-schema.md）
/architect:generate-scalardb-code             # -> generated/{service}/  domain/ + infrastructure/
/architect:generate-api-code                  # -> generated/{service}/  api/（OpenAPI 契約に束縛）
/architect:generate-graphql-code              # -> generated/{service}/  api/graphql/（GraphQL/hybrid の場合）
/architect:generate-contract-tests            # -> generated/{service}/src/test/
/architect:generate-acceptance-tests                # -> generated/{service}/src/test/  (Gherkin を実行可能に。実装まで @wip)

# 4. インフラコード                            （要: reports/08_infrastructure/）
/architect:design-infrastructure              # インフラのレポートがまだ無ければ先にこれ
/architect:generate-infra-code                # -> generated/infrastructure/

# 5. 生成物のドキュメント
/architect:generate-docs

# 6. 設計との適合性を検証し、品質ゲートを実行
/architect:verify-implementation --gate
```

ゲートのステージ 2 と 4 は、足場に次のことを求めます（`rules/delivery/ai-code-quality-gate.md` §Test quality）:

- すべての集約不変条件に、実行済みの jqwik プロパティがあること
- 変更したファイルの行・分岐カバレッジが閾値を満たすこと
- 触れた `domain/` パッケージの PIT ミューテーションスコアが 80 % 以上で、不変条件の行に生存ミュータントがないこと
- `integrationTest` が `TX-` シナリオ（OCC 競合、blind write、Saga 補償）を実 ScalarDB（インプロセス）に対して実行したこと
- `acceptanceTest` が Gherkin シナリオを実行したこと

ゲートとあわせて、`verify-implementation` は、合意したすべてのルールと例がシナリオに届き、すべての不変条件が
プロパティテストに届いているかを確かめます（`tools/lib/example_chain.py`）。途切れた箇所はそれぞれ、要件適合の
`VER-4xx` の指摘になります。

足場はテストファーストでは書かれません。テストとコードは 1 回の生成で同時に出力されます。ゲートは
テスト先行の記録を、その理由つきの `not-applicable` とし、テストが失敗しうることの証拠はミューテーション
スコアです（`rules/delivery/tdd-workflow.md` §5）。テストファーストのコードは、下のバックログ経由の経路から得ます。

コマンドはすべてクリーンなビルド状態から実行します — 何も実行せず exit 0 を返す UP-TO-DATE の
Gradle タスクは、ゲートが最も好む偽の合格です。

各ステップが必要とするのは直前のステップのレポートだけなので、それらが既にあれば途中から入れます。
ここでの出力はすべて `generated/` 配下（git-ignore）で、**再実行で上書き**されます — 手で編集して
育てるコードベースではなく、使い捨ての足場として扱ってください。

レポートツリーを一切使わない近道が2つあります: `/scalardb:build-app`（要件から動く ScalarDB
アプリまで）と `/product:generate-frontend`（UI モックから `generated/frontend/` の React +
Storybook スキャフォールドまで）。

### 6. バックログ経由でのコード配送

再生成する足場ではなく、**レビューしてマージするコード**を作る場合はこちらを使います。
プロジェクトの**実際のソースツリー**に書き込み、Issue ごとにマージ済み PR/MR まで進めます:

```bash
# レポート -> トラッカー上の Epic / Sub-Epic / Issue（作成前に必ず承認を求めます）
/architect:export-backlog --target=github --repo=<owner>/<name>
/architect:export-backlog --target=gitlab --project=<group>/<project>

# Epic 配下の全 Issue を実装 -> レビュー -> [あなたの承認] -> マージ
/architect:deliver-backlog --epic=E1

# 1ステップずつ実行する場合
/architect:implement-backlog I1.2.3     # 作業ブランチ上にコード + ドキュメント
/architect:review-issue I1.2.3          # Epic 全体整合レビュー、ブロッカー自動修正、PR/MR 作成
/architect:merge-issue I1.2.3           # プリフライト + 確認、マージ、ロールアップ
```

`deliver-backlog` は半自律です: 人間のゲート（PR/MR 承認、マージ実行、ブロッカーの判断）で必ず
停止し、`reports/backlog/backlog-manifest.json` から再開します。進捗はトラッカー上に
`status::*` ラベル・進捗コメント・チェックボックスとして現れます — 受入基準は実装・検証された
時点で、親のタスクリストのボックスは子が実際にマージされた時点でチェックされます。

複数人で 1 つの Epic を進めるとき: 各 Issue は着手時に claim されます（トラッカーの assignee と
`claim::<login>` ラベル。他の人が保持する Issue は `--steal` で引き取る）。`--parallel=N` は独立した
Issue をそれぞれの worktree（`--worktree-root`）で実行し、`--integration-branch=<name>` は Epic の
マージを最後の 1 回の承認の後ろにまとめます（`skills/common/backlog-claims.md`）。

**pull request に Claude Ship を使う**（GitHub のみ、既定で ON — `rules/delivery/claude-ship.md`）。
リポジトリごとに一度 `/architect:setup-ship` を実行します。`REVIEW.md`（Code Review が確認する観点。
API 契約・エラー標準・テナント分離モデルから導出）と `.claude/skills/steward/SKILL.md`（PR Steward
のハウスルール）を書き、`--approvals` を付けて課金の確認に同意したときだけ observe モードの
`.claude/approvals.yml` も書きます。これらをデフォルトブランチにマージし、組織の Owner が
Organization settings > Claude Ship でサービスを有効化します（Team / Enterprise プラン）。以後、
`review-issue` は `/steward <番号>` と入力すれば Claude が PR のチェック・コンフリクト・レビュー
コメントを監視できることを案内し、承認ゲートは Code Review の未解決の指摘を表示し、`merge-issue`
は未解決の Important 指摘や失敗している `Claude Approvals` チェックを越えてマージしません。
ゲートは 1 つも減らず、Claude がマージすることもありません。

```bash
/architect:setup-ship                # REVIEW.md と steward のハウスルールを書く
/architect:setup-ship --status       # 設定、このセッションで使える範囲、ファイルの状態
/architect:setup-ship --off          # options.claude_ship: false — プロジェクト単位で OFF
/architect:deliver-backlog --epic=E1 --no-ship     # この実行だけ OFF
```

`/ship` と `/steward` は Claude Code（2.1.330 以降）にしかなく、利用者が入力したときだけ起動します。
Codex、Gemini CLI などのエージェントでは引き継ぎ案内が表示されないだけで、それらが利用者の GitHub
アカウントで開いた pull request にもホスト側のサービスは作用する見込みです（文書化された条件は
GitHub 側のものだけですが、実測はしていません）。

前提: 対象プロジェクトに対して `gh` または `glab` が認証済みであること。

**このパスはテスト駆動です**（`rules/delivery/tdd-workflow.md`）。`export-backlog` は新サービスごとに
`walking-skeleton` Issue を 1 件出して先頭に並べ、`implement-backlog` は振る舞いの単位ごとに
「失敗を確認した `test:` コミット → 通す `feat:` コミット → テストを編集しない `refactor:` コミット」
の順で書きます。外側ループはそのアイテムの Gherkin シナリオ（なければ契約テスト / 不変条件テスト）、
リポジトリポートの裏には in-memory Fake、`Clock` は注入され、ドメインテストは DB を必要としません。
`review-issue` はブロッカーを再現テストのコミットから直します。ゲートはブランチ履歴を読んで
単位ごとの順序を報告するので、「テストがあって通る」が「テストがコードを駆動した」と混同されません。

### 7. 依存バージョンの選択

生成物がバージョンを pin する場面では、生成時にレジストリから最新状況を調べ、安定版かつ EOL でなく
相互に互換なリリースを選びます。決定表は `work/version-decisions.json` に記録されます。
承認するかどうかは選べます:

```bash
/architect:generate-scalardb-code --confirm-versions      # 決定表を提示して確認する
/product:generate-frontend --no-confirm-versions          # 解決した安定版を確認なしで採用
/architect:implement-backlog I1.2.3 --refresh-versions    # キャッシュを使わず再解決
```

プロジェクト単位で一度だけ決めることもできます（`/architect:start` が出力言語と一緒に尋ねます）:

```json
{ "options": { "confirm_versions": true } }
```

未設定の場合、対話実行では確認し、`--auto` では確認せず採用します。

同じ初期化で、どのレポートを平易な **ELI5 の節** で始めるかも尋ねます —— `options.eli5`:
`technical`（エンジニア向けのレポート。既定で、未設定時も同じ）/ `all` / `off`。frontmatter hook が
これを強制し、統合レポートは各文書の節をエグゼクティブサマリに集めます（`rules/reports/eli5-summary.md`）。

## 出力の確認

すべての出力は以下のディレクトリに生成されます：

```
reports/          # 分析・設計ドキュメント（Markdown）
generated/        # 生成コード（Java、K8sマニフェスト等）
work/             # パイプライン状態
```

統合レポート（同じビルドから HTML と Markdown の両方）：
```bash
/architect:report
# -> reports/00_summary/full-report.html
# -> reports/00_summary/full-report.md   （Git ホスティング上でも表示できる。Mermaid はフェンスのまま）
```

レポートの冒頭には、エグゼクティブサマリーが入ります。元になるのは、`reports/review/review-synthesis.json` と
`work/context.md` の Open Questions です。サマリーが読む項目が統合結果に欠けていても、ビルドは成功します。
その場合は、欠けている項目を示す `build-report: warning:` の行が 1 行出力され、対応する欄は `?` になります。
`/architect:review-synthesizer` を実行し直してから `/architect:report` を実行すると、欄が埋まります。

`reports/` 配下をまるごとローカルのドキュメントサイトとして閲覧できます — フェーズごとのサイドバー、
全文検索、Mermaid 描画、OpenAPI/AsyncAPI 仕様の API リファレンス（Blume、Node 22.12 以上）：
```bash
tools/docs-site.sh            # 同期 + dev サーバー起動。reports/ の変更を再同期
```
詳細は docs/docs-site_ja.md を参照。

### 生成されたものを理解する

レポート、レビュー結果、生成コードのどれについても解説を頼めます。まず成果物そのものを説明し、
そのあとで用語の解説、関数のウォークスルー、使われているパターンの解説を提案します：
```bash
/architect:explain reports/review/                                   # 概要のあと、深掘りの選択肢
/architect:explain reports/03_design/aggregates/aggregate-order.md --level=beginner
/architect:explain src/main/java/.../OrderService.java --focus=code --save
```
すべての記述には、**事実**（`path:line` で引用）、**概念**（一般的な知識。典拠になるリポジトリの rule があれば併記）、
**推測**（どのファイルにも書かれていない意図）のいずれかのラベルが付きます。設計とコードの食い違いは、
確認を受け持つスキルの名前と一緒に事実として示し、良し悪しの判定はしません。
`--save` を付けない限り、何も書き込みません。付けると `reports/explanations/` に保存します。
このディレクトリは、product のレポートとドキュメントサイトには取り込まれ、architect のレポートには入りません。

## 8. ScalarDBアプリケーション開発

```bash
# スキーマをインタラクティブに設計
/scalardb:model

# 完全なスタータープロジェクトを生成
/scalardb:scaffold

# 要件からアプリケーション全体を構築
/scalardb:build-app

# ScalarDBの正確性についてコードレビュー
/scalardb:review-code
```

詳細は [ScalarDB開発ガイド](scalardb-development.md) を参照してください。

## 9. ScalarDBへのデータベース移行

```bash
# 統合エントリポイント（データベースを選択）
/architect:migrate-database

# または特定のデータベースに直接移行
/architect:migrate-oracle
/architect:migrate-mysql
/architect:migrate-postgresql
```

前提条件：Python 3.9以上と `pip install python-dotenv pymysql cryptography 'psycopg[binary]' oracledb`（データベースのクライアントプログラムは不要です）

詳細は [データベース移行ガイド](database-migration.md) を参照してください。

## 10. 証拠にもとづくシステム移行

データベースの移行ではなく、テストがほとんどないレガシーシステムを作り直す場合：

```bash
# オフライン段階：振る舞いの発見、ベースライン取得、契約の定義、アダプター生成、
# 同等性の検証、レディネス評価。人のゲートごとに止まる
/architect:migrate-system --legacy=./legacy --target=./target --scope="order handling"

# ウェーブ段階：スキルを 1 つずつ
/architect:design-migration-bridge
/architect:design-data-migration
/architect:design-cutover
/architect:verify-coexistence
/architect:design-replay-shadow

# 移行の現在地と、レガシーシステムを止めてよいか
/architect:plan-decommission --status-only
/architect:plan-decommission
```

判定はすべて、記録された証拠からツールが計算します。本番に対しては何も行いません。
モデルもネットワークも使わずに動きを確かめるには `python3 samples/migration-shop/evaluate.py` を実行します。

詳細は [システム移行ガイド](system-migration_ja.md) を参照してください。

## コードインテリジェンスと MCP サーバー（任意）

解析スキルは、その場にある提供元を通じてコード構造を読み、どれも無ければテキスト検索で進めます
（`skills/common/code-intelligence.md`）。

- **Claude Code のコードインテリジェンス・プラグイン**（対象言語のもの。例:
  `/plugin install jdtls-lsp@claude-plugins-official`、言語サーバー本体は別途 `PATH` に置く）:
  組み込みの `LSP` ツール（定義・参照・実装・呼び出し階層・診断）が有効になります。
  ローカルの Claude Code ではこれを優先します。クラウドセッションでは起動しません。
- **Serena**：同じ問い合わせを MCP サーバーとして提供します。Codex、クラウドセッション、
  プラグインの無い言語、シンボル単位のリファクタリングで使います。運用上の注意:
  - ライセンス: v2 以降、アプリケーション本体は GPL-3.0-or-later（SolidLSP は MIT のまま）。
    独立した MCP サーバーとして動かすことと製品に組み込んで配布することは別なので、
    再配布の前に確認します。
  - v2 の REPL 方式ではなく個別ツール方式を使います。`read_only` は Serena 自身の編集を
    拒否しますが、REPL で実行されたコードによるファイル変更は止めません。
  - 規制の厳しい環境では、Serena と言語サーバーのバージョンを固定し、ファイルシステムと
    ネットワークを絞ったコンテナで動かし、`excluded_tools` でツールを減らし、`.serena/`
    （プロジェクトごとのデータ）をコミットに含めません。
- **Context7**：最新のScalarDBドキュメントの動的取得
