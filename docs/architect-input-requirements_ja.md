# architect プラグイン インプット要件ガイド

`architect` プラグインを動かすときに、**利用者が用意すべき情報**をまとめたリファレンスです。
スキル間で自動生成・自動連携されるファイル（`reports/` 配下の成果物など）は対象外とし、「パイプラインを回すために人間が持ち込む必要がある情報」に絞って記載します。

product プラグインのインプットは [product-input-requirements_ja.md](product-input-requirements_ja.md) を参照してください。

## 共通の原則

- **捏造しない（Never fabricate）**：要件・数値は、入力資料・既存成果物・利用者の回答のいずれかに根拠が必要です。不明な項目は勝手に埋めず、まず**質問されます**。AskUserQuestion で 2〜4 個の候補が選択肢として提示され、選択肢に収まらない回答は自動付与される「Other」から自由入力で答えられます（レイテンシや RPO/RTO などは代表的なレンジを選択肢にし、正確な値は自由入力で受け取ります）。`TBD`（Open Questions）に記録されるのは、保留した項目・その場では答えられない項目・`--auto` で質問されなかった項目だけで、担当者と影響範囲が併記されます。→ [`rules/reports/open-questions.md`](../rules/reports/open-questions.md)
- **ギャップ駆動の対話（gap-driven elicitation）**：提供資料を先に読み込み、資料で埋まらない項目だけを質問します。資料が充実しているほど対話は短くなります。
- **2つの実行モード**：対話モード（既定）と `--auto`（対話をスキップし入力資料・既存成果物のみから生成。質問しないため、不明点は `unasked` 状態の `TBD` として記録され、質問文と提示されたはずの選択肢が残るので、後から対話的に回答できます）。`--auto` は入力が1つも無いとエラーになります。
- **出力言語**：`work/pipeline-progress.json` の `options.output_language`（`en` 既定 / `ja`）で切替。入力そのものの言語は自由（日本語資料でも可）。
- **Claude Ship（GitHub での Backlog Delivery のみ）**：既定で ON。`options.claude_ship`（未設定は `true` / `false`）、実行単位では `--no-ship`。効果を得るために利用者側で必要なもの: GitHub リポジトリ、Owner が Organization settings > Claude Ship でサービスを有効化済みの Claude Team / Enterprise 組織（トークン課金。PR Steward と Approvals は Zero Data Retention・HIPAA 構成・顧客管理鍵の組織では利用不可）、そして `/steward` の引き継ぎ案内には Claude Code 2.1.330 以降のセッションと `gh` 2.63 以降・`git` 2.38 以降。いずれかが欠けてもデリバリーのゲートは従来どおり動き、Codex・Gemini CLI などのエージェントでは引き継ぎ案内だけが出ません（`rules/delivery/claude-ship.md`、`/architect:setup-ship --status`）。
- **ELI5 の節**：技術レポートは平易な `## ELI5` の節で始まる（`rules/reports/eli5-summary.md`）。`options.eli5` で `technical`（既定）/ `all` / `off` を選び、初期化時に出力言語と一緒に尋ねられる。

## 目的とエントリーポイント

**目的**：レガシー刷新 / グリーンフィールド設計 / コンサル成果物の作成。

**エントリーポイントは2系統**あり、必要なインプットが異なります。

- **レガシー分析・刷新**：`/architect:investigate`（既存コードベースの調査から開始）
- **グリーンフィールド設計**：`/architect:define-requirements`（要件定義から開始）
- どちらを使うかを含めて `/architect:start` が対話的に判定します。

## 1. レガシー分析パス（`/architect:investigate` 起点）

| インプット | 必須度 | 内容 |
|-----------|--------|------|
| `target_path`（調査対象コードベースのパス） | **必須** | 解析対象のリポジトリ/ディレクトリ。これが無いと開始できない |
| レガシーシステムを**実行する**手段（`/architect:generate-characterization-tests` 用） | 最初の移行ステップの前に必須 | セッション内でビルドが通り、1 つのシーム（HTTP、CLI、公開関数）を駆動できること。必要な DB は利用可能（`docker-compose`、デーモン）か、**テスト専用**に置換する — テスト依存として追加する H2/SQLite プロファイルであり、`src/main/` の変更ではない — 置換の限界はレポートに記す。ゴールデンマスターは稼働中のコードから記録するため、実行できないシステムからは特性テストは作れない |

| `target_path` の外にある UI ソース（テンプレート、SPA のルート） | 任意 | UI が別リポジトリや別モジュールにある場合に `/architect:analyze-ui` の UI ルートとして渡す。無ければ `target_path` 内から UI を検出する |
| 稼働中の UI（URL と、ログインが必要な画面用の Playwright storage state） | 任意 | `/architect:evaluate-ux` がスクリーンショットと描画後のアクセシビリティ検査で所見を裏づけられる。無ければ UX 評価はコードの静的レビューとなり、その旨を明記する |

> コードベースさえ指定すれば、技術スタック・構造・技術的負債・DDD Readiness の調査が自動で走ります。UI 層があれば `/architect:analyze-ui` と `/architect:evaluate-ux` が画面インベントリと UX 評価を加えます。追加資料は不要ですが、既存設計書があれば後段の `define-requirements` に `--input` で渡せます。

## 2. グリーンフィールド設計パス（`/architect:define-requirements` 起点）

| インプット | 必須度 | 内容 |
|-----------|--------|------|
| 入力資料（`--input=<file\|dir>`） | 推奨 | RFP、議事録、既存設計書、業務フロー図など。テキスト/Markdown/PDF。複数・ディレクトリ指定可 |
| 既存コードベース（`target_path`） | 任意 | ブラウンフィールド的に参照したい既存資産があれば |
| product プラグインの成果物 | 任意（あれば自動連携） | `reports/00_core/` 等 + `work/traceability.json`。存在すれば自動検出され、product→architect ハンドオフとして扱われる |

> 上記が1つも無ければ**対話のみ**で要件定義を進めます（ただし `--auto` と「入力ゼロ」の組み合わせはエラー）。

## 3. 対話で必ず確認される主な項目（グリーンフィールド）

資料で埋まらない部分について、以下5ステージで質問されます（各ステージ最大3問、資料で答え済みの項目は再質問しない）。

| ステージ | 確認内容 |
|---------|---------|
| 1. ビジネスコンテキスト | ビジネス目標、対象業務、ステークホルダー、スコープ（in/out） |
| 2. 機能要件 | 主要業務プロセス、ユースケース、アクター |
| 3. 非機能要件 | 性能（**レイテンシ/スループットの数値目標**）、可用性、RPO/RTO、セキュリティ/コンプライアンス |
| 4. データ & 連携 | データ種別・量、現行/計画中のDB、外部連携、**業務プロセスごとの整合性要件** |
| 5. 制約 | 技術制約（言語/クラウド/既存資産）、チーム、予算、スケジュール |

> **数値目標（レイテンシ、スループット、RPO、RTO）は必ず確認**されます。取得できない場合は「何を答えるべきか」という問いとともに `TBD` として記録されます。

分類のあと、product がまだ扱っていない優先度 High の機能要件ごとに **Example Mapping**（Step 3b）を行います。業務ルールを決め、ルールごとに、受け付けられる具体例と拒否される具体例を 1 つずつ、実際の値で決めます。Mid と Low の要件も扱うかは一度だけ確認されます。`--auto` では High だけを扱い、この質問は `unasked` として記録されます。入力資料にすでに書かれている業務ルールや境界条件（入力チェック、上限、方針）は、一から質問されずに候補として示されるので、資料に含めておくとこの段階が短くなります。決めた例は、下流で Gherkin のシナリオと受け入れ基準になります。

**規約とソフトウェアスタック。** スタイルガイド、命名規則、会社が認めている技術の一覧があれば用意して
ください。`/architect:define-standards --input=<path>` が設計の前に登録します。技術ごとに「必ず使う」か
「選択肢の一つ」かを指定します。バージョンを省いた技術と、何も指定しなかった技術は、最新の安定版を使います。

## 4. Scalar 製品適用判定に関わるインプット

`--no-scalardb` を付けない限り、以下を用いて Scalar 製品の適用可否（業務プロセスごとに ScalarDB / ScalarDB Saga / いずれも不要）が判定されます。

- **業務プロセスごとのトランザクション整合性要件**（Strong / Eventual / Local Tx）— 上記ステージ4で確認。Strong のプロセスは ScalarDB の枝（Microservice Transaction API による 1 フェーズのコード。2PC インターフェイスは 3.19 で非推奨、3.20 で削除）、Eventual のプロセスは ScalarDB Saga の枝（3.20 GA。各ステップに補償が定義できるかで分岐）につながります
- **データに SQL で到達する必要のある他の利用者** — psql / PostgreSQL ドライバー / BI（Cluster 3.20+ の PostgreSQL ワイヤプロトコル）、または同じデータベース上でネイティブ SQL を使い続ける既存 SQL アプリケーション（ScalarDB Native JDBC）。いずれも Apache-2.0 のアクセスパスの選択であり、エディションのアップグレードではありません
- 現行/計画中の DB インベントリ（種類・バージョン・データ量）
- （product 連携時）`tech-stack-fitness.md` の Adopt/Trial/Reject 判定を「事前判断（prior）」として利用

> 適用判定は**推奨**であり、最終決定は `/architect:select-scalardb-edition` / `/architect:start` に委ねられます。

## 5. product → architect の連携（ハンドオフ）

product パイプラインの成果物が存在する状態で `/architect:define-requirements` を実行すると、**自動的に連携モード**になり、以下がインプットとして取り込まれます（再ヒアリングせず確認・拡張する）。

| product 側の成果物 | architect 側での利用 |
|-------------------|---------------------|
| `nfr.md` / `sla.md` | NFR 表（`NFR-` ID をそのまま再利用） |
| `feature-list.md` | 機能要件（`FEAT-` → `FR-` に変換しリンク記録） |
| `bounded-contexts.md` / `ubiquitous-language.md` | コンテキストのスコープ設定・整合性ヒント |
| `scope-definition.md` / `constraints.md` | スコープ |
| `assumptions.md` | Open Questions |
| `tech-stack-fitness.md` | ScalarDB 適用判定の事前判断 |
| `work/traceability.json` | ID トレース（`VIS-`/`NSM-` からの単一トレースチェーンを維持） |

見落としやすい点が 3 つあります。

- **部分実行でもハンドオフは成立します。** `--profile=mvp` は `feature-list.md` と `nfr.md` の前で
  止まりますが、`define-requirements` はどの成果物が見つかり、どれが無かったかを報告し、新規に
  ヒアリングした `FR-` は「新規」として記録します（存在しなかった機能には紐づけません）。
- **Open Questions のストアは 1 つです。** `work/context.md` § Open Questions が全プラグインの質問を
  保持し、`reports/00_requirements/open-questions.md` はそこから描画されます。product が `unasked` で
  記録したエントリを、architect が同じ `OQ-` ID のまま回答します。
- **新しい ID はグラフから採番します。** `NFR-` は `define-nfr` と `define-requirements` の両方が発行
  するため、新規 ID は `work/traceability.json` 内の当該接頭辞の `max + 1` です（design.md §1.5 rule 4）。
  単一のレポートを見て採番してはいけません。

product が意図的に**供給しない**もの — つまりヒアリングで訊かれるもの — は、ビジネスプロセスごとの
確定的なトランザクション整合性分類、物理 DB インベントリ、アクター/ロール/権限マトリクスです
（design.md §1.4）。


> product 側が**意図的に提供しない**項目（業務プロセスごとのトランザクション整合性、物理DBインベントリ、アクター/ロール/権限）は、architect 側の対話で確認されます。

## まとめ（最短で始めるには）

| やりたいこと | 起点コマンド | 最低限用意するもの |
|-------------|-------------|-------------------|
| 既存システムの分析・刷新 | `/architect:investigate <path>` | 対象コードベースのパス |
| 新規システムの要件定義から設計 | `/architect:define-requirements --input=<資料>` | RFP/議事録/設計書 いずれか（無ければ対話のみ） |
| product の成果を実装設計へ引き継ぐ | `/architect:define-requirements` | product パイプラインの成果物一式（自動検出） |

## 既存データベースの単独調査

`/architect:investigate-db-design` にはDDLまたはテキスト設計資料、製品、正確なスキーマ名、資料の基準時点を渡します。既知なら版も指定します。
`/architect:investigate-db-live` には調査を許可された接続プロファイル、対象環境・製品・期待する版・スキーマを渡します。秘密情報はチャットに貼らず、環境変数参照またはWalletを使います。
両スキルともコードベースやScalarDB移行先は不要です。出力は実行ごとに分け、`analyze-data-model` の任意入力として利用できます。

## ScalarDB への SQL 移行

`/architect:design-sql-migration` には棚卸しの対象が必要です。アプリケーションのソースルート（MyBatis のマッパー、JDBC や
Spring JDBC のコード、JPA のリポジトリ）、SQL スクリプト、`investigate-db-design` の実行結果のいずれかを用意します。
推定行数には `investigate-db-live` の実行結果を、存在すれば `design-scalardb` と `select-scalardb-edition` のレポートも
加えます。無い場合は、ScalarDB のエディション（ScalarDB SQL は Enterprise Premium が必要）、ScalarDB の背後のストレージ、
namespace を答えられるようにしておきます。動的 SQL の組み立て方と、アプリ側で書き直すときに移行元の意味をどう保つかの
確認を求められます。固定版の SQLGlot 変換器のために `requirements.txt` をインストールします。
`/architect:implement-sql-migration` には、その実行で検証済みのマニフェスト、マニフェストが引用するソースファイル、
生成するクラスの Java パッケージ、Java 17 と Gradle が必要です。
`/architect:verify-sql-migration` には、**本番以外**（使い捨て・テスト・ステージングの複製）で検証を許可された移行元 DB を
環境変数参照の接続プロファイルで用意し、差分テストには同じデータを持つ ScalarDB を用意します。ScalarDB SQL の文を
比べる場合に限り、ScalarDB Cluster とライセンスが必要です。
golden 検証は、ビルドした生成モジュール（Java 17 と Gradle）で実行するため、アプリ側の読み取りを実装しておく必要があります。
JPQL、動的 SQL、バインド変数付きの読み取りは、そのままでは移行元 DB で実行できません。文ごとに次の具体化を確認できるように
しておきます。証明されるのは、確認した 1 通りだけです。

- 具体的な SELECT 1 文
- 動的 SQL のどの分岐を通すか
- パラメータの値
