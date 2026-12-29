# Nexus Architect スキルリファレンス

スキルはプラグインの名前空間で呼び出します：`/nexus:start`（全体の入口）、
`/product:skill-name`（プロダクトの方向性）、`/architect:skill-name`（システムアーキテクチャ）、
`/scalardb:skill-name`（ScalarDB 開発）、`/infra:skill-name`（マルチクラウド インフラ）。
本書では入口を最初に、次に architect スキルをまとめ、続いて ScalarDB 開発、データベース移行、
マルチクラウド インフラ、プロダクトの方向性の順に掲載します。

各パイプラインの実行前に用意すべきインプットは、
[product インプット要件ガイド](product-input-requirements_ja.md) と
[architect インプット要件ガイド](architect-input-requirements_ja.md) を参照してください。

## ワークフローの入口

どの種類の作業もこの1コマンドから始められます。作業の目的、どこまで進めるか、どの領域を深掘りするかを
選択式で確認し、計画（`work/workflow-plan.json`）を提示して承認を得てから、以下のスキルを計画の順に
実行します。目的・終点・深掘り領域の定義はデータです：`skills/common/workflow-goals.json`。
詳しくは [ワークフロー入口ガイド](workflow-entry_ja.md) を参照してください。
分析後の追加レビューには [複数の AI による独立レビュー](orchestration_ja.md) を利用できます。

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/nexus:start` | inherit | ツールキット全体の入口：選択式の3ラウンド（目的／起点・終点・深掘り領域／計画の承認）のあと、計画が挙げる product・architect・infra・scalardb のスキルを順に実行する。承認済みの計画は質問を繰り返さずに再開する（--goal、--until、--focus、--replan）。ユーザーが入力して起動する。ユーザー入力でしか起動できないスキルのステップは、コマンドを提示して引き継ぐ |
| `/nexus:orchestrate` | sonnet | CLI または Orca で既存レポートをレビュー。Orca では分析、設計、質問の集約、独立レビュー、回数を限定した修正と承認付きの実装引き渡しも可能 (--reviewers, --via, --phase, --assign, --profile, --scope, --jobs, --max-revisions, --auto-edit, --retries, --fallback, --name, --interval-minutes, --runs, --tick, --lang, --timeout, --resume, --run, --answers, --proposals, --repo, --stage, --issue, --approve) |
| `/nexus:retrospective` | sonnet | 監査履歴・再発・証拠の網羅率を集計し、次の改善と停止条件を提示。 |

## オーケストレーション

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:start` | inherit | インタラクティブにシステム分析と設計を開始。依頼文からプロファイル（--profile）と深度（--depth）を提案する |
| `/architect:pipeline` | sonnet | 自動パイプライン実行（--profile、--depth、--resume-from、--rerun-from、--revise、--delegate、--skip-{phase}、--no-scalardb、--lang）。最後に、例のマップの状態と DDD → BDD → TDD の連鎖の次のコマンドを示す |

## 要件定義

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:define-requirements` | opus | 要件定義: FR/NFR 分類、データ・トランザクション要件、ScalarDB 適用判定、product が扱っていない `FR-` ごとの Example Mapping（`reports/00_requirements/examples/` に `RULE-`/`EX-`）（greenfield パスの起点。--input、--auto、--no-scalardb をサポート） |

## 調査

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:investigate` | sonnet | 技術スタック、構造、技術的負債、DDD準備度調査 |
| `/architect:investigate-security` | sonnet | OWASP Top 10、アクセス制御評価 |
| `/architect:investigate-db-design` | sonnet | DDL・設計資料からのDB調査。製品別アダプタ、出典、ER図 |
| `/architect:investigate-db-live` | sonnet | Oracle/PostgreSQL/MySQLのディクショナリと既存統計の調査 |

## 分析

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:analyze` | opus | ユビキタス言語、アクター、ドメインマッピング |
| `/architect:analyze-data-model` | sonnet | データモデル、DB設計、ER図 |
| `/architect:analyze-ui` | sonnet | 既存 UI 解析: 画面の入力・出力・操作・アクセス制御、部品、機能、画面層に埋もれた業務ロジック、デザイントークン（DTCG） |

## 評価

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:evaluate-mmi` | sonnet | MMI 4軸定性評価 |
| `/architect:evaluate-ddd` | sonnet | DDD 12基準3層評価 |
| `/architect:evaluate-ux` | sonnet | 既存 UI の UX 指数: ヒューリスティック、WCAG 2.2、効率、一貫性、ナビゲーション。`--base-url` で実画面の証拠を追加 |
| `/architect:integrate-evaluations` | sonnet | MMI+DDD統合、改善計画 |

## 設計

| コマンド | モデル | 条件 | 説明 |
|---------|-------|------|------|
| `/architect:map-domains` | opus | - | ドメイン分類、BC マッピング |
| `/architect:redesign` | opus | - | 境界づけられたコンテキストの再設計・コンテキストマップ・後続の設計スキルが追記する ADR ログ（`reports/03_design/adr/`） |
| `/architect:create-domain-story` | opus | オプション | ドメインストーリーテリング: ドメインごとの業務プロセスを可視化。`--mode=event-storming` でフローを Process Modeling EventStorming として進行 |
| `/architect:design-aggregate` | opus | オプション | 境界づけられたコンテキストごとの戦術モデル: 集約ルート・内部エンティティ・値オブジェクト・具体例付き不変条件・コマンド/イベント/ファクトリ/仕様・ルートごとのリポジトリを、トランザクションが書き込む単位として設計。加えてイベントから導出するドメインイベントカタログ（`reports/03_design/domain-event-catalog.json`）。両プラグインの例のマップ（`02_spec/examples/`、`00_requirements/examples/`）を不変条件の候補として読む |
| `/architect:design-state-machine` | opus | オプション | アグリゲートごとの状態遷移モデル: 状態・ガード付き遷移・空欄のない状態×イベント行列・各遷移の整合性クラスを対話的に構築 |
| `/architect:design-microservices` | opus | - | ターゲットアーキテクチャ |
| `/architect:select-scalardb-edition` | sonnet | ScalarDB | エディション選択 |
| `/architect:design-scalardb` | opus | ScalarDB | スキーマとトランザクション設計（Saga 参加者の適性評価を含む） |
| `/architect:design-scalardb-analytics` | sonnet | Analytics Option | ScalarDB Analytics（Apache Spark）による分析基盤の設計: 構成要素、データカタログ、分析側から読める範囲の制約 |
| `/architect:design-data-layer` | opus | ScalarDB以外 | 汎用DB設計 |
| `/architect:design-api` | opus | - | surface ごとに REST/GraphQL/hybrid/gRPC/AsyncAPI を選択し、共通の検証可能な契約を生成 |
| `/architect:design-graphql` | opus | GraphQL/hybrid | Spring GraphQL SDL、field coordinate resolver 契約、認可、batch、query governance、transport 設計 |

## 実装

手動拡張ティア — `/architect:pipeline` では実行**されません**。設計フェーズ完了後に、下記の順で
個別に呼び出します。出力先は `generated/` 配下（git-ignore、再実行で上書き）。

| コマンド | モデル | 前提 | 説明 |
|---------|-------|------|------|
| `/architect:design-implementation` | opus | `reports/03_design/` | 実装仕様 — API レイヤー（Controller/DTO/バリデーション/マッパー、トランザクション境界、認可の実施点）＋サービス、リポジトリ、VO。`--layering=clean` でクリーンアーキテクチャ命名（Use Case / Interactor / Presenter、`usecase/` パッケージ）を記録し、以降のコード生成がそれに従う |
| `/architect:generate-test-specs` | sonnet | `reports/06_implementation/` | BDD/契約/ユニット/プロパティ/統合/性能テスト仕様 — `aggregate-manifest.json` があれば不変条件ごとに 1 プロパティ。例のマップから `@RULE-` / `@EX-` タグ付きの `Rule:` / `Scenario:` |
| `/architect:generate-characterization-tests` | sonnet | `reports/before/{project}/`（レガシーパス） | 稼働中のレガシーシステムから記録したゴールデンマスターテスト — モジュール・シームごと、非決定的フィールドはマスク、`@KnownDefect` マーカー付き。移行計画の各ステップをゲートする安全網 |
| `/architect:discover-behaviors` | sonnet | `reports/before/{project}/`（レガシーパス） | 移行前にレガシーシステムの振る舞いを洗い出す — すべての入口の棚卸し（版つきの分母）、根拠箇所・依存・リスク・情報源どうしの矛盾・判定表・シナリオ候補を持つ `BHV-` の振る舞い、そして計測した抜け（未観測・未カバー・読めなかった情報源）（`rules/migration/system-migration.md`） |
| `/architect:capture-baseline` | sonnet | `reports/10_migration/behavior-catalog.json`（discover-behaviors） | 移行ベースラインの取得 — 隔離してリセットできる環境で、時計と採番を固定したうえで各シナリオ候補をレガシーシステムに 2 回実行し、応答・エラー・DB の変化・トランザクション結果・副作用を記録する。マスクは指名された人が承認したものだけ。実行できなかったケースと再現しなかったケースは別に数え、レガシーが動かなければ「観測済みベースライン」とは言わない（`rules/migration/system-migration-verification.md` §10） |
| `/architect:define-behavioral-contracts` | opus | `reports/10_migration/behavior-catalog.json`（discover-behaviors）、`reports/03_design/target-architecture.md` | ターゲットが果たすべきことと、レガシーの各振る舞いの行き先を決める — 実例マップと受け入れシナリオを引き写した、技術に依存しない `BCT-` の契約。ターゲットのサービスへの多対多の `MAP-` マッピングと処遇（維持・改善・廃止・未決）。`FR-` / `RULE-` / `EX-` / `AGG-` / `STM-` へのリンク。行き先のない振る舞いと、由来のないターゲット機能の件数。変更には指名された責任者が必要で、内容を変えた契約は未検証に戻る（`rules/migration/system-migration-verification.md` §11） |
| `/architect:generate-migration-adapters` | sonnet | `reports/10_migration/behavioral-contracts.json`、`behavior-mappings.json`（define-behavioral-contracts） | 検証用アダプタの生成 — 契約から導いた、技術に依存しない語彙（操作・状態・副作用・エラー分類）と、システムごとの宣言的な `ADP-` アダプタ（HTTP・CLI・データベース）。リセット・準備・実行・観測の 4 操作を持ち、同じシナリオをレガシーとターゲットの両方で実行できる。アダプタにできるのは名前の付け替え・型変換・コードの読み替えだけで、計算や観測の取りこぼしはできない。本番と実際の外部送信は既定で拒否。認証情報は `${env:NAME}` で渡す（`rules/migration/system-migration-verification.md` §12） |
| `/architect:verify-behavioral-equivalence` | sonnet | `reports/10_migration/behavioral-contracts.json`、`approved-deviations.json`、`migration-adapters.json` | 差分検証 — `VRF-` のケースごとに、同じシナリオをアダプタ経由でレガシーとターゲットの両方で実行し、応答・状態・エラー・トランザクションの結果・副作用を比べる。値は完全一致、識別子は使われ方の一貫性で対応づけ、行は個数まで比較し、順序つきの副作用は並びで比較、不変条件はシステムごとに検査する。判定は `equivalent`・`approved_change`・`mismatch`・`not_observed`・`blocked` の 5 つ。差分を許すのは、両側の値を明記した承認済みの逸脱だけ。結果は、入力・ビルド・契約の改訂とひも付いた証跡として残る（`rules/migration/system-migration-verification.md` §13） |
| `/architect:assess-migration-readiness` | sonnet | `reports/10_migration/behavior-catalog.json`、`behavioral-contracts.json`、`migration-verification.json` とその証跡 | カバレッジと準備ゲート — 成果物から導出して版管理する分母を 11 の次元（入口・ルール・判定・状態・データ・トランザクション・副作用・エラー・並行・時間・権限）で数える。リスクで重み付けしたカバレッジでは、ブロック・未観測・古い結果・未実行はすべて未検証として扱う。レガシーとの一致、承認済みの要求、不変条件は別々に報告する。ゲートは 9 つの基準を機械的に判定し、記録済みの比較を保存された観測結果から計算し直す。しきい値はスキルが提案し、指名された人が承認する。不明点は常に一覧に残る（`rules/migration/system-migration-verification.md` §14） |
| `/architect:migrate-system` | opus | レガシーシステムのソース。契約フェーズ以降は移行先の設計またはソース | 証跡にもとづくシステム移行の入口 — `discover-behaviors` → `capture-baseline` → `define-behavioral-contracts` → `generate-migration-adapters` → `verify-behavioral-equivalence` → `assess-migration-readiness` を依存順にインラインで実行する。実行状態（`work/migration-run.json`）は `tools/lib/migration_run.py` が管理するイベントログで、中断したフェーズは再開し、フェーズ実行の外で入力が変わったフェーズとその下流は古い（stale）扱いになる。4 つの人による承認ゲート（`catalog_review`、`contract_approval`、`adapter_review`、`readiness_decision`）は、名前のある人の判断があったときだけ記録する。`--dry-run` は計画を表示するだけで何も書かない。オフライン段階のみ（`rules/migration/system-migration-verification.md` §15） |
| `/architect:design-migration-bridge` | opus | `reports/10_migration/behavior-catalog.json`、`behavior-mappings.json`、移行先の設計 | 共存設計 — 状態グループ、それらをまたぐレガシーのトランザクション、シーム（API・UI・バッチ・メッセージ・DB 直接アクセス）と各シームのブリッジ、移行ウェーブを設計する。すべてのウェーブが、各状態グループの書き込み担当、各シームのルーティング、前提条件、中止基準、ロールバックを明記する。書き込みを行うシームを割合でルーティングすることはない。両側に分かれたトランザクションには扱い方と前提の記述が要る。ブリッジは検証用アダプタと兼用しない。安全に分割できない場合は理由を付けて 1 ウェーブにする（`rules/migration/system-migration-stages.md` §16） |
| `/architect:design-data-migration` | opus | `reports/10_migration/behavior-catalog.json`、`migration-adapters.json`、あれば `migration-waves.json` | データ移行の設計 — 一貫したスナップショットとそのウォーターマーク、順序と冪等キーを持つ変更キャプチャ、ID の対応付け、項目ごとの変換と小数の桁数、削除の扱い、スキーマのずれ（停止か隔離のどちらかで、無視はない）、遅延の上限、レコード単位と集計単位の照合を設計する。設計は `tools/lib/migration_reconcile.py` でサンプルの変更ストリームに適用して確かめる（再配信、順序の入れ替わり、削除後の遅延更新、スキーマのずれ、精度）。両者は同じウォーターマークでだけ比較し、それ以外は `inconclusive` になる。スキーマと SQL は `/architect:migrate-database` と SQL 移行スキルを再利用する（`rules/migration/system-migration-stages.md` §17） |
| `/architect:design-cutover` | opus | `reports/10_migration/migration-waves.json`、あれば `data-migration.json` と DR・セキュリティ設計 | ウェーブごとのカットオーバー手順書 — 順序付きの手順（書き込み停止、ドレイン、照合、フェンス、所有権の移譲、経路切替、観察）にそれぞれ担当・確認方法・中止手順を付け、RPO/RTO、引き返せなくなる点、ターゲット書き込みの前後それぞれのロールバックを定める。オフライン・テスト・ステージング環境でのリハーサルのログを `tools/lib/migration_cutover.py` が検査する（二重の書き手、失われた書き込み・重複した書き込み、ドレインと照合の前の所有権移動、飛ばされた手順、回復されていない障害）。判定は検証のたびにログから再計算される。承認には `happy_path` と `failure_during_transfer` の合格したリハーサルが要り、ターゲット書き込み後のロールバックは専用のリハーサルに合格したときだけ主張できる。本番では何も実行しない（`rules/migration/system-migration-stages.md` §18） |
| `/architect:verify-coexistence` | sonnet | `reports/10_migration/migration-waves.json`、`behavior-catalog.json`、`behavioral-contracts.json`、あれば `cutover-runbook.json` | 共存検証 — 新旧両システムが並行して動く間に成り立つべき不変条件（合計の保存、上下限、一意性、参照、古い読み取りの禁止、効果がちょうど一度）を、常時・収束時間内・最終状態のいずれかで検査する。ウェーブごとに、旧→新と新→旧の呼び出し、カットオーバー時点で処理中の操作、重複・順序入れ替わりのイベント、古い読み取り、依存先の停止のシナリオを用意し、必要に応じてリトライ・並行更新・権限・障害回復を加える。E2E テストはプロジェクトのテストツリーに書き、出力されたトレースを `tools/lib/migration_coexistence.py` が判定する。シナリオの主題を含まないトレースは `inconclusive` になる。全シナリオの最新の実行が合格したときだけウェーブは進行可能となり、そうでないウェーブのカットオーバー手順書を承認すると検証が失敗する。本番では実行しない（`rules/migration/system-migration-stages.md` §19） |
| `/architect:design-replay-shadow` | opus | `reports/10_migration/behavior-catalog.json`、`migration-adapters.json`、あればセキュリティ設計 | 記録/リプレイとシャドーテストの設計 — 承認されサニタイズされた業務シーケンスの取得（対象、サンプリング、機微な項目ごとの規則、保持期間、アクセス権）を、初期状態のバージョン・時計・ウォーターマークとともに定め、隔離したターゲットでリプレイする。任意で、専用のデータベース・トピックと本番の送信先ごとの代替シンクを持ち外向き通信を拒否するシャドーへのトラフィック複製を設計する。`tools/lib/migration_replay.py` は取得ファイルを資格情報・メールアドレス・カード番号・未サニタイズ項目について検査し、実行結果を到着順ではなく因果関係で比較し、本番へ何かを届けた実行を不合格にする。開始状態の違い、制御されていない時計、上限を超える遅延、外向き通信の未観測は `inconclusive` になる。このスキル自体は取得も複製もしない（`rules/migration/system-migration-stages.md` §20） |
| `/architect:plan-decommission` | opus | `reports/10_migration/` のコア成果物と `migration-readiness.json`、あればウェーブ・カットオーバー・共存検証・データ移行の成果物 | 移行ステータスと廃止計画 — `tools/lib/migration_status.py` が実行状態・進捗レジストリ・すべての移行成果物から計算するダッシュボード（振る舞いと未知事項、承認済みの変更、証拠の経過日数、レディネス、各ウェーブの手順書・リハーサル・共存状態、照合の遅延、リプレイ実行）を、各数値の根拠となる証拠と古くなった項目の一覧とともに示す（`--status-only` はここで終わる）。続いて運用保証（SLO、DR、セキュリティ、受け入れ）と、レガシーシステムごとの廃止計画（利用者とその調査方法、保持、アーカイブとリストア試験、アクセス権の取り消し、ロールバックの判断、リスク、手作業の手順）を作る。ゲートは、稼働中の利用者、未解決の重大リスク、保持・ロールバック判断の欠落、リストアされていないアーカイブ、満たされていない運用保証、ready でないアセスメントで止まる。記名のサインオフは、その根拠が変わると無効になる。何も削除しない（`rules/migration/system-migration-stages.md` §21） |
| `/architect:generate-scalardb-code` | opus | `reports/06_implementation/` + `scalardb-schema.md` | Spring Boot + ScalarDB コード生成 — `domain/` と `infrastructure/` に加え、不変条件ごとの具体例テストとプロパティテストを担当 |
| `/architect:generate-api-code` | opus | `api-specifications/` + `api-layer-spec.md` | OpenAPI 契約から API レイヤーを生成 — `operationId` と 1:1 の Controller、スキーマ制約から導出した Bean Validation 付き DTO、マッパー、RFC 9457 ハンドラ、`api-contract-map.json` |
| `/architect:generate-graphql-code` | opus | GraphQL 仕様 + `api-layer-spec.md` | Spring GraphQL API レイヤー — resolver binding、DTO/mapper、security/context、DataLoader、error、query limit、統合 contract map |
| `/architect:generate-contract-tests` | sonnet | `api-contract-map.json` + `contract-test-specs.md` | 実行可能な契約テスト（既定は swagger-request-validator + `@WebMvcTest`、Schemathesis / Pact / ArchUnit はオプトイン） |
| `/architect:generate-acceptance-tests` | sonnet | `bdd-scenarios/` + `api-layer-spec.md` または `repository-interfaces-spec.md` | Gherkin シナリオ（`RULE-`/`EX-` タグ付き）の Cucumber-JVM ステップ定義 — API 経由または Fake 上のアプリケーションサービス経由で駆動し、アイテムが着地するまで `@wip`。ATDD の外側ループとステージ 4 の `acceptanceTest`。網羅の記録に対して例の連鎖検査を実行する |
| `/architect:generate-infra-code` | sonnet | `reports/08_infrastructure/` | K8s/Terraform/Helm コード生成 |
| `/architect:generate-docs` | sonnet | 生成・実装済みコード | 生成・実装済みコードの README と `docs/`（コード生成の後、および implement-backlog の Step 5b で実行） |
| `/architect:verify-implementation` | opus | 生成・実装済みコード＋設計 | 設計 ↕ コードの適合性検証（契約・トランザクション・セキュリティ・要件の4軸）。`--gate` で8段階の AI コード品質ゲートを実行（implement-backlog の Step 5c）。例の連鎖検査のエラーは `VER-4xx` の指摘になる |
| `/architect:design-sql-migration` | opus | アプリケーションコード / SQL ファイル / `investigate-db-*` の実行結果 + `design-scalardb` | SQL → ScalarDB 移行設計 — 全文の棚卸し（MyBatis、JDBC、JPA、SQL ファイル、DDL、ビュー、ルーチン）、分析したキー・ストレージ・エディション・推定行数を与えた同梱の SQLGlot 変換器の実行、文ごとに検証済みの経路を `sql-migration-manifest.json` に記録（アプリケーションが ScalarDB Native JDBC でネイティブ SQL のまま使い続ける文の `native_jdbc` 経路を含む）。 ScalarDB の PostgreSQL ワイヤプロトコル（ScalarDB 3.20+）経由で PostgreSQL の SQL のまま実行する `postgres_sql` も選べる（移行元が PostgreSQL のとき最初に提示。`--postgres-sql=cluster\|standalone` で既定のルートになる） |
| `/architect:implement-sql-migration` | sonnet | `sql-migration-manifest.json` | `generated/sql-migration/` に Gradle モジュールを生成 — ScalarDB SQL、スキーマ、取得と H2 の実行計画、Core API インターフェース、結果を変えないための注意を持つアプリ側の雛形。変換結果の食い違いやソースの変更を拒否するオフラインゲート付き。 `postgres_sql` では各文の PostgreSQL テキスト（移行元が PostgreSQL 以外なら sqlglot で書き換え）、フロントエンドの接続テンプレート、フロントエンドが PostgreSQL と異なる点の文ごとのチェックリストを生成 |
| `/architect:verify-sql-migration` | sonnet | 生成した移行モジュール + 許可された本番以外の移行元 DB | アプリ側の読み取りは golden 検証、実行計画 / ScalarDB SQL の経路は差分テストで確認し、検証状態をマニフェストに記録。 `postgres_sql` の文はフロントエンド経由（`--postgres-profile`）の差分テストで確認 |

## バックログ配送

レポートをトラッカーの作業アイテムに変換し、マージ済みコードまで進めます。上記のコード生成スキルと
違い、この経路は**マージ対象のコードをプロジェクトの実ソースツリー**に書き込みます（`generated/`
ではありません）。`gh` / `glab` の認証が必要です。

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:export-backlog` | opus | レポート → GitLab / GitHub 上の Epic（What/Why）/ Sub-Epic（What/Key Results）/ Issue（How）。レビュー優先の計画 + 承認ゲートを経て冪等に作成。新サービスごとに `walking-skeleton` Issue を 1 件、順序の先頭に。受入基準は、フィーチャーまたは要件の例のマップの `RULE-` |
| `/architect:deliver-backlog` | sonnet | Epic 配下の Issue ごとに 実装 → レビュー → 承認 → マージ を統括。`backlog-manifest.json` から再開し、人間のゲートで必ず停止。各 Issue を claim（tracker の assignee と `claim::<login>` ラベル、この checkout の `claims.json`）し、他の人が保持する Issue は `--steal` がなければ飛ばし、利用者があきらめた Issue は release、`--parallel` では独立した Issue を各自の worktree で実行、`--integration-branch` で Epic をまとめる |
| `/architect:implement-backlog` | sonnet | 1アイテムを Epic 整合的に作業ブランチ上でテストファーストで実装 — 単位ごとに `test:`（失敗を確認）→ `feat:` → `refactor:`、外側ループはアイテムのシナリオ（`rules/delivery/tdd-workflow.md`）。Step 5b で `generate-docs` を実行してドキュメントを同じ PR/MR に載せ、Step 5c で品質ゲートを実行。先に Issue を claim（tracker にもミラー）し、`--worktree-root` では Issue 専用の worktree で作業 |
| `/architect:review-issue` | opus | Epic 全体の整合レビュー、ブロッカー自動修正ループ（回数上限あり。各修正は再現テストの後にコミット）、PR/MR 作成と承認への引き継ぎ |
| `/architect:merge-issue` | opus | マージ前プリフライトと明示的な確認、マージ、Issue クローズ、Sub-Epic/Epic へのロールアップ。Issue の claim と tracker ラベルを release し、worktree を削除（未コミットの作業があれば拒否） |
| `/architect:capture-followup` | sonnet | デリバリー中に発見した後続タスクをキューに捕捉し、承認後に対応中の Sub-Epic/Epic へ紐付く Issue として起票(`F` 番台のマニフェストノード) |
| `/architect:setup-ship` | sonnet | GitHub リポジトリを Claude Ship（Code Review・PR Steward・Claude Approvals）向けに整える: プロジェクトの設計から `REVIEW.md` と `.claude/skills/steward/SKILL.md` を導出し、`--approvals` 指定かつ課金の確認後に限り observe モードの `.claude/approvals.yml` を書く。`--status` は設定とファイルの状態を表示、`--off` / `--on` は `options.claude_ship`（既定は ON）を書く。ファイルを書くだけで、コミット・プッシュ・GitHub 設定は行わない。どのランタイムでも動く（`rules/delivery/claude-ship.md`） |
| `/architect:report-backlog-status` | haiku | バックログデリバリーのターミナルダッシュボード: Epic/Sub-Epic/Issue ツリーにデリバリー状態と I/R/M ステージを表示、トラッカー同期と次コマンド生成のアクションメニュー付き(`tools/backlog-status.sh` をラップ) |

進捗はトラッカー上に `status::*` ラベル・進捗コメント・チェックボックスとして反映されます
（受入基準は実装・検証時、親のタスクリストのボックスは子のマージ時）。

## レビュー

| コマンド | モデル | IDプレフィックス | 説明 |
|---------|-------|----------------|------|
| `/architect:review-consistency` | sonnet | CON- | 構造的一貫性 |
| `/architect:review-scalardb` | sonnet | SDB- | ScalarDB制約 |
| `/architect:review-data-integrity` | sonnet | DIN- | データ整合性（ScalarDB以外） |
| `/architect:review-operations` | sonnet | OPS- | 運用準備状況 |
| `/architect:review-risk` | opus | RSK- | 分散システムリスク |
| `/architect:review-api-security` | opus | ASEC- | OWASP API Security Top 10、テナント分離、トランザクション境界のセキュリティ。`--mode=code` で実装済みソースに対して再実行 |
| `/architect:review-business` | sonnet | BIZ- | ビジネス要件 |
| `/architect:review-synthesizer` | sonnet | SYN- | 統合と品質ゲート |
| `/architect:revise-design` | opus | — | レビューが不合格のあと、各指摘を edit・run・decision・external に仕分け、設計書をその場で直し、指摘が求めるスキルを実行して、レビューをやり直す（--rounds、--delegate） |
| `/architect:validate-design` | sonnet | — | 設計の正本・依存先・審査範囲をローカルで照合。 |
| `/architect:resolve-decisions` | sonnet | — | 未決の質問・重複・衝突を整理し、根拠付きの推奨案を作成。 |
| `/architect:review-failure-scenarios` | sonnet | — | 書込み失敗・終了不能・再試行・手動運用の抜けを検査。 |
| `/architect:reconcile-findings` | sonnet | — | 監査指摘の継続・再発・解消根拠とIssue・PRの関係を照合。 |
| `/architect:collect-evidence` | sonnet | — | 保守・テスト・実測・運用承認の記録と期限・対象を確認。 |

## インフラストラクチャ

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:design-infrastructure` | opus | K8s、IaC、マルチ環境 |
| `/architect:design-security` | sonnet | 認証、オブジェクトレベル認可、テナント分離、シークレット管理、OWASP API Security Top 10 マッピング |
| `/architect:design-scalardb-access-control` | opus | ScalarDB のアカウント・ロール・権限（RBAC）、必要な場合の行単位 ABAC、エンドユーザーごとに行を絞る OIDC トークンのクレーム、適用 SQL の生成と検証ケース |
| `/architect:design-observability` | sonnet | モニタリング、トレーシング、アラート |
| `/architect:design-disaster-recovery` | sonnet | RTO/RPO、バックアップ、DR |

## レポート

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:report` | haiku | HTML と Markdown の統合レポート（`full-report.html` + `full-report.md`。モデルが書き起こすのではなく `tools/build-report.py` が生成） |
| `/architect:review-report` | sonnet | 生成された HTML レポートの品質レビュー（完全性、スコア精度、Mermaid 構文） |
| `/architect:render-mermaid` | haiku | Mermaid から PNG/SVG + 構文修正 |
| `/architect:estimate-cost` | sonnet | インフラ、ライセンス、運用コスト |
| `/architect:estimate-token-cost` | sonnet | エージェント実行のトークン使用量と USD コスト（事前見積り、実績で校正） |
| `/architect:estimate-effort` | sonnet | 納品までの人の工数。要件（COSMIC 機能規模）、既存分析（移行ステップ）、設計（要素数）のいずれかから、low / typical / high をコンテキスト別・活動別に算出し `EST-` ID で記録（`rules/delivery/effort-estimation.md`） |
| `/architect:estimate-backlog` | sonnet | バックログ Issue ごとの時間（類似の完了実績、なければ設計要素から）、Epic 集計、週次スループットのモンテカルロによる完了予測。トラッカーへの書き込みは承認後のみ |
| `/architect:estimate-ai-effort` | sonnet | コーディングエージェントで構築した場合の同じ見積もり。活動別・コンテキスト別の楽観 / 標準 / 悲観と、人の時間の行き先（手作業、指示、レビュー、手直し）。実測されるまでは仮定値 |
| `/architect:collect-delivery-metrics` | haiku | GitHub（`gh`）/ GitLab（`glab`）のマージ済み PR / MR を作業項目ごとの記録に正規化: 担当者、サイクルタイム、記録時間、規模、見積もり、エージェント関与（`tools/lib/delivery_metrics.py`） |
| `/architect:analyze-estimate-variance` | sonnet | 見積もりと実績の乖離をメンバー別・作業種別・エージェント有無別に分析: 同種作業での得意不得意、見積もり精度、見積もりスキルが適用する実測係数（`tools/lib/estimate_variance.py`） |
| `/architect:report-token-cost` | haiku | 記録済み実績コストのターミナルレポート（既定は対話型2ペインダッシュボード/10秒間隔・上ペインで選択、下ペインに詳細やセッションログ、`--once` 単発、`--follow` ストリーム、`--session=ID` 単一セッション+ログ、`--since`、`--breakdown=tokens\|cost`（ダッシュボードは内訳列を既定で `$` 表示、`b` で切替）、`--ascii`（グリフ欠落で文字化けする端末向けの ASCII 描画）、`--ambiguous-width=2`（East Asian Ambiguous 文字を2桁で描画する端末向けの幅補正）、`--debug`、`--md`、`--json`） |
| `/architect:report-status` | haiku | パイプライン進捗のターミナルダッシュボード: フェーズツリーに状態(完了後に上流が更新されたフェーズは `stale`)・宣言出力の充足度・稼働中ハートビート・未充足の依存・フェーズ別コストを表示、次コマンド生成のアクションメニュー、Claude への質問キー、`Tab` で4つのビュー（Product / Architect / Code Generation / Backlog Delivery）を巡回(`tools/nexus-status.sh` をラップ)。別画面の orchestration で担当別の進捗、失敗、取得済みの費用を表示。 |

## ユーティリティ

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/architect:init-output` | haiku | 出力ディレクトリの初期化 |
| `/architect:define-standards` | sonnet | 会社・プロジェクトのコーディング規約、命名規則、ソフトウェアスタック（技術ごとに必須か選択可、バージョンは任意）を文書またはヒアリングから登録する。より適したものがあれば助言し、採否を確定する（`rules/delivery/engineering-standards.md`） |
| `/architect:update-knowledge` | haiku | OKF ナレッジバンドルの取得・更新（`tools/update-okf-bundle.sh` をラップ。フラグなし=存在保証、`--latest`=最新を取得、`--status`=解決パス・コミット・収録バージョンを表示、`--bundle=scalardb\|k8s-tf`=対象バンドルの選択。`scalardb` はバージョン固定の ScalarDB/ScalarDL/ScalarDB Saga バンドル、`k8s-tf` は同梱の Kubernetes/Terraform 基盤バンドルで、`--latest` は公開されている上流を `knowledge/okf-k8s-tf-upstream/` に収集し、再確認待ちの文書を列挙する） |
| `/architect:revise-knowledge` | opus | 再確認待ちの k8s-tf バンドル文書を公開されている上流と照合し、古くなった設計指針を改訂する（モデルを使わない週次更新 `.github/workflows/refresh-okf-k8s-tf.yml` が行わない判断の工程）。`--no-collect` を付けない限り先に収集する。`--doc=<path>` で対象を絞る（複数指定可）。`--dry-run` は対象と理由の表示のみ。対象実装の層は書き換えない |
| `/architect:doctor` | haiku | インストールとプロジェクトの健全性: プラグインが checkout（`--checkout` か自動検出）と同じ版で有効か、フックが登録されガードされているか、環境（Python 3.9 以上、`requirements.txt` のパッケージ、Node と `mmdc`、スキル一覧の予算。いずれも警告のみ）、2 つの知識バンドルが存在し pin され新鮮か、プロジェクトのレイアウト・レジストリ・Open Questions ストア・監査ログ・学習ルール・claim・規約ストアが読めるか、レジストリの `target_path` 配下で 20 ファイル以上ある言語ごとにコードインテリジェンスの提供元（言語サーバー付きの Claude Code LSP プラグイン、または Serena MCP）があるか（警告のみ）（`tools/doctor.sh` をラップ。書き込みはしない） |
| `/architect:explain` | sonnet | 生成された成果物（architect・product のレポート、生成コード、UI モック、フロントエンド）を、ファイルを根拠に事実・概念・推測を分けて解説する。求めに応じて用語の解説、関数のウォークスルー、使われているアーキテクチャパターン・実装パターンの解説を `--level=beginner\|intermediate\|expert` に合わせて行う。`--focus` で特定の話題から始め、`--save` で解説を `reports/explanations/` に保存する。それ以外は読み取り専用 |
| `/architect:portable-python` | sonnet | Python をネイティブの Windows・macOS・Linux 向けにレビューする。`--mode=fix` では実ソースツリーをテストファーストで移植可能にする。サポート契約（`--os`、`--python`、なければ engineering standards、それもなければ 3 つの OS すべて）、ファイルと行ごとの指摘と影響する OS、誰も実行していない OS を `not-run` のまま残す証拠表を出力する。`rules/delivery/python-portability.md` を適用し、Python が対象のときは実装・レビュー・検証のスキルも同じルールを読む |

## ScalarDB開発

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/scalardb:model` | sonnet | インタラクティブスキーマ設計ウィザード（キー、インデックス、データ型） |
| `/scalardb:config` | sonnet | 設定ファイルジェネレーター（6つのインターフェース組み合わせ） |
| `/scalardb:scaffold` | sonnet | 完全なスタータープロジェクトジェネレーター |
| `/scalardb:error-handler` | sonnet | 例外処理コードジェネレーターおよびコードレビューア |
| `/scalardb:crud-ops` | sonnet | CRUD API操作パターンガイド |
| `/scalardb:jdbc-ops` | sonnet | JDBC/SQL操作パターンガイド |
| `/scalardb:local-env` | sonnet | Docker Composeローカル環境セットアップ |
| `/scalardb:docs` | sonnet | ScalarDBドキュメント検索 |
| `/scalardb:build-app` | sonnet | ドメイン要件から完全なアプリケーションを構築 |
| `/scalardb:review-code` | sonnet | Javaコードレビュー（16のチェックカテゴリ） |
| `/scalardb:migrate` | sonnet | 移行アドバイザー（Core/Cluster、CRUD/JDBC、1PC/2PC） |

詳細な使い方は [ScalarDB開発ガイド](scalardb-development.md) を参照してください。

## データベース移行

| コマンド | モデル | データベース | 説明 |
|---------|-------|------------|------|
| `/architect:migrate-database` | sonnet | すべて | 統合移行ルーター（DBタイプを自動検出） |
| `/architect:migrate-oracle` | sonnet | Oracle | フルパイプライン：スキーマ抽出、分析、AQ統合、SP/トリガー変換 |
| `/architect:migrate-mysql` | sonnet | MySQL | フルパイプライン：スキーマ抽出、分析、SP/トリガー変換 |
| `/architect:migrate-postgresql` | sonnet | PostgreSQL | フルパイプライン：スキーマ抽出、分析、PL/pgSQL変換 |

詳細な使い方は [データベース移行ガイド](database-migration.md) を参照してください。データベースではなく
システム全体の移行（`/architect:migrate-system` とウェーブスキル）は
[システム移行ガイド](system-migration_ja.md) を参照してください。

## マルチクラウド インフラ

すべてのスキルは `/infra:skill-name` として呼び出します。architect パイプラインとは別の
プラグインです。`/architect:design-infrastructure` が設計パイプラインの1フェーズとして
論理的なインフラを決めるのに対し、これらのスキルは AWS / Azure / GCP の具体構成を
4環境（local / test / staging / production）にわたって決定・構築します。すべての主張は
モデルの記憶ではなく同梱の OKF `okf-k8s-tf` バンドル（@rules/knowledge/okf-k8s-tf-bundle.md）に
根拠を置きます。

| コマンド | モデル | 説明 |
|---------|-------|------|
| `/infra:start` | sonnet | トリアージとルーティング：バンドル解決、`stale_after` 鮮度チェック、対象環境とクラウドの確定、設計 / 実装 / レビューへの委譲 |
| `/infra:design` | opus | 要件からの構成設計 — 責任分界（1リソース1オーナー）、L1〜L4 の層別設計、環境マトリクス、digest 単位の昇格経路、ADR。コードは書かない |
| `/infra:implement` | sonnet | Terraform / Kubernetes マニフェスト / Helm values / Kustomize overlay / GitLab CI を、バージョン固定・秘密情報非露出のうえ実在のインフラリポジトリへ書き込む |
| `/infra:review` | opus | IaC・設計書レビュー — 所有権の重複、image digest の断絶、秘密情報の露出を最優先で確認し、マルチクラウド観点と環境パリティ観点を必ず含める |

`/architect:generate-infra-code` が `generate` フェーズとして `generated/` に雛形を出力するのに
対し、`/infra:implement` はプロジェクト実体のインフラリポジトリへマージ対象のコードを書きます。

## プロダクトの方向性

すべてのスキルは `/product:skill-name` として呼び出します。プロダクトのビジョンから
SLA/非機能要件までを導出する検証駆動パイプラインで、システム実装設計へは
`/architect:define-requirements` へ handoff します。フェーズ順と
`mvp`/`core-only`/`ux-to-spec`/`full` プロファイルは
`skills/product/common/skill-dependencies.yaml` に定義されています。

| コマンド | モデル | フェーズ | 説明 |
|---------|-------|---------|------|
| `/product:start` | inherit | オーケストレーション | プロダクト方向性設計を対話的に開始。依存順でパイプラインを実行し、最もリスクの高い前提でゲートする。UI モックの後に選択式の `generate-frontend` ステップ（React + Storybook 生成）を提示する（`--auto`、`--profile`、`--frontend`/`--no-frontend`、`--lang`） |
| `/product:init-output` | sonnet | オーケストレーション | プロダクト出力ツリー、`work/pipeline-progress.json`、`work/traceability.json` を初期化 |
| `/product:define-vision` | opus | 1. プロダクトコア | プロダクトコア（Vision/Mission/Values）を Product Vision Board と PR-FAQ として定義 |
| `/product:name-product` | opus | 1. プロダクトコア | プロダクトをアクロニムとして命名 — 各文字が英単語の頭文字になる短く発音可能なアルファベット名を作り、名前自体が Vision/ポジショニングに根ざした価値フレーズに展開される。候補を絞り込み 1 案を推奨（任意・`full` に含む） |
| `/product:define-success-metrics` | opus | 1. プロダクトコア | 1 つの North Star Metric と 3〜5 個の入力指標 |
| `/product:research-landscape` | opus | 1. プロダクトコア | 市場・競合リサーチ：市場規模（TAM/SAM/SOM）、トレンド、Kano 分類 |
| `/product:design-revenue` | opus | 1. プロダクトコア | 収益・ビジネスモデルと再計算可能な便益評価テンプレート |
| `/product:define-scope` | sonnet | 1. プロダクトコア | 制約を正規化しプロダクトスコープ（対象/対象外）を決定 |
| `/product:estimate-effort` | sonnet | オンデマンド | 構想段階の工数: スコープ項目ごとに参照クラス、Tシャツサイズ、三点見積もりで規模を付け、×0.25〜×4 の幅つきの人月に集計して RICE の Effort に戻す |
| `/product:validate-assumptions` | opus | ゲート | 最もリスクの高い前提を抽出し、最も安価な検証と Go/No-Go を付与（再実行可能） |
| `/product:generate-persona` | opus | 2. UX 基盤 | Jobs-to-be-Done に紐づくペルソナ（ジョブストーリー + ペルソナカード） |
| `/product:map-journey` | sonnet | 2. UX 基盤 | カスタマージャーニーをステージ × レイヤーのグリッドで作成（接点、行動、感情） |
| `/product:design-positioning` | opus | 2. UX 基盤 | ポジショニング（Dunford 5 要素キャンバス）、接点 × デバイス × タイミングのマトリクス |
| `/product:create-domain-story` | opus | 2. UX 基盤 | ペルソナ起点のドメインストーリーテリング（アクター=ペルソナ、活動=ジャーニー順のジョブストーリー）。UI モックが描画する軸（オプション）。`--mode=event-storming` で Process Modeling EventStorming として進行 |
| `/product:design-system` | opus | 2. UX 基盤 | 独立管理のデザインシステムを構築または `--import`（DTCG トークン + コンポーネント + ガイドライン）。UI モックのスタイルを規定（オプション、単独実行可） |
| `/product:generate-ui-mock` | sonnet | 3. UX → 仕様 | ドメインストーリーに駆動され、デザインシステムでスタイルされた主要画面のナビゲート可能な UI モック（各活動 → 1 画面、ストーリー順のクリック可能なフローとして連結） |
| `/product:define-features` | sonnet | 3. UX → 仕様 | UI モックからフィーチャーを抽出（各画面アクション → Command/フィーチャー）。ジャーニー段階をバックボーン、MoSCoW 帯をリリーススライスとするユーザーストーリーマップとして配置 |
| `/product:example-map` | opus | 3. UX → 仕様 | フィーチャーごとの Example Mapping — 業務ルール（`RULE-`）、境界の両側を示す具体例（`EX-`）、未決の問いを `OQ-` として記録し、Gherkin・集約の不変条件・バックログの受入基準へ流す（オプション）。記録の前に例の連鎖検査を実行する |
| `/product:define-data-model` | opus | 3. UX → 仕様 | UI モックとフィーチャーからデータモデルを 2 パスで導出（明示 → 暗黙） |
| `/product:generate-frontend` | sonnet | 3. UX → 仕様 | UI モック + デザインシステムから実行可能な React + Storybook フロントエンドを生成（Atomic Design、トークンスタイリング、react-router）— 選択式、spec フェーズ末尾 |
| `/product:map-domains` | opus | 4. ドメイン & API | フィーチャー/エンティティを境界づけられたコンテキストへ抽象化（DDD 戦略的設計）。`--mode=event-storming` で境界を Big Picture EventStorming の対話から発見し `reports/03_domain/event-timeline.md` に記録 |
| `/product:design-api` | opus | 4. ドメイン & API | 論理 API を 3 つの API-Led レイヤーで設計（System/Process/Experience） |
| `/product:design-sla` | sonnet | 5. 品質 & 非機能 | サービスごとの SLI/SLO/SLA とエラーバジェット |
| `/product:define-nfr` | sonnet | 5. 品質 & 非機能 | SLO を測定可能な非機能要件へ変換（可用性、レイテンシ p95/p99 など） |
| `/product:design-architecture` | opus | 4/5. 統合 | 全体アーキテクチャ図（構成/クリティカルパス/デプロイ）＋ 技術適合度評価（Kong / ScalarDB / ScalarDB Analytics / ScalarDB Saga / ScalarDL）と採用/条件付/不採用の根拠 |
| `/product:review` | opus | R. レビュー & レポート | プロダクト成果物をレビュー（整合性、トレーサビリティ、拡張性、戦略） |
| `/product:report` | sonnet | R. レビュー & レポート | 成果物を 1 つの自己完結型 HTML レポートとその Markdown 版に統合（冒頭に検証ステータス） |
| `/product:report-status` | haiku | R. レビュー & レポート | プロダクトパイプライン進捗のターミナルダッシュボード: フェーズツリーに状態(完了後に上流が更新されたフェーズは `stale`)・宣言出力の充足度・ゲート判定と未検証の前提・フェーズ別コストを表示、次コマンド生成のアクションメニュー付き(`tools/nexus-status.sh` をラップ) |
| `/product:adapt-change` | opus | 6. 適応 | 再伝播エンジン：変化から影響範囲を算定し、影響を受けるスキルのみ再実行 |

## 呼び出しシグネチャ

各コマンド自身のフラグ一覧。出典は各 `SKILL.md`（正本）で、シェルツールをラップするコマンドについては
そのツールの引数パーサと `tools/docs_consistency.test.py` が突き合わせています。記載がないコマンドは
引数を取りません。

このブロックが**列挙しないもの**が2つあります。ターミナル系コマンド（`report-status`、
`report-backlog-status`、`report-token-cost`）は表示系フラグを `tools/nexus-status.sh` /
`tools/token-cost-report.sh` にそのまま渡します — `--live`/`--watch[=SEC]`、`--plugin`、`--width`、
`--color`/`--no-color`、`--glyphs`、`--debug`、コストレポートではさらに `--currency`、`--fx`、
`--top`、`--log-tail`。定義元はツール側なので、最新の一覧は `--help` で確認してください。もう1つは
移行ルーター配下のネストされたスキル（`skills/architect/migration/migrate-oracle/…`）で、ルーターがパス参照で読むため
スラッシュコマンドではなく、ここにシグネチャはありません。

```text
# Workflow entry
/nexus:start [target_path] [--goal=new-system|improve-system|migrate-system|infrastructure|scalardb-app] [--until=<name>] [--focus=<areas>] [--replan]
/nexus:orchestrate <review|analysis|schedule|questions|rerun|audit|triage|repair|compare|history|delivery|status> <project_dir> [--reviewers=<names>] [--via=cli|orca] [--phase=<name>] [--assign=<phase>:<agent>] [--profile=balanced|speed|quality|cost] [--scope=investigate|analysis|design|review|full-design] [--lifecycle] [--jobs=1|2|3] [--max-revisions=0|1|2|3] [--auto-edit] [--retries=0|1|2] [--fallback=<phase>:<agent>] [--name=<schedule>] [--interval-minutes=<minutes>] [--runs=<count>] [--tick] [--lang=en|ja] [--timeout=<seconds>] [--resume=<id>] [--run=<id>] [--answers=<file>] [--proposals=<file>] [--force=<phase|all>] [--interactive] [--baseline=<id>] [--finding=<key>] [--max-rounds=1|2|3] [--candidate=<id>] [--format=json|text] [--design-only] [--local-usage=<coordinator>] [--repo=<owner/name>] [--stage=prepare|backlog|implement|test|pr|publish|ci] [--evidence=<file>] [--issue=<id>] [--approve=<digest>]
/nexus:retrospective <project_dir>

# Orchestration & setup
/architect:start [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings]
/architect:pipeline [target_path] [--profile=full|enterprise|poc|analysis] [--depth=minimal|standard|comprehensive] [--no-learnings] [--skip-{phase}] [--resume-from=<phase-name>] [--rerun-from=<phase-name>] [--revise[=<rounds>]] [--delegate=<name>] [--analyze-only] [--no-scalardb] [--lang=en|ja]
/architect:init-output [project_name] [--reset]
/architect:define-standards [project_dir] [--input=<path>] [--layer=project|company] [--store=<path>] [--show]
/product:start [target] [--auto] [--profile=mvp|core-only|ux-to-spec|full] [--frontend|--no-frontend] [--import=<path>] [--lang=ja|en]
/product:init-output [project_name] [--reset]

# Requirements, investigation, analysis, evaluation
/architect:define-requirements [target_path] [--input=<file|dir>] [--auto] [--workshop] [--no-scalardb]
/architect:investigate [target_path]
/architect:investigate-security [target_path]
/architect:investigate-db-design [input_path] [--product=<id>] [--schema=<name>] [--target-id=<id>] [--version=<version>] [--lang=ja|en]
/architect:investigate-db-live [--profile=<path>] [--lang=ja|en]
/architect:analyze [target_path]
/architect:analyze-data-model [target_path]
/architect:analyze-ui [target_path] [--ui-root=<path>] [--auto]
/architect:evaluate-mmi [target_path]
/architect:evaluate-ddd [target_path]
/architect:evaluate-ux [--base-url=<url>] [--storage-state=<path>] [--confirm-versions|--no-confirm-versions] [--auto]
/architect:integrate-evaluations

# Design
/architect:map-domains
/architect:redesign
/architect:create-domain-story [--domain=<name>] [--mode=story|event-storming] [--auto]
/architect:design-aggregate [--aggregate=<name>] [--context=<name>] [--auto] [--workshop] [--lang=en|ja]
/architect:design-state-machine [--aggregate=<name>] [--auto] [--workshop] [--lang=en|ja]
/architect:design-microservices
/architect:select-scalardb-edition
/architect:design-scalardb
/architect:design-scalardb-analytics
/architect:design-data-layer
/architect:design-api
/architect:design-graphql [--service=<name>] [--lang=en|ja]
/architect:design-implementation [--layering=ddd|clean]
/architect:design-infrastructure
/architect:design-security
/architect:design-scalardb-access-control
/architect:design-observability
/architect:design-disaster-recovery

# Code generation & verification
/architect:generate-test-specs
/architect:generate-characterization-tests [target_path] [--scope=module|service|repo] [--module=<name>] [--out=<path>] [--seam=http|cli|function|db] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:discover-behaviors [target_path] [--scope=<path>] [--logs=<path>] [--dry-run] [--auto] [--lang=en|ja]
/architect:capture-baseline [target_path] [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:define-behavioral-contracts [--behaviors=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-migration-adapters [--system=legacy|target|both] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-behavioral-equivalence [--cases=<ids>] [--dry-run] [--auto] [--lang=en|ja]
/architect:assess-migration-readiness [--dry-run] [--auto] [--lang=en|ja]
/architect:migrate-system [--legacy=<path>] [--target=<path>] [--scope=<text>] [--dry-run] [--auto] [--lang=en|ja]
/architect:design-migration-bridge [--dry-run] [--auto] [--lang=en|ja]
/architect:design-data-migration [--dry-run] [--auto] [--lang=en|ja]
/architect:design-cutover [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-coexistence [--wave=WAV-id] [--dry-run] [--auto] [--lang=en|ja]
/architect:design-replay-shadow [--dry-run] [--auto] [--lang=en|ja]
/architect:plan-decommission [--status-only] [--system=DCM-id] [--auto] [--lang=en|ja]
/architect:generate-scalardb-code [--confirm-versions|--no-confirm-versions]
/architect:generate-api-code [--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-graphql-code [--service=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-contract-tests [--service=<name>] [--out=<path>] [--stack=default|schemathesis|pact|archunit] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-acceptance-tests [--service=<name>] [--feature=<id>] [--driver=api|application] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:generate-infra-code [--confirm-versions|--no-confirm-versions]
/architect:generate-docs [target] [--scope=changed|service|repo] [--source-root=<path>] [--readme-only] [--issue=<id>] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-implementation [target_path] [--service=<name>] [--scope=changed|service|repo] [--source-root=<path>] [--gate] [--item=<backlog-id>] [--auto] [--lang=en|ja]
/architect:design-sql-migration [target_path] [--source=oracle|postgres|mysql] [--app-root=<path>] [--sql-file=<path>] [--db-run=<path>] [--live-run=<path>] [--edition=community|enterprise_standard|enterprise_premium] [--storage=jdbc|cassandra] [--namespace=<name>] [--native-jdbc=postgresql|mysql|mariadb|sqlserver|oracle] [--postgres-sql=cluster|standalone] [--auto] [--lang=en|ja]
/architect:implement-sql-migration [target_path] [--out=<path>] [--package=<java.package>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:verify-sql-migration [target_path] [--mode=golden|difftest|all] [--id=<SQM-###>] [--source-profile=<path>] [--scalardb-properties=<path>] [--postgres-profile=<path>] [--fetcher=core|jdbc] [--out=<path>] [--auto] [--lang=en|ja]

# Review
/architect:review-consistency
/architect:review-scalardb
/architect:review-data-integrity
/architect:review-operations
/architect:review-risk
/architect:review-business
/architect:review-api-security [--mode=design|code] [--source-root=<path>] [--scope=changed|service|repo]
/architect:review-synthesizer
/architect:revise-design [target_path] [--rounds=<n>] [--delegate=<name>]
/architect:validate-design <project_dir>
/architect:resolve-decisions <project_dir>
/architect:review-failure-scenarios <project_dir>
/architect:reconcile-findings <project_dir>
/architect:collect-evidence <project_dir>
/architect:review-report

# Backlog delivery
/architect:export-backlog [--target=gitlab|github] [--project=<path>|--repo=<owner/name>] [--group=<gitlab-group>] [--dry-run] [--update] [--lang=en|ja]
/architect:deliver-backlog [--epic=<id>] [--issue=<id>] [--from=implement|review|merge] [--parallel=N] [--steal] [--worktree-root=<path>] [--integration-branch=<name>] [--auto] [--yes-pr] [--yes-merge] [--max-fix-rounds=N] [--export] [--no-ship] [--dry-run] [--lang=en|ja]
/architect:implement-backlog [item] [--epic=<id>] [--build-context] [--review-epic[=<id>]] [--out=<path>] [--worktree-root=<path>] [--integration-branch=<name>] [--steal] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--dry-run] [--auto] [--lang=en|ja]
/architect:review-issue [item] [--epic=<id>] [--max-fix-rounds=N] [--base=<branch>] [--no-fix] [--dry-run] [--auto] [--yes-pr] [--no-ship] [--lang=en|ja]
/architect:merge-issue [item|mr|pr] [--strategy=merge|squash|rebase] [--delete-branch] [--integration-branch=<name>] [--yes-merge] [--no-ship] [--dry-run] [--auto] [--lang=en|ja]
/architect:capture-followup [title] [--parent=<local_id|#iid>] [--from=<file|issue-ref>] [--queue-only] [--flush] [--dry-run] [--auto] [--yes-issues] [--lang=en|ja]
/architect:setup-ship [--approvals] [--review-only] [--status] [--on] [--off] [--dry-run]
/architect:report-backlog-status [--once] [--no-sync] [--exec] [--epic=<id>] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]

# Reporting, cost & status
/architect:report
/architect:render-mermaid [target_path]
/architect:estimate-cost
/architect:estimate-token-cost [target_path]
/architect:estimate-effort [--stage=auto|requirements|legacy|design|migration] [--scope=<context|service>] [--auto] [--lang=ja|en]
/architect:estimate-backlog [--epic=<id>] [--write-tracker] [--dry-run] [--auto] [--lang=ja|en]
/architect:estimate-ai-effort [--estimate=<EST-id>] [--auto] [--lang=ja|en]
/architect:collect-delivery-metrics [--repo=<path>] [--provider=auto|github|gitlab] [--since=YYYY-MM-DD] [--limit=N] [--assume-human]
/architect:analyze-estimate-variance [--members=<file.json>] [--min-n=N] [--since=YYYY-MM-DD] [--no-calibrate] [--lang=ja|en]
/architect:report-token-cost [--once] [--follow] [--session=ID] [--since=7d] [--breakdown=tokens|cost] [--ascii] [--ambiguous-width=2] [--md] [--json] [--lang=ja|en]
/architect:report-status [--once] [--view=product|architect|codegen|backlog|orchestration] [--run=<id>] [--local-usage=<coordinator>] [--group=core|extension] [--phase=<name>] [--exec] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]
/architect:update-knowledge [--latest] [--status] [--bundle=<name>]
/architect:revise-knowledge [--no-collect] [--doc=<path>] [--dry-run]
/architect:doctor [project_dir] [--checkout=<path>]
/architect:explain [target] [--focus=overview|terms|code|patterns|all] [--level=beginner|intermediate|expert] [--save] [--lang=en|ja]
/architect:portable-python [target_path] [--mode=review|fix] [--os=<list>] [--python=<range>] [--scope=changed|repo] [--out=<path>] [--auto] [--lang=en|ja]
/product:report [--auto] [--lang=ja|en]
/product:report-status [--once] [--phase=<name>] [--exec] [--json] [--md] [--ascii] [--ambiguous-width=2] [--lang=ja|en]

# Multi-cloud infrastructure
/infra:start [target] [--env=<env>] [--cloud=<cloud>]
/infra:design [target] [--env=<env>] [--cloud=<cloud>] [--auto]
/infra:implement [target] [--env=<env>] [--cloud=<cloud>] [--auto]
/infra:review [target] [--env=<env>] [--cloud=<cloud>] [--round=<n>]

# Database migration
/architect:migrate-database
/architect:migrate-oracle
/architect:migrate-mysql
/architect:migrate-postgresql

# ScalarDB development
/scalardb:model
/scalardb:config [--confirm-versions|--no-confirm-versions]
/scalardb:scaffold [--confirm-versions|--no-confirm-versions]
/scalardb:error-handler
/scalardb:crud-ops
/scalardb:jdbc-ops
/scalardb:local-env [--confirm-versions|--no-confirm-versions]
/scalardb:docs
/scalardb:build-app [--confirm-versions|--no-confirm-versions]
/scalardb:review-code
/scalardb:migrate [--confirm-versions|--no-confirm-versions]

# Product direction
/product:define-vision [target] [--input=<file|dir>] [--auto] [--lang=ja|en] [--no-research]
/product:name-product [target] [--input=<file|dir>] [--count=N] [--style=acronym|initialism|hybrid] [--seed=<letters|word>] [--auto] [--lang=ja|en]
/product:define-success-metrics [--auto] [--lang=ja|en]
/product:research-landscape [target] [--input=<file|dir>] [--auto] [--lang=ja|en] [--no-research]
/product:design-revenue [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:define-scope [--constraints=<file|text>] [--input=<file|dir>] [--auto] [--workshop] [--lang=ja|en]
/product:estimate-effort [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:validate-assumptions [--auto] [--workshop] [--lang=ja|en]
/product:generate-persona [--input=<file|dir>] [--auto] [--lang=ja|en]
/product:map-journey [--auto] [--lang=ja|en]
/product:design-positioning [--auto] [--lang=ja|en]
/product:create-domain-story [--persona=<PER>] [--job=<JOB>] [--domain=<CTX>] [--mode=story|event-storming] [--auto] [--lang=ja|en]
/product:design-system [--name=<id>] [--import=<path>] [--fidelity=lo|mid] [--auto] [--lang=ja|en]
/product:generate-ui-mock [--fidelity=lo|mid] [--auto] [--lang=ja|en]
/product:define-features [--auto] [--lang=ja|en]
/product:example-map [--feature=<FEAT>] [--auto] [--lang=ja|en]
/product:define-data-model [--auto] [--lang=ja|en]
/product:generate-frontend [--design-system=<name>] [--out=<path>] [--confirm-versions|--no-confirm-versions] [--refresh-versions] [--auto] [--lang=ja|en]
/product:map-domains [--mode=derive|event-storming] [--auto] [--lang=ja|en]
/product:design-api [--auto] [--lang=ja|en]
/product:design-sla [--auto] [--lang=ja|en]
/product:define-nfr [--auto] [--lang=ja|en]
/product:design-architecture [--auto] [--lang=ja|en]
/product:review [--auto] [--lang=ja|en]
/product:adapt-change --change="<text>" [--type=constraint|market|competitor|tech|regulation] [--auto] [--lang=ja|en]
```
