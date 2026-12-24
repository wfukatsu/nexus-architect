# 変更履歴

Nexus Architect の主な変更点を記録します。

書式は [Keep a Changelog](https://keepachangelog.com/ja/1.1.0/) に基づき、
バージョニングは [セマンティック バージョニング](https://semver.org/lang/ja/) に従います。
バージョン番号は `.claude-plugin/marketplace.json` のプラグインごとのバージョンを指し、
5 つのプラグイン（`nexus`・`product`・`architect`・`scalardb`・`infra`）は同一の番号で一括リリースされます。

## [1.6.0] - 2026-12-25

Orca を使う場合、回答を反映した設計の差分、独立レビューで確認できた範囲、引き渡しの判断に使う証跡を追跡できるようになりました（#553）。

### 追加

- `/nexus:orchestrate questions --interactive` で優先度の高い質問から回答し、中断したところから再開できます。`rerun` のプレビューでは、変更の影響を受ける工程、再利用できる成果物、送信する資料を確認できます。詳しくは `docs/orchestration_ja.md` を参照してください。
- `compare --design-only` では設計同士を比較できます。独立監査同士の比較では指摘の解消を裏付ける引用を確認でき、`triage` では文書修正、スキルの再実行、人の判断に対応を振り分けます。`tools/nexus-status.sh` はレビューの確認範囲、意見の相違、未回答数、モデル別の利用量を表示します。
- `delivery` の読み取り専用の 3 段階（`backlog`、`publish`、`ci`）で、Issue の階層、テスト、レビュー、既存 PR、ジョブ結果を対象リポジトリとコミットに照らして確認できます。必要な記録と承認を `docs/orchestration-evidence.md` にまとめました。

### 修正

- `tools/orchestration/consistency.py` で認証主体、再送、流量制限の設計の食い違いを検出し、復旧時間が許容停止時間を超える場合に警告します。解消の根拠が不足する過去の指摘は未検証として残します。
- 承認済みの Issue の要件が変わると、変更前の証跡では引き渡しを進められません。任意のローカル利用量照合では、実行情報が一致する Antigravity の最終結果から不足分を補い、提供元の料金を保持します。欠損が残る場合の総額は不明と表示します。

## [1.5.0] - 2026-12-24

Orca で設計全体を独立レビューし、人の承認を経てバックログ作成から PR レビューまで引き渡せるようになりました（#538）。

### 追加

- `/nexus:orchestrate questions` は全工程の重複質問を元の ID を保ったまままとめ、`--answers` で回答を反映します。`audit` は成果物ごとに実際の作成者を除いてレビューを割り当てます。`--max-revisions` で修正と再レビューの回数を制限できます。手順は `docs/orchestration_ja.md` にあります。
- `delivery` は全問回答済みでレビューに指摘や制約が残っていない場合、専用の Git worktree を用意します。`prepare`、`implement`、`test`、`pr` の各段階で既存の Architect スキルに引き渡し、PR レビュー前に送信先と対象 Issue・コミットのテスト合格記録を照合します。Issue 登録、プッシュ、PR 作成には人の承認が必要です。
- `--scope=investigate` で調査工程だけを使った動作確認ができます。定期実行で失敗が確認された回は、`schedule --resume` のプレビューを再承認すると、完了済みの回を重複実行せずに再開できます。

### 修正

- 全13工程の設計では、コスト優先でも調査結果、統合改善計画、データ層設計が必要な担当に届きます。各工程の成果物を確定する前に相互参照を検査し、`tools/validate-cross-references.py` は文書内で明示した Markdown ファイルの略記を認識します。
- ワーカーが完了した後に検査で不合格になった試行も、ローカル記録と照合できた利用量をダッシュボードに表示します。再試行には検査ツールの生の出力を含めず、エラーの種類を伝えます。Claude Code と Codex の単体確認方法を `docs/orchestration_ja.md` に追記しました。

## [1.4.0] - 2026-12-24

Orca で分析から API、データ層、セキュリティ、インフラの設計まで分担し、失敗した工程の再試行や回数を限定した定期実行も指定できるようになりました（#536）。

### 追加

- `/nexus:orchestrate analysis <project> --via=orca --scope=full-design` で全13工程を実行できます。API 仕様を検査し、セキュリティ設計に渡したファイルを個別に記録します。既定の6工程と Claude Code・Codex の単体利用は従来どおりです。手順は `docs/orchestration_ja.md` にあります。
- `--retries` と `--fallback=工程:担当` で、失敗が確定した工程の再試行と担当の切り替えを指定できます。`/nexus:orchestrate schedule` で実行回数と間隔を設定し、`--tick` でローカルのスケジューラーと連携できます。毎回、承認済みの入力と照合し、ワーカーの終了が不明なときは停止します。
- `tools/nexus-status.sh` のオーケストレーション表示に `--local-usage=<coordinator>` を追加しました。指定時だけ Claude Code と Codex のローカル利用記録を照合し、Claude の参考額とプロバイダーが返した金額を分けて表示します。
- GitHub の macOS ランナー不足で未割り当てのジョブがあるとき、リリース担当者は `tools/release_macos.py` で同一コミットをローカル検証し、結果を記録できます。

### 修正

- `tools/validate-openapi-contract.py` と `tools/validate-cross-references.py` が、従来の番号付き識別子と文書で規定した URI 形式の両方でエラー定義を照合できるようになりました。API 仕様の再試行時には、ワーカーの生の出力を転送せずに検査項目を伝えます。

## [1.3.0] - 2026-12-23

Orca で分析結果を引き継ぎ、ドメイン再設計、別の担当によるレビュー、必要に応じた修正と再レビューまで進められるようになりました（#534）。

### 追加

- `/nexus:orchestrate analysis` の `--profile=balanced|speed|quality|cost` で標準・速度優先・品質優先・コスト優先のいずれかを選び、`--jobs=1|2|3` で同時実行数の上限を指定できます。各担当に渡すソースとレポートはプレビューで確認できます。詳細は `docs/orchestration_ja.md` と `tools/orchestration/profiles.py` を参照してください。
- `--scope=design` で境界づけられたコンテキストの設計書とコンテキストマップを作成します。`--scope=review` を選ぶと、設計者とは別の担当がこの 2 件をレビューします。`--max-revisions` の既定値は 0 で、1〜3 を指定するとその回数を上限に文書を修正し、再レビューします。重大な指摘や人の判断を要する事項があれば自動修正を停止します。`tools/orchestration/design_review.py` が原本と各修正版を分けて保存します。
- `/architect:report-status --view=orchestration --once` で担当別の進捗、失敗、利用実績を確認できます。過去の実行は `--run=<id>` で選べます。`tools/nexus-status.sh` はトークン数や費用を取得できなかった場合にその旨を表示します。

### 変更

- `tools/orchestration/handoff.py` が引用をレポートの原文と照合し、未解決の質問、判断の根拠、レポート間の依存関係を後続の担当に引き継ぎます。旧バージョンの実行記録は引き続き `status` で参照できます。以前の分析に新しい引き継ぎ形式を適用するには、プレビューから新しく開始してください。
- 既定の実行範囲は従来どおり分析 6 フェーズです。Claude Code 単体と Codex 単体での使い方も変わりません。

## [1.2.0] - 2026-12-23

ローカルの Orca を使って、Architect の分析 6 フェーズを Claude Code、Codex、Antigravity で分担できるようになりました（#531）。

### 追加

- `/nexus:orchestrate analysis <project> --via=orca` で、Architect の分析プロファイルを深さ `minimal` で実行します。`--assign=analyze:codex` のようにフェーズごとに担当を変更でき、レポートの言語は `--lang=ja` または `--lang=en` で指定できます。MMI 評価と DDD 評価を並列に進め、両方が完了すると評価の統合とドメイン分析を並列に実行します。使い方は `skills/nexus/orchestrate/SKILL.md` と `docs/orchestration_ja.md` にあります。
- `tools/orchestration/analysis.py` で、送信対象の Git 管理下のソースファイル、機密情報の検出で伏せた行、各フェーズの担当をプレビューできます。自動検出には限界があるため、選択したサービスへの送信を承認する前にファイルの一覧と内容を確認してください。
- `tools/orchestration/runner.py` がフェーズごとにレポートを検証し、`work/orchestration/<id>/output/` に保存します。`status` で進捗を確認でき、失敗が確定した場合は入力を変えずに `--resume=<id>` で完了分を残して再開できます。既存のレポートは保持され、Claude Code 単体、Codex 単体、独立レビューの使い方も変わりません。

## [1.1.0] - 2026-12-23

既存レポートの独立レビューを追加し（#530）、Windows と Python の互換性を改善しました（#510、#523、#526、#527）。プロパティテストの実行記録と依存関係の検証を見直し（#528）、インフラの参照資料も更新しました（#508、#529）。

### 追加

- `/nexus:orchestrate review` で、分析や設計が終わったレポートを Claude Code、Codex、Antigravity に送ってレビューできます。各 CLI を直接使う方法とローカル Orca を使う方法があります。送信対象を確認して承認し、`status` で進捗を確認できます。再試行は失敗した担当だけが対象です。元のレポートとゲート判定は変わりません。使い方は `docs/orchestration_ja.md`、実行処理は `tools/orchestration/runner.py` にあります。
- 複数の OS で動作する Python コードの作成基準を `rules/delivery/python-portability.md` と `samples/python-portability/` にまとめました。`samples/property-testing/` には jetCheck を使ったプロパティテストの実例を追加しました。

### 変更

- `rules/delivery/property-testing.md` でテストライブラリに依存せず性質を記述できるようにしました。`tools/lib/property_evidence.py` と `tools/lib/dependency_policy.py` で、実際のテスト結果とビルドが解決した依存関係を検証します。
- `knowledge/okf-k8s-tf/` の Kubernetes、GitLab CI/CD、外部シークレット管理、設計チェックリストの 4 文書を上流の資料と照合しました。

### 修正

- OS をまたいで共有ファイルの更新を保護するために `tools/lib/file_lock.py` を導入しました。Windows 上での Git Bash のパス変換、UTF-8 出力、プラグインの配置、Gradle プロセスの終了処理を修正しました。`.github/workflows/contracts.yml` の Windows ジョブでも全契約テストを実行します。

## [1.0.1] - 2026-12-21

リポジトリでコードスキャンと Dependabot を有効にして見つかった問題の修正と、セキュリティポリシーの追加です（プルリクエスト #505、#506）。

### 追加

- **`SECURITY.md`**。脆弱性の報告先（このリポジトリで有効にした GitHub の private vulnerability reporting）、対象範囲と対象外、`tools/lib/security_masking.test.py` にある認証情報の形をした値がダミーであることを記載しています。

### 修正

- `tools/validate-cross-references.py` が、規格名の後ろにハイフンが連続し、その後に `§` がある行（`RFC-----… §3`）で止まらなくなりました。外部規格を見分ける正規表現が指数的にバックトラックしており、ハイフン 18 個で 13 秒、22 個では結果が返りませんでした。どの参照を受け入れるかは変わりません。
- `tools/lib/report_review.py` は、大文字小文字や終了タグの書き方によらず（`<SCRIPT>`、`</script >`）、`<script>` と `<style>` の中身を計測対象の本文から除きます。これまでは小文字で完全一致する形だけを除いていたため、それ以外の中身がレポートの文章として数えられていました。

### セキュリティ

- `tools/docs-site/package.json` の `zod` を 4.5.2 から 4.6.6 に上げました。GHSA-mrhx-c7xc-m3w5 の修正版です。既存の docs-site では `npm install` で反映されます。

## [1.0.0] - 2026-12-18

コード解析が、Serena MCP を最優先にするのではなく、知りたいことに応じてツールを選ぶようになりました。`/architect:doctor` は環境とコードインテリジェンスの提供元も確認します（プルリクエスト #502）。

### 追加

- **`skills/common/code-intelligence.md`**。対象コードベースを読むためにスキルが必要とする機能（シンボル探索、定義、参照解析、実装検索、呼び出し階層、診断、構造的な編集）と、Claude Code の `LSP` ツール・Serena MCP・テキスト検索のどれがそれを提供するかを定めます。設定・依存定義・SQL・テンプレートなどテキストの事実と、20 ファイル程度までのモジュールは Glob・Grep・Read で読みます。解決済みの参照が要る問いは構造解析に回し、対象言語のプラグインがあれば `LSP` ツール、無ければ Serena を使います。テキスト検索で得た参照ベースの主張には `text-matched` と明記し、提供元が途中で失敗してもスキルを止めずにテキスト経路で続けます。閾値は公開されている比較に基づくもので、このツールキットでは計測していません（ファイルにもそう書いてあります）。
- **`/architect:doctor` の environment セクション**（`tools/lib/doctor.py`）。`python3` 3.9 以上、`requirements.txt` の各パッケージが指定の版か、`node` 18 以上と `mmdc`、ほかのマーケットプレイスのプラグインが 5 つ以上有効なときの `skillListingBudgetFraction` を確認します。すべて警告止まりです。
- **`/architect:doctor` の code intelligence セクション**。レジストリの `target_path` が存在するとき、その配下のソースファイル数を言語ごとに数え、20 ファイル以上ある言語について、Claude Code のコードインテリジェンス・プラグインが有効で言語サーバーが `PATH` にあるか、Serena MCP が登録されているか（`.mcp.json`、`~/.claude.json`、`~/.codex/config.toml`）を確認します。どちらも無ければ、入れるべきプラグイン名を添えて警告します。すべて警告止まりです。

### 変更

- `/architect:investigate`、`/architect:analyze`、`/architect:analyze-ui`、`/architect:explain` は必要な機能を名指しして `skills/common/code-intelligence.md` を参照します。Serena を「優先」とする記述はなくなりました。
- `AGENTS.md` の Runtimes と Tool Priority は、Claude Code・Codex・Omnigent それぞれでの選び方を記載しています。
- `README.md` と `docs/getting-started_ja.md`（英語版も同様）は、Serena と並べて Claude Code のコードインテリジェンス・プラグインを挙げ、Serena の運用上の注意を加えました。v2 以降アプリケーション本体は GPL-3.0-or-later であること（SolidLSP は MIT のまま）、REPL 方式ではなく個別ツールを使うこと（`read_only` は REPL での変更を止めません）、`.serena/` をコミットに含めないことです。
- `docs/analysis-mechanism_ja.md` の §3 と §7.1 は、問いに応じたツール選択として書き直しました。
- `docs/architecture_ja.md`、`docs/usage-by-goal_ja.md`、`docs/skill-reference_ja.md`（英語版も同様）と `docs/test-suites.md` に、doctor の新しいセクションを記載しました。

## [0.99.3] - 2026-12-18

ドキュメントのみの変更です。ツールキットの構造と、目的ごとの実行コマンドを説明するガイドを 2 つ追加しました（プルリクエスト #500）。

### 追加

- **`docs/architecture_ja.md`**（英語版は `docs/architecture.md`）。コンポーネントとその責務（プラグイン、スキル、ルール、依存関係マニフェスト、フック、スクリプト、プラグインエージェント、知識バンドル、契約テスト）、スキルとパイプラインの実行モデル、`work/` 配下の各状態ファイルの内容と書き込み元、フックのイベントと終了コード、ルールと知識の解決、生成コードを設計に適合させる仕組みを記載しています。Mermaid の図は 11 枚です。
- **`docs/usage-by-goal_ja.md`**（英語版は `docs/usage-by-goal.md`）。12 の目的ごとに、成果物、入力、実行順のコマンドを記載しています。エントリポイントを選ぶ図と、トラブルシューティングの表もあります。Mermaid の図は 6 枚です。

### 変更

- `README.md` に「How It Fits Together」の節を加え、パイプラインの依存関係を Mermaid の図にしました。
- `README.md` と `docs/getting-started_ja.md`（英語版も同様）に、`generate-scalardb-code` がトランザクションキットをコピーすることと、新しいガイドへのリンクを加えました。

### 修正

- `README.md` のパイプライン依存関係の図に `review-api-security` がありませんでした。

## [0.99.2] - 2026-12-18

トランザクションキットが、接続できない ScalarDB Cluster を「利用不可」と報告するようになりました。0.99.1 の outbox のルールは、ほかのデータベースと生成コードでも確かめました（プルリクエスト #496、#498）。

### 修正

- **ScalarDB Cluster に接続できない場合。** ホスト名が見つからない、接続が切れた、時間内に応答がない場合も、トランザクションテンプレートが `ServiceUnavailableException`（API では 503）を投げるようになりました。これまで見分けられたのは接続拒否だけで、ほかは `TransactionFailedException` になっていました。
- **読み取りのコミット結果が分からない場合。** 何も書き込んでいないので、最初からやり直します。これまでは `TransactionStatusUnknownException` で終わっていました。書き込みの場合は、これまでどおりこの例外になります。

### 変更

- `skills/common/references/transaction-kit.md` に、ノードの停止、強制終了、一時停止、データベースの停止のときに Cluster のクライアントが返す例外を書きました。ScalarDB Cluster 3.20.2 で測った結果です。呼び出しは `scalar.db.cluster.grpc.deadline_duration_millis`（既定は 60 秒）まで待つので、処理の制限時間より短く設定してください。

### 追加

- `samples/scalardb-transaction-tests/run-storages.sh` が、サンプルの結合テストを PostgreSQL、Cassandra、DynamoDB Local、Azurite（Azure Blob Storage）のコンテナで実行します。すべて成功しました。
- 同じサンプルの `UnreachableClusterIT` が、実際の Cluster クライアントを使って、キットが正しい例外を投げることを確かめます。クラスターもライセンスも不要です。

### 補足

- **0.99.0 と 0.99.1 で生成したサービスには、古いテンプレートが残ります。** `tools/transaction-kit.py` は既存のファイルを上書きせず、内容の違うファイル名を表示します。
- 0.99.1 の outbox のルールは、1 回の生成で守られていました。未処理の行は検索条件で絞られ、送信済みの行は 7 日後に消され、処理済みの行が上限より多い状態のテストもあります。
- Cosmos DB、`direct-kubernetes` モードのクライアント、通信の最中に実際のノードが落ちる場合は、実行して確かめていません。

## [0.99.1] - 2026-12-17

生成された outbox のリレーが、新しいイベントを見つけられなくなる不具合を直しました（プルリクエスト #491）。

### 修正

- **outbox の未処理の行の探し方。** 生成されたリレーは、バケットの古い行を `limit` 付きで読み、送信済みの行を Java で除いていました。送信済みの行は消されないため、その数が上限に達すると、エラーも出ないまま新しいイベントが見つからなくなります。`rules/scalardb/scalardb-crud-patterns.md` で、条件を `limit` より先に効く `where()` に書くと定めました。

### 変更

- `rules/scalardb/scalardb-schema-design.md` に、outbox などワーカーが処理する表の決まりを加えました。`design-scalardb` は、未処理の行の探し方、処理済みの行の保持期間と消し方、そこから決まるバケットの最大行数を `scalardb-schema.md` に書きます。
- `generate-scalardb-code` は、処理済みの行が上限より多い状態で各ワーカーをテストします。`/scalardb:review-code` は、`limit` の後に Java で絞っている箇所を探します。

### 追加

- `samples/scalardb-transaction-tests` の `PendingRowScanIT` が、両方の読み方の結果を実際の ScalarDB で示します。

### 補足

- **生成済みのコードは変わりません。** 既存の outbox に、`limit` 付きの `Scan` の結果を Java で絞っている箇所がないか確認してください。
- Cassandra、DynamoDB、Cosmos DB、オブジェクトストレージで `where()` が `limit` より先に効くことは、ScalarDB 3.20.0 のライブラリのコードで確かめたもので、実行はしていません。新しいルールでの生成もまだ実行していません。

## [0.99.0] - 2026-12-17

`generate-scalardb-code` が、トランザクション処理のひな形とテスト用部品を毎回書かず、テスト済みのコードをサービスへコピーするようになりました（プルリクエスト #486、#487）。

同じ設計で 1 回ずつ有料実行した結果、出力トークンは 308 K から 271 K に（−12 %）、費用は USD 19.93 から 17.72 に減りました。Java ファイルの数は同じです。ひな形だけの効果は最大 7 % と見積もっていたので、残りは実行ごとのばらつきの可能性があります。

### 追加

- **トランザクションキット**（説明は `skills/common/references/transaction-kit.md`）。再試行の方針、制限時間、例外を備えたトランザクションテンプレート、1 サービス用（ScalarDB Core と Cluster）とサービス横断用のトランザクション境界、インメモリのリポジトリを支える Fake が入っています。対象は、ScalarDB 3.19 以降の CRUD API を使うサービスです。ソースは `samples/scalardb-transaction-tests` の `com.example.platform` にあります。Fake の各シナリオは実際の ScalarDB エンジンでも実行し、結果が同じになることを確かめています。
- **`tools/transaction-kit.py <service_dir> package=<package>`** が、キットをサービス自身のパッケージ名でコピーします。`boundary=global` を付けると、サービス横断用の境界も入ります。既にあるファイルは上書きせず、内容が違うものは名前を表示します。

### 変更

- **`generate-scalardb-code` がキットを使い**、テンプレート、境界、Fake のトランザクションを自分では書かなくなりました。開発標準や既存コードに別のトランザクション規約があるプロジェクトでは、それを使い続けます。JDBC、SQL、Spring Data を使うプロジェクトでは、これまでどおり専用のテンプレートを書きます。
- **`design-implementation` はキットを参照し**、操作ごとの再試行の方針と制限時間だけを仕様に書きます。`generate-api-code` は、キットの例外を problem type に対応付けます。
- 競合以外の ScalarDB の失敗も、ScalarDB の API ガイドに従い、同じ上限の中で再試行します（`rules/scalardb/scalardb-exception-handling.md`）。これまで生成されていたテンプレートは、競合だけを再試行していました。
- トランザクション自身が書いた行へのスキャンは拒否されることを、`rules/scalardb/scalardb-crud-patterns.md` に追記しました。

### 修正

- `tools/java-imports.py` が、クラスが継承している入れ子の型を import しなくなりました。

### 補足

- ScalarDB Cluster のクライアントが、接続できないクラスターをどの例外で知らせるかは未確認です。キットはこの失敗を `ServiceUnavailableException` ではなく `TransactionFailedException` として返します。

## [0.98.0] - 2026-12-17

コード生成スキルが Java の import 行をツールに任せるようになり、設計書が求める単位でアプリを作るようになりました（プルリクエスト #479、#482、#484）。

同じ設計で有料実行を 1 回ずつ行って比べたところ、`generate-scalardb-code` はどちらも Java 304 ファイルを生成し、出力は 35.3 万から 30.8 万トークン（-13%）、費用は 22.37 ドルから 19.93 ドルになりました。このうち import 行による分は、文字数からの推定で 9〜10 ポイントです。残りは実行ごとのばらつきの可能性があります。

### 追加

- **`tools/java-imports.py <service_dir>`** は、Java のサービスに足りない import を、プロジェクト内の型、JDK、ソースセットごとのコンパイル時クラスパスから補います。すでにある import は変更しません。判断できない名前は候補とともに表示し、`prefer=<class>` を指定すると全ファイルに適用します。`generate-scalardb-code`、`generate-api-code`、`generate-graphql-code`、`generate-contract-tests`、`generate-acceptance-tests` は import を書かず、ビルドのたびに先にこのツールを実行します（`rules/delivery/tdd-workflow.md` §6）。`implement-backlog` では使いません。

### 変更

- **`generate-scalardb-code` は、最初のファイルを書く前に作るアプリを決めます。** 生成済みのアプリ、設計書が示す移行の順序、移行先のサービスの順に見て決めます。まずモジュラーモノリスにする設計なら、移行先に複数のサービスが載っていても、作るアプリは 1 つです。根拠にした文書は実行結果のまとめに書きます。API、GraphQL、契約テストの生成スキルは、すでにあるアプリの中に書き込みます（#480）。

### 修正

- サービスの生成を子エージェントに任せるコード生成スキルに、`model` と `run_in_background: false` を含む呼び出しの全体を載せました。これらがないと、コードは利用者の設定した子エージェント用の既定モデルで書かれ、フェーズの残りはセッションのモデルで動いていました（#481）。
- `tools/gradle-summary.py` が、`clean` を含むビルドで異常終了しなくなりました。このツールと `tools/java-imports.py` は、Gradle プロジェクトではないフォルダを指定すると、`build/` を作らずに止まります（#483）。

## [0.97.0] - 2026-12-17

会社やプロジェクトが決めたコーディング規約、命名規則、ソフトウェアスタックを一度登録すれば、設計・コード生成・レビューの各スキルがそれに従うようになりました（プルリクエスト #475）。

### 追加

- **`/architect:define-standards`** が、文書（`--input`）またはヒアリングから規約とソフトウェアスタックを登録します。規約は `must` か `should` で、例と、それを検査する linter の設定ファイルを添えられます。技術は `required`（必ず使う）か `allowed`（選択肢の一つ）で、バージョンと適用範囲は任意です。`--show` は有効な内容を表示します。
- **会社の層とプロジェクトの層**（`rules/delivery/engineering-standards.md`）。`options.company_standards_path` は、複数のプロジェクトが読む 1 つのファイルを指します。プロジェクト側は `work/engineering-standards.json` か、`options.standards_path` が指すファイルで、後者はコミットできます。会社の選択肢を絞るのは自由ですが、会社の項目を上書きするには ID と理由が必要です。それ以外の食い違いは矛盾として報告します。
- **指定内容への助言。** より適したものがあるとき、スキルは指定されたものを使い、助言を根拠とともに記録します。理由になるのは、サポート終了、脆弱性、ライセンス、満たせない要件、非互換、費用、明らかに適合する代替です。採否は人が決めます。採用するとプロジェクトの項目が書かれ、会社のファイルは変わりません。断った助言は、状況が変わらない限り再び出ません。
- 保存を担うのは `tools/lib/engineering_standards.py` で、変更ごとに監査イベントを残します。`/architect:doctor` は、読めないストアと矛盾する項目を報告します。

### 変更

- 設計、コード生成、実装、レビューの 33 スキルが、有効な規約を読みます。レビューは、`must` または `required` の違反を major の指摘にします。
- `/architect:start` と `/product:start` は、規約があるかを一度だけ尋ね、未決の助言の採否を確定します。質問する相手がいない `/architect:pipeline` は、最後のメッセージに一覧を出します。
- `/architect:define-requirements` は、資料やユーザーが定めた技術をプロジェクトの規約として登録します。
- `rules/delivery/dependency-versions.md` に、規約が優先される箇所を明記しました。何も指定がない場合や、バージョンの指定がない場合は、従来どおり最新の安定版を調べて使います。

### 補足

- 保存処理とスキルへの組み込みはテストスイートで確認しています。規約を登録した状態でのスキルの動作は、有料実行ではまだ確かめていません。

## [0.96.0] - 2026-12-17

architect パイプラインの手書き作業が減り、advisor への相談は 1 フェーズ 1 回までになり、設計フェーズの実行順がマニフェストで決まるようになりました。トークンの台帳には advisor の費用も入ります（プルリクエスト #438、#451〜#454、#458〜#461、#467〜#469、#472、#473）。

### 追加

- **`tools/lib/phase_stamp.py`**: どのフェーズが終わり、どのフェーズが始まるかを、1 回の呼び出しで記録します。これまではオーケストレーターが `work/pipeline-progress.json` を手で編集していました。記録の内容に誤りがあれば何も書き込まず、もう一方のパイプラインの記録には触れません（#455）。
- **`tools/lib/review_assemble.py`**: 設計レビューのレポートを、レビュー担当の指摘そのものから組み立てます。指摘は、担当が終わったときに新しいフック `hooks/record_review_dimension.py` が保存します。スキルが渡すのは判断（除外、重大度、未設計）だけなので、レポートに載せるときに指摘の文言が変わらなくなりました（#457）。
- **`work/token-usage.json` の `advisor`**: Claude Code の advisor に相談した回数（モデルごと）と、待った時間を記録します。成果評価のスコアカードには `cost.advisor` として出ます（#466）。

### 変更

- **advisor への相談は 1 フェーズ 1 回までです。** 成果物を書いた後に相談し、レビュー担当は相談しません。対象は `/architect:pipeline`、`/architect:start`、`/product:start` です。advisor を使っていない場合は何も変わりません（#465）。
- **`evaluate-mmi` は、コードベースの規模にかかわらず 4 つの軸を別々のサブエージェントが採点します。** やむを得ず自分で採点した軸は `self_scored_layers` に記録します（#463）。
- **設計フェーズの実行順をマニフェストに定めました。** `design-state-machine` は `design-microservices` より先に実行します（#462）。`integrate-evaluations` は `map-domains` と、`create-domain-story` は `design-aggregate` と並行して実行します。`design-aggregate` は、作成中のドメインストーリーを読みません（#471）。
- レビューの観点は、決まった 2 組に分けて実行します。時間のかかる 3 つを同じ組にまとめました（#457）。
- `design-state-machine` は、先にマニフェストを書いて検証し、それをもとに文書を 1 回だけ書きます（#456）。
- 出力の手直しが必要なフェーズは、フォアグラウンドで改めて実行します。決まった秒数の `sleep` では待ちません（#471）。
- Kubernetes / Terraform の知識バンドル（`knowledge/okf-k8s-tf/`）に週次の上流更新を取り込み、GitLab CI/CD、Argo CD、Kubernetes、Terraform、技術スタックの各文書を再確認しました。

### 修正

- **台帳に advisor のトークンが入っていませんでした。** 計測した実行では費用の約 4 分の 1 にあたります。相談したフェーズの費用として記録します（#466）。advisor を使っている場合、記録される費用はこれまでより高くなります。
- 別のディレクトリーで始めたセッションがプロジェクトに入ると、それまでの費用がすべてそのプロジェクトに付いていました。プロジェクトの中で使った分だけを付けるようにしました（#464）。
- `--rerun-from=create-domain-story` で前回のストーリーが退避されず、ダッシュボードでも作成済みになりませんでした。どちらもファイル名の `{domain}` を文字どおりに扱っていたためです（`tools/lib/supersede_outputs.py`、`tools/lib/pipeline_status_data.py`、#471）。
- `tools/eval-outcomes.sh run` で、インストール済みプラグインのフックが計測対象の実行に混ざっていました。計測用のプロジェクトでは、それらのプラグインを無効にします（#470）。

### 補足

- **パイプライン全体が速くなったことは確認できていません。** #470 と #471 を除く変更を入れて ec-monolith で有料実行したところ、約 101 分でした（変更前は 96 分）。どちらも 1 回ずつの結果で、今回は途中で中断し、再開しています。advisor の待ち時間は 1,532 秒から 634 秒に、相談は 19 回から 9 回に、並行する評価 3 フェーズは 207 秒から 100 秒に減りましたが、ほかのフェーズがそれ以上に延びました。
- #470 と #471 はテストスイートを通過していますが、有料実行ではまだ確かめていません。
- 5 つのプラグインは一緒に更新してください。1 つでも古い版が残ると、そのフックが advisor の分を記録しないことがあります。

## [0.95.0] - 2026-12-16

コード生成が、終わらないビルドを待ち続けたり、カバレッジの基準を下回ったまま完了したりしなくなりました。スクリプトが書いたレポートもほかのレポートと同じように検査し、実行時間の内訳を記録します（プルリクエスト #433〜#436、#439、#441〜#443、#446、#447、#449）。

### 追加

- **`tools/gradle-summary.py`**: 時間制限つきで Gradle のビルドを実行します（`limit=` で指定しなければ 300 秒）。制限に達するとビルドを止め、ログの代わりに失敗したテストを表示します。ログ全体はサービスの `build/gradle-summary/` に残ります。`generate-scalardb-code`、`generate-api-code`、`generate-graphql-code`、`generate-contract-tests`、`generate-acceptance-tests` がこのツールでビルドします（#430）。
- **書いている間の実行と、証拠にする実行の区別**（`rules/delivery/tdd-workflow.md` §6）: 書いている間は変更中のクラスだけを、プロパティテストの試行回数を減らして（`-PpropertyTries`）実行します。フェーズを完了にする前に、仕様どおりの回数で全テストを 1 回実行し、その結果だけを品質ゲートの証拠にします。
- **`tools/validate-reports.py`**: `reports/` のファイルを、書いた手段にかかわらず、フロントマター、Mermaid、秘密情報の 3 点で検査します。フックは Write と Edit でしか動かないため、シェルコマンドやスクリプトが書いたレポートは検査を受けていませんでした。`/architect:pipeline` は各フェーズの後に実行し、`/architect:start` と `/product:start` のサブエージェント、`review-synthesizer` は自分が書いたファイルに対して実行します。パイプラインでは、秘密情報が残ったフェーズは `failed` になります（#437）。
- **`work/token-usage.json` の `timing`**: モデルの時間、ツールの時間、サブエージェントの待ち時間、ターン数、120 秒以上かかったツール呼び出しを、フェーズとトランスクリプトごとに記録します（`hooks/record_token_usage.py`、`docs/token-usage-recording.md`）。成果評価のスコアカードには `time_split` として出ます（#427）。
- `tools/validate-openapi-contract.py` は、2 つのファイルが同じスキーマ名を異なる定義で宣言していると注意を表示します。

### 変更

- **`/architect:generate-scalardb-code` は最後にカバレッジを検査します。** 最後のビルドに `jacocoTestCoverageVerification` が加わり、単体テストと統合テストの両方のデータを読みます。基準を下回るパッケージがあればビルドの失敗として扱い、テストを追加して直します。除外できるのは設定、DTO のレコード、ロジックのないマッパーだけで、実行の要約に列挙します（#448）。

### 修正

- 秘密情報の検査が、引用符がエスケープされた値も見つけるようになりました。`password = \"…\"` を引用した JSON レポートなどが対象です（`tools/lib/security_masking.py`）。
- 評価ランナーが用意するプラグインの写しから、`rules/knowledge/` と `rules/reports/` が抜けていました。`tools/lib/stage_tree.sh` を共用し、最上位にある指定のフォルダーだけを除くようにしました（#445）。

### 補足

- 1 つのスキルの作業をサブエージェントに分ける方法を `design-api` と `generate-scalardb-code` で測りましたが、このリリースには入れていません。どちらも速くならず、コード生成では費用が USD 22.37 から 53.01 に増えました。数値は `skills/common/sub-agent-patterns.md` に、コード生成の各ステップを同時に実行しない理由は `docs/pipeline-map.md` にあります。
- テストスイートは通過しています。カバレッジの検査を加えた後のコード生成はまだ実行していないため、増える時間と費用は分かっていません。加える前の実行は 52.9 分、USD 22.37 でした。すべての変更を合わせたパイプライン全体の実行も、まだ行っていません。

## [0.94.0] - 2026-12-15

どんな作業も1つのコマンドから始められるようになりました。`/nexus:start` が作業の目的と領域ごとの深さを選択式で確認し、計画を提示して承認を得たうえで、ほかのプラグインのスキルを順に実行します（プルリクエスト #425）。

### 追加

- **5つ目のプラグイン `nexus` と `/nexus:start`**（`skills/nexus/start/`）。選択式の3ラウンドで進みます。1つ目は目的（新規システム、既存システムの評価・改善、既存システムの移行、インフラ。ScalarDB アプリケーションは自由入力で指定）、2つ目は起点または移行対象、どこまで進めるか、深掘り領域（ドメインモデル、データとトランザクション、UI と UX、セキュリティ、インフラと運用、見積り、網羅的なレビュー）、3つ目は計画の承認です。計画を承認するまで何も実行しません。インストールは `claude plugin install nexus@nexus-architect --scope user` です。
- **ワークフロー計画 `work/workflow-plan.json`**: ステージの順序、各コマンドと誰が起動するか、任意フェーズごとの判断とその理由、人が判断するゲート、参照実行が記録されている場合はその費用を持ちます。`/nexus:start` をもう一度入力すると、承認済みの計画を質問なしで続きから進めます。`--replan` で範囲を決め直せ、済んだステップの状態は保たれます。
- **`skills/common/workflow-goals.json`**: 目的、起点、終点、深掘り領域と、その組み合わせから作られるステージをデータとして持ちます。ステージの追加や、スキルを別のステージへ移す変更は、このファイルの編集で行います。
- **`tools/lib/workflow_plan.py`**（`options`、`build`、`show`、`approve`、`next`、`mark`、`validate`）が回答から計画を作り、その状態を保ちます。`tools/lib/workflow_plan.test.py` が、データをスキルの登録簿と architect のマニフェストに照らして検査します。
- **[ワークフロー入口ガイド](docs/workflow-entry_ja.md)**（[English](docs/workflow-entry.md)）: 各質問とその効果、自分で入力するコマンド、再開、フラグ、参考費用を説明します。

### 変更

- **`/architect:start` と `/product:start` が承認済みの計画を読みます。** 計画があれば、プロファイル、深度、言語、任意フェーズの判断を計画から取り、あらためて質問しません。計画がなければ従来どおりに動きます。
- `/nexus:start` から始めたアーキテクチャ実行のプロファイルと深度は、回答から導きます。現状評価のみは `analysis`、PoC は `poc` と `minimal`、網羅的なレビューは `enterprise` と `comprehensive`、それ以外は `full` と `standard` です。選択した深掘り領域は深度にかかわらず任意フェーズを実行し、除外した領域は飛ばします。
- ツールキットは5プラグイン・141コマンドになりました。`AGENTS.md`、`README.md`、`docs/pipeline-map.md`、両言語のスキルカタログ、入門ガイドと Codex ガイド、`/architect:doctor`、Omnigent のローダー、`tools/eval-plugin.sh` をこれに合わせています。
- `evals/evals.test.py` は、モデルが呼び出せるスキルを持つプラグインにだけトリガー評価のケースを求めます。`skills/common/subagent-model.test.py` は、計画を実行するスキルがステップ自身のモデルを指定することを認めます。

### 補足

- `/nexus:start` はコマンドを入力したときに動きます。自然文の依頼は、これまでどおり `/architect:start`、`/product:start`、`/infra:start` に届きます。
- 入力したときにだけ動くスキル（`/architect:migrate-system`、カットオーバー設計、`generate-api-code`、`verify-implementation` など）は、コマンドとして提示されます。それを入力し、終わったら `/nexus:start` を入力すると続きから進みます。
- `/architect:pipeline` は計画を読まず、コアパイプラインの無人実行のままです。
- テストスイートは通過しています。Claude Code 上で `/nexus:start` を対話実行する計測はまだ行っていません。

## [0.93.0] - 2026-12-14

Issue #418 に「測っていない」と書いてあった項目を、インターフェイスの検証で測れるようにしました。コミットの途中での停止、各クラスタを 2 ノードにした分離構成、クライアント証明書、サービスごとのデータベースサーバー、Hibernate 6、2 ノード構成での計画的な切り離し・データベースの異常終了・ネットワークの分断です（プルリクエスト #421、#422。#418 と #420 をクローズ）。

### 追加

- **H3〜H6、1 件のコミットの狙った段階での停止**（`samples/scalardb-interface-patterns/`、分離構成）: 両方のクラスタが prepare を終えた後に参加クラスタが失われても、コミットは止まりません。失われた側の行は、復帰後の最初の読み取りでコミットされます。Transaction Coordinator がコミット状態の書き込みの前後で失われると `UnknownTransactionStatusException` になり、クラスタ側が Coordinator なしでトランザクションを確定させます。
- **区分 K と構成 `separated-dbs`**（`./run.sh separated-dbs`。`./run.sh all` にも含まれます）: サービスごとに PostgreSQL サーバーを分け、Coordinator のテーブル用に 3 台目を置きます。Coordinator のテーブルのサーバーが停止している間は、サービス内のトランザクションも含めて何もコミットできません（SQLSTATE `40003`、`DB-CORE-40003`）。
- **J6〜J9、2 ノードの共有構成**: 計画的に切り離されたノードは、突然失われたときと同じく、持っていた未コミットのトランザクションを失います。データベースサーバーが異常終了すると、コミットは自動で再開し、失敗したものは競合ではない通常の `CommitException`（`DB-CORE-30036`）になります。ノード同士が 45 秒間通信できない間は、コミットは失敗せず、呼び出し側が待たされます。
- **区分 L と `./run-k8s.sh separated-2node`**: 各クラスタを 2 ノード、Transaction Coordinator も 2 ノードにした分離構成を Kubernetes で動かします（`cluster/k8s-separated/`）。参加クラスタや Coordinator の 1 ノードを失っても、半分だけ反映されたトランザクションはなく、コミットは続きます。
- **I9、I10**: どのサーバーもクライアント証明書を求めません。ディスク上で差し替えた証明書は、再起動するまで使われません。
- **`PROBE_STACK=hibernate6`**: Spring Boot 4.2 と Hibernate 7 の代わりに、Spring Boot 3.5 と Hibernate 6 で検証を実行します。
- `run-k8s.sh` の `PROBE_TESTS` で、名前が一致する検証クラスだけを実行できます。
- ScalarDB 3.20.2 の 7 通りの実行結果を `docs/scalardb-interface-verification/` に追加しました。いずれも検証 64 件、失敗 0 件です。
- `tools/docs_consistency.test.py` が、検証結果の表の各行が自分のバージョンの記録ファイルにリンクしていることを確かめます。

### 変更

- **`rules/scalardb/scalardb-cross-service-transactions.md`** に、これらの障害で何が起き、呼び出し側がどう扱うかを、検証の ID 付きで書きました。ローリングアップデートで失うのはデータではなく再試行の手間です。データベースの障害によるコミットの失敗は競合の例外ではないので、競合だけを捕まえる再試行では漏れます。止まってはいけないトランザクションには、呼び出し側で期限を設けます。Coordinator のテーブルを置くデータベースには、システム全体と同じ可用性が必要です。相互 TLS はなく、更新した証明書を使うには再起動が必要です。
- Compose のファイルで、ノードのローカルポートが待ち受けポートより下になるようにしました（`net.ipv4.ip_local_port_range`）。再起動時にノードが自分のポートを確保できなかったことが一度あったためです。

### 修正

- `docs/scalardb-interface-verification.md`、その `_ja` 版、サンプルの README にある結果の表で、3.20.2 の行が 3.20.1 の記録ファイルにリンクしていました。

### 測っていないこと

- 分離構成での、計画的な切り離し、データベースの異常終了、ネットワークの分断。45 秒より長い分断。クラスタや Coordinator の 2 ノード両方の停止。クラスタとデータベースの間の TLS。今回追加した検証は 3.20.2 でだけ実行しており、3.20.1 のファイルは以前の 45 件のままです。

## [0.92.0] - 2026-12-14

インターフェイスの検証を、2 ノードの 1 クラスタ、ノードを失った場合、Transaction Coordinator を失った場合について実行しました（プルリクエスト #417、#398 をクローズ）。

### 追加

- **`samples/scalardb-interface-patterns/run-k8s.sh`**: 4 つ目の構成 `shared-2node` です。専用の minikube プロファイルを作り、Helm チャート `scalar-labs/scalardb-cluster` を 2 レプリカ、Kubernetes によるメンバーシップで入れます。注文サービスと在庫サービスを別々のノードにつないで全検証を実行し、`<バージョン>-shared-2node.md` を書き出して、プロファイルを削除します。ほかの kube コンテキストは使わず、kubeconfig の現在のコンテキストは終了時に戻します。`KEEP_CLUSTER=1` でプロファイルを残し、`REUSE_CLUSTER=1` で残したプロファイルのクラスタをそのまま検証します。
- **区分 J、2 ノードの 1 クラスタ（J1〜J5）**: どちらのノードで始めた Microservice Transaction も、もう一方のノード経由のブランチを受け入れます。片方のノードの PostgreSQL 接続で作ったテーブルには、もう一方のノードからすぐに `INSERT` できます。別々のノードのセッションが同じ行を更新すると、後からコミットした側が SQLSTATE `40001` で失敗します。ノードが突然失われると、そのノードが持っていた未コミットのトランザクションは、コミット時に `CommitConflictException`（`DB-CLUSTER-20001`。停止の直後は `DB-CLUSTER-20000` のこともあります）で失敗して行を残しません。もう一方のノードが持っていたトランザクションはコミットでき、新しいトランザクションも残ったノードでコミットできます。8 本のコミットの流れが動いている最中にノードを失っても、成功と報告されたコミットはすべて揃っていて、半分だけ反映されたものはありません。
- **H2、コミット前に停止した Transaction Coordinator**: コミットは失敗し、どちらのサービスにも行が残りません。Coordinator が起動し直すと、同じクライアントのまま、何も再起動せずに、サービスをまたぐトランザクションを再びコミットできます。
- ScalarDB 3.20.2 と 3.20.1 の、4 構成の結果ファイルを `docs/scalardb-interface-verification/` に置きました。各 45 件で、失敗は 0 件です。

### 変更

- **`rules/scalardb/scalardb-cross-service-transactions.md`** に、ノードや Transaction Coordinator を失ったときのトランザクションの挙動を、検証番号つきで書きました。呼び出し側は、コミットだけを再試行せず、ロールバックして `begin()` からトランザクション全体を再試行します。
- **`rules/scalardb/scalardb-postgres-frontend-patterns.md`** に、複数ノードの PostgreSQL 接続が 1 つのものとして振る舞うことを書きました。
- `tools/lib/probe_citations.py` とサンプルの `report.py` が、区分 J の検証番号を受け付けます。Helm チャートを使った実行では、結果ファイルにチャートを記録します。

### 測っていないこと

- 進行中のコミットの段階の間に、参加クラスタや Transaction Coordinator が停止する場合。分離構成のクラスタや Coordinator を複数ノードにした場合。ノードの計画的な切り離し、データベースの停止、ネットワークの分断。クライアント証明書を使う TLS。サービスごとに別のデータベースサーバーを使う構成。これらは Issue #418 に残しています。

## [0.91.0] - 2026-12-13

スキルとルールをフォルダに分け、状況表示の不具合を直し、検証の裏付けがないルールの記述を一覧できるようにしました（プルリクエスト #411〜#415、Issue #409 と #410、#398 の一部）。コマンド名は変わりません。

### 変更

- **ルールのファイルを、分野ごとのフォルダに移しました**。`rules/<名前>.md` は `rules/<分野>/<名前>.md` になります。ファイル名は変えていません。このリポジトリの外からルールのファイルを参照している場合は、新しいパスに直してください。

  | フォルダ | ルール |
  |----------|--------|
  | `rules/scalardb/` | `scalardb-*.md` の 14 本と `spring-boot-integration.md` |
  | `rules/api/` | `api-contract-fidelity.md`、`api-error-standard.md`、`api-security-checks.md`、`api-style-selection.md`、`graphql-contract-fidelity.md`、`graphql-security-checks.md` |
  | `rules/migration/` | `sql-migration.md`、`system-migration.md`、`system-migration-stages.md`、`system-migration-verification.md`、`database-investigation.md` |
  | `rules/delivery/` | `ai-code-quality-gate.md`、`tdd-workflow.md`、`dependency-versions.md`、`claude-ship.md`、`effort-estimation.md`、`token-pricing.md` |
  | `rules/design/` | `aggregate-design.md`、`state-modeling.md`、`architecture-decision-records.md`、`evaluation-frameworks.md`、`ui-analysis.md`、`ux-evaluation.md` |
  | `rules/reports/` | `output-conventions.md`、`eli5-summary.md`、`open-questions.md`、`mermaid-best-practices.md`、`scalar-product-icons.md` |
  | `rules/knowledge/` | `okf-knowledge-bundle.md`、`okf-k8s-tf-bundle.md`、`learned-rules.md` |

  `rules/product/` と `rules/infra/` はそのままです。

- **スキルのディレクトリを、プラグインごとのフォルダに移しました**。`skills/<名前>/` は、architect の 96 スキルでは `skills/architect/<段階>/<名前>/`、scalardb の 11 スキルでは `skills/scalardb/<名前>/` になります。`/architect:<名前>` と `/scalardb:<名前>` の入力はこれまでどおりです。SKILL.md をパスで読んでいる場合は、新しいパスに直すか、下記の `skill_paths.py` に問い合わせてください。

  | フォルダ | スキル |
  |----------|--------|
  | `skills/architect/entry/` | `start`、`pipeline`、`init-output`、`define-requirements` |
  | `skills/architect/analysis/` | `investigate`、`investigate-security`、`investigate-db-design`、`investigate-db-live`、`analyze`、`analyze-data-model`、`analyze-ui` |
  | `skills/architect/evaluation/` | `evaluate-mmi`、`evaluate-ddd`、`evaluate-ux`、`integrate-evaluations` |
  | `skills/architect/design/` | `redesign`、`map-domains`、`create-domain-story`、`select-scalardb-edition` と、移行を扱わない `design-*` |
  | `skills/architect/review/` | 設計レビューの 7 つの観点、`review-synthesizer`、`revise-design` |
  | `skills/architect/codegen/` | `generate-*`（`generate-migration-adapters` を除く）、`verify-implementation` |
  | `skills/architect/migration/` | `migrate-database`、`migrate-oracle`、`migrate-mysql`、`migrate-postgresql` とその配下のサブスキル、3 つの `*-sql-migration`、`discover-behaviors` から `plan-decommission` までのシステム移行スキル |
  | `skills/architect/backlog/` | `deliver-backlog`、`export-backlog`、`implement-backlog`、`review-issue`、`merge-issue`、`capture-followup`、`setup-ship`、`report-backlog-status` |
  | `skills/architect/estimate/` | `estimate-cost`、`estimate-effort`、`estimate-backlog`、`estimate-ai-effort`、`estimate-token-cost`、`report-token-cost`、`collect-delivery-metrics`、`analyze-estimate-variance` |
  | `skills/architect/report/` | `report`、`review-report`、`report-status`、`render-mermaid`、`explain` |
  | `skills/architect/util/` | `doctor`、`update-knowledge`、`revise-knowledge` |
  | `skills/scalardb/` | `model`、`config`、`scaffold`、`error-handler`、`crud-ops`、`jdbc-ops`、`local-env`、`docs`、`build-app`、`review-code`、`migrate` |

  `skills/product/`、`skills/infra/`、`skills/common/` はそのままです。

- **`tools/omnigent/load-skill.sh` は、パスの規則ではなく `.claude-plugin/marketplace.json` からコマンドのスキルを探します**。`python3` が必要になりました。別のリポジトリに取り込んだコピーには、`tools/lib/skill_paths.py` と `marketplace.json` も一緒に置いてください。
- **`AGENTS.md` の「Runtimes」、`README.md`、`docs/codex-usage.md`、`docs/skill-authoring.md`、`docs/rules-index.md`、スキル追加のチェックリスト**を新しい配置に合わせました。`docs/pipeline-map.md` に「Where a Skill Lives」の節を加えました。
- **CI は、スキルのフォルダをすべて検証します**。`claude plugin validate skills --strict` は `skills/` の 1 階層下しか読まないため、移動後は何も読まなくなるところでした。`tools/validate-skill-folders.sh` が同じ検証をフォルダごとに行い、product と infra のスキルも対象に入りました。
- `samples/ec-monolith` を入力にする成果評価の 2 つのタスクは、入力の指紋を更新しました。サンプルの README と期待レポートが、移動したパスを引いているためです。入力のソースファイルは変えていません。参照スコアカードは、前の指紋で記録したものです。

### 追加

- **`tools/lib/skill_paths.py`**: コマンドのスキルがどこにあるかを `marketplace.json` から答えます。`resolve <plugin> <name>` は SKILL.md のパスを、`list` はすべての SKILL.md とそのプラグインを、`commands` はすべての `plugin:name` を出力します。ツール、テスト、ほかのランタイムは、パスを組み立てずにこれに問い合わせます。
- **`python3 tools/lib/probe_citations.py unbacked`**: 検証に基づく ScalarDB の 3 つのルールのうち、挙動を確かめたと書きながら検証番号を引いていない箇所を一覧します。一覧を出すだけで、終了コードは 0 です。現時点で 7 か所あります。
- **検査**: `rules/` のフォルダに入っていないルール、`docs/rules-index.md` に名前のないルールのフォルダ、決められた段階のフォルダにない architect のスキル、`skills/` の直下に置かれた想定外のものは、いずれもテストが失敗します。`tools/lib/skill_paths.test.py` を新設しました。

### 修正

- **両方のパイプラインを実行したプロジェクトで、状況ダッシュボードと `report-status` が、存在しないフェーズを 4 つ表示していた不具合を直しました**。両方にあるフェーズ名（`map-domains`、`design-api`、`create-domain-story`、`report`）について、後から実行したパイプラインの記録は `<plugin>:<phase>` という名前で保存されます。これを正しく読んだあと、定義にないフェーズとしてもう一度並べていました（`tools/lib/pipeline_status_data.py`）。

### 確かめていないこと

- 移動後に、マーケットプレイスからインストールしたプラグイン。確かめたのは、`marketplace.json` の 140 コマンドと、Claude Code 2.1.346 がプラグインごとに登録するコマンドが移動の前後で同じこと、architect と scalardb のスキルを 1 つずつ実行できたことです。
- 新しい配置での、Codex と Omnigent の実際のセッション。
- 複数ノードのクラスタ。このために #398 は開いたままです。

## [0.90.1] - 2026-12-13

インターフェイスの検証を、通信の暗号化を有効にした構成と、コミット前に参加クラスタが停止した場合について実行しました（プルリクエスト #407、#398 の一部）。

### 追加

- **`samples/scalardb-interface-patterns/` に 3 つ目の構成 `separated-tls` を追加しました**。2 つのクラスタ、Transaction Coordinator、各 PostgreSQL 接続で TLS を有効にし、証明書は実行のたびに作る使い捨てです。`./run.sh separated-tls` でこの構成を、`./run.sh all` で 3 構成を実行します。
- **区分 I、通信の暗号化（I1〜I8）**: クライアントに必要な設定と、TLS の設定がない、別の認証局を信頼している、証明書にないホスト名で接続する、のいずれのクライアントも拒否されることを確かめます。Transaction Coordinator への接続でも同じです。
- **区分 H、コミット前に停止した参加クラスタ（H1）**: コミットは失敗し、その後どちらのサービスにも行が残らず、Transaction Coordinator は再起動なしで、起動し直したクラスタに再びつながります。
- ScalarDB 3.20.1 と 3.20.2 の、3 構成の結果ファイルを `docs/scalardb-interface-verification/` に置きました。失敗は 0 件です。

### 変更

- **`rules/scalardb-cross-service-transactions.md`** に、経路ごとの通信の暗号化と、参加クラスタを失ったときの挙動を、検証番号つきで書きました。参加クラスタの再起動後、呼び出し側は間隔をあけてトランザクション全体を再試行します。
- **`rules/scalardb-postgres-frontend-patterns.md`** に、PostgreSQL 接続の TLS の設定を実測に基づいて書きました。

### 測っていないこと

- クライアント証明書を使う TLS、証明書の更新、クラスタとデータベースの間の TLS、コミットが受理された後のノードの停止、Transaction Coordinator 自体の停止、複数ノードのクラスタ。#398 は開いたままです。

## [0.90.0] - 2026-12-13

ルールのレビューで残っていた改善と、無人実行の不具合 2 件に対応しました（プルリクエスト #405、Issue #388・#389・#392〜#397・#399、および #398 の一部）。

### 追加

- **`tools/lib/probe_citations.py`**: ルールが引用する検証番号を、それを実行する検証サンプルに対応づけます（`check`・`map`・`for`・`uncited`）。コミット済みの結果ファイルにない番号をルールが引用するとスイートが失敗し、各サンプルのレポートは、失敗した実行の末尾に見直すべきルールの行を出します。
- **`docs/token-usage-recording.md`**: トークン利用のフックが費用をフェーズに割り当てる仕組みと、記録ファイルのスキーマです。`rules/token-pricing.md` から移しました。
- **`docs/skill-authoring.md` § What a rule file holds**: ルールのファイルには規則と、その根拠への参照を 1 つまで書きます。
- **`tools/docs_consistency.test.py` の検査**: ルールに固定の版番号やサポート状況の書き写しがないこと、ルールが挙げるバンドルのコミットが同梱のものと一致すること、ID 接頭辞・`plugin:skill` 名・ScalarDB ルールの索引がマニフェストとスキルの一覧に一致すること、ルールのファイルが 500 行以内であること、引用された `rules/<file>.md §N` が実在すること、ルールの行に Issue 番号や日付つきの注記がないこと。

### 変更

- **`rules/system-migration.md` を、節番号が通しの 3 ファイルに分けました**。元のファイルは §1〜§9、`rules/system-migration-verification.md` が §10〜§15、`rules/system-migration-stages.md` が §16〜§21 です。節番号は変わりません。§10〜§21 の引用は新しいファイル名になります。このリポジトリ内の引用はすべて直しました。リポジトリの外で `rules/system-migration.md §10` 以降を引用している文書は、ファイル名を直す必要があります。
- **スコープのルールを `define-scope` の手順に合わせました**。MoSCoW で帯に分け、帯の中で RICE を使います。Kano は `research-landscape` からの入力で、手順ではありません。
- **ルールから経緯の記述を除きました**。日付つきの確認、障害の経緯、Issue 番号、スキーマの版ごとの変更履歴を、規則と参照 1 つに縮めています。二重に書かれていた内容（JDBC の基本、例外のライフサイクル、集約ルートでの強制、環境の表、ADR の採番）は、持ち主を 1 つにして参照に置き換えました。
- **ルール内のビルド例は、調べて埋める版のプレースホルダーを使います**。`rules/okf-knowledge-bundle.md` のサポート対象の一覧は、読む場所の案内に置き換えました。

### 修正

- **コード生成スキルが、自分のサブエージェントを動かしたまま終了しなくなりました**（#388）。`generate-scalardb-code`・`generate-api-code`・`generate-graphql-code`・`generate-contract-tests` は、サービスごとの生成をフォアグラウンドで行い、書いたものをビルドしてからフェーズを完了にし、`in_progress` のまま残しません。有料の実行ではまだ試していません。
- **無人実行のシェルの注意書きが、拒否される書き方を名指しします**（#389）。二重引用符の中のバッククォートと `$(` です（実測）。引用符の中の `|` と `#` は通ります。
- ルールの修正 4 点: product レポートのパス、GCP のノード自動プロビジョニングの欄、UUID の助言の出典、エディション機能表の 3.20 への更新。

### 未対応

- #398 は開いたままです。ブランチの間で中断されたコミット（検証コードは書いてあり、未実行のまま Issue に添付）、TLS、2 ノードのクラスタ（メンバーシップの方式が Kubernetes だけのため、Kubernetes が要ります）が残っています。

## [0.89.0] - 2026-12-13

ScalarDB のアクセス制御の設計に、OIDC のアクセストークンを加えました。挙動は実際のクラスタで測っています
（プルリクエスト #403）。

### 追加

- **`samples/scalardb-oidc-access-control/`**: ScalarDB Cluster 3.20.2 と Keycloak 26.2 に対する検証 69 件です。
  共有構成と、Transaction Coordinator を使う分離構成の両方で実行します。どのトークンが認証されるか、
  `scalardb_abac` クレームがリクエストの読み書きできる行をどう絞るか、PostgreSQL 接続でトークンを
  パスワードとして渡したときの挙動、`samples/scalardb-interface-patterns/` のパターンがアクセス制御を
  有効にしても成り立つことを確かめます。結果は
  `docs/scalardb-access-control-verification/<バージョン>-oidc-<構成>.md` に出力されます。
- **`docs/scalardb-oidc-access-control_ja.md`**（英語版は `docs/scalardb-oidc-access-control.md`）:
  OIDC でエンドユーザーごとにデータを絞り込む実装ガイドです。ID プロバイダーが発行するクレーム、ノードの設定、
  CRUD API・ScalarDB SQL・PostgreSQL 接続それぞれのアプリケーションコード、設計で考慮すべき挙動を載せています。
- **`/architect:design-scalardb-access-control`** がトークンを設計します。`auth.oidc` と、呼び出し元の種類ごとの
  `token_profiles` を決める手順を追加しました。プロファイルごとに、拒否される検証ケースを書きます。
- **`tools/lib/scalardb_access_control.py`** が、トークンのクレームをユーザーのタグと照合し、検証ケースを
  クレームから判定します。コマンドを 2 つ追加しました。`claims` は ID プロバイダーがプロファイルごとに
  発行するクレームを、`properties` はノードの OIDC 設定を書き出します。
- **ルール**: `rules/scalardb-access-control.md` に OIDC の挙動と設計規則 12〜19 を追記しました。
  `rules/scalardb-postgres-frontend-patterns.md` と `rules/scalardb-cross-service-transactions.md` には、
  アクセス制御を有効にしたときの実測を追記しています。

### 変更

- **アクセス制御の検査ツールが、すべての設計に `transaction_id` の経路への対策を求めるようになりました。**
  トランザクション ID を持つ認証済みユーザーは、誰でもそのトランザクションの中で操作し、確定や取り消しが
  できます。Transaction Coordinator は誰も認証しません。0.88.0 向けに書いた設計ファイルは、`bypass_paths` に
  この対策を書くまで `check` に通りません。
- 検査ツールは `OIDC` と `USERPASS` を予約語として扱います。この名前の名前空間やユーザーは拒否されます。

### 補足

- 測っていないこと: 通信の暗号化（検証では無効、本番では必須）、クラスタあたり複数のノード、署名鍵の
  ローテーション、`scalar.db.cluster.auth.oidc.abac.enabled=false`、Keycloak 以外の ID プロバイダー、
  ScalarDB 3.20.1、性能。スキルは、実際のプロジェクトではまだ実行していません。
- サンプルの実行には、Docker、ABAC オプションつきのライセンス、非公開の Cluster イメージが必要です。
  そのため `tools/run-tests.sh` と CI の対象外です。

## [0.88.0] - 2026-12-13

新しいコマンド `/architect:design-scalardb-access-control`、ScalarDB Cluster の挙動を実機で測るサンプル 2 つ、
ルールファイルの見直しを含みます（プルリクエスト #390、#391、#400、#401）。

### 追加

- **`/architect:design-scalardb-access-control`**（`skills/design-scalardb-access-control/`）: ScalarDB Cluster
  のデータに対して誰が何をできるかを設計します。アカウント・ロール・権限（RBAC）、必要な場合の行単位の属性
  ベースアクセス制御（ABAC）、これらを迂回する経路、設計を適用する SQL、検証ケースまでを扱います。拡張ティア、
  `model: opus`、スラッシュコマンドで呼び出します。出力は `reports/08_infrastructure/scalardb-access-control.md`、
  同 `.sql`、`work/scalardb-access-control.json` です。
- **`rules/scalardb-access-control.md`**: ScalarDB のユーザー・権限・ロール・ABAC の実測した挙動と、最小権限、
  既定は拒否、職務の分離、完全な仲介から導いた設計規則。
- **`tools/lib/scalardb_access_control.py`**（`check`、`sql`、`matrix`）: 設計ファイルを検査し、検証ケースを
  ScalarDB のモデルから判定し、適用順の SQL をパスワードのプレースホルダーつきで生成し、実効権限を一覧します。
- **`samples/scalardb-access-control/`**: 認証・認可と ABAC を有効にした実クラスタに対する検証 45 件。生成した
  SQL の適用も含みます。結果は `docs/scalardb-access-control-verification_ja.md`。
- **`samples/scalardb-interface-patterns/`**: サービス内とサービス間のトランザクションにどのインターフェイスを
  使うかの検証 30 件。共有クラスタと、Transaction Coordinator を挟んだ分離クラスタの両方で実行します。結果は
  `docs/scalardb-interface-verification_ja.md`。
- **`rules/scalardb-2pc-legacy.md`**: ScalarDB 3.20 で削除された、アプリケーション主導の 2 相コミットの
  インターフェイス。3.19 の既存コード専用です。

### 変更

- **`rules/scalardb-2pc-patterns.md` を `rules/scalardb-cross-service-transactions.md` に改名**しました。
  サービス間の方式の選択と Microservice Transaction API を扱います。参照はすべて追従しています。
- `rules/scalardb-postgres-frontend-patterns.md` とサービス間のルールに、実測の結果を反映しました。PostgreSQL
  接続のセッションはグローバルトランザクションに参加せず、`BEGIN BRANCH` を黙って受理します。SQL クライアントの
  Transaction Coordinator の設定キーは CRUD クライアントと異なります。3.20 に 2 相コミットの API はありません。
- `rules/scalardb-coding-patterns.md` が、ScalarDB のルールファイルをすべて案内するようになりました。
- `/architect:design-security` が、その下で ScalarDB が強制する内容を設計するスキルとして新スキルを案内します。

### 修正

- `rules/scalardb-edition-profiles.md` と `rules/okf-knowledge-bundle.md` が、保守の終わった ScalarDB の系列を
  サポート中と記載していました。サポート状況は、判断時にバンドルから読む形に改めました。
- `rules/sql-migration.md` と `rules/product/architecture-and-tech-fitness.md`: PostgreSQL 接続は Enterprise
  Premium の機能です。
- product のルール 3 本の ID 接頭辞（`CTX-`、`PG-`、`HOOK-`）を、実際に書き出すスキルに合わせました。
- `rules/system-migration.md`、`rules/ai-code-quality-gate.md`、`rules/evaluation-frameworks.md`（MMI の点数帯の
  重なり）、`rules/infra/environments.md` の内部の矛盾を解消しました。

### 補足

- 新しいスキルは、実際のプロジェクトではまだ実行していません。検証したのは、ルール、検査ツール、生成した SQL
  で、ScalarDB 3.20.2 が対象です。実機検証には ScalarDB のライセンスが必要で（アクセス制御の検証には
  Enterprise Premium のオプションも）、`tools/run-tests.sh` には含まれません。

## [0.87.0] - 2026-12-13

新しいコマンド `/architect:revise-design` と 3 つの新しいフラグを追加し、`samples/ec-monolith` のデモで実際に
動かして見つかった不具合を直しました（Issue #376、#377、#379、#381、#383〜#385、PR #378・#380・#382・#386）。
登録コマンドは 139 個です。

### 追加
- **`/architect:revise-design [target_path] [--rounds=<n>] [--delegate=<name>]`** は、設計レビューが FAIL に
  なったとき、人が付いていなくても指摘に対応します。各指摘を `work/revision-plan.json` で `edit`・`run`・
  `decision`・`external` のいずれかに仕分け、設計書を作り直さずに該当箇所を直し、指摘が求めるスキルを修正の
  後に実行し、対応した項目が解消したかを読み取り専用の担当に確認させ（解消確認の段）、レビューをやり直します。
  質問に答えるのは `--delegate` を付けたときだけで、文書化された既定の選択肢に限り、設計を分岐させる質問には
  答えません。`external` の指摘は指摘のまま残ります。品質ゲートのしきい値は変えていません（#376、#384）。
- **`/architect:pipeline --revise[=<rounds>]` と `--delegate=<name>`** は、FAIL の判定のあと、統合レポートの
  前にこのスキルを実行します（#376）。
- **`/architect:setup-ship --review-only`** は `REVIEW.md` だけを書きます。`/architect:deliver-backlog` と
  `/architect:implement-backlog` は最初の項目の前にこのファイルを確認し、なければ設計から書き、生成元が
  変わっていれば差分を示し、手書きのものには触りません（#379）。
- **`tools/lib/revision_plan.py`** は仕分け記録を検査します。全指摘が 1 回ずつ載っていること、区分ごとの
  必須項目、`closed` の項目に解消の確認結果があること、取り下げた記述が設計書に残っていないことを確かめます。
- **`tools/lib/claude_ship.py review-md [record|facts]`** は `REVIEW.md` が最新かを報告し、設計が持つ不変条件の
  ID、API 操作ごとの契約の宣言、問題型を列挙します。`/architect:setup-ship` はこれをファイルに書きます（#379）。

### 変更
- **ホスト側のレビューが動かない場合、`REVIEW.md` をローカルで適用します。** GitLab のプロジェクトや
  `--no-ship` の実行では、`/architect:implement-backlog` が読み取り専用の担当に差分をレビューさせます（#379）。
- **再レビューは、持ち越した指摘を示します。** `/architect:revise-design` が前の周の統合結果を残したあとは、
  次の統合結果の各指摘に `carried_from`（前の ID、または `null`）が付き、`tools/lib/review_synthesis.py` が
  検査します（#384）。
- **レビューは、担当を起動できないとき、自分で採点する前にやり直します。** 規則は
  `skills/common/sub-agent-patterns.md` の「When a sub-agent cannot be started」です。それでもレビュー自身が
  採点した観点は `self_scored_dimensions` に書かれ、統合結果は `self_scored` に載せ、検査ツールが両者を
  突き合わせます（#385）。
- **`revision_plan.py` は、解消の確認結果がない `closed` の項目を拒否します。** 未リリースの版で書かれた
  仕分け記録は、この項目を足すまで検査に通りません。

### 修正
- **費用の記録が、現行モデルを請求どおりの単価で計算します。** `model-pricing.json` に Fable 5.2、Opus 5.5、
  Sonnet 5.5、Haiku 5.5 がなく、それぞれ旧系統の単価で計算されていたため、実測したプロジェクトの記録は
  請求額の 1.8 倍でした。4 モデルを追加し、系統ごとにキャッシュ読み取りの単価を持てるようにし、実測した
  1 セッションを各モデルの請求額どおりに計算できることをテストにしました。すでに書かれた記録は、保存した
  系統名のままなので、再計算しても正しくなりません（#383）。
- **統合レポートに `reports/08_infrastructure/` が載ります。** セキュリティ・観測性・災害対策の設計が
  抜けていました（#377）。
- **監査イベントにプラグイン名が入ります。** `tools/lib/audit_log.py` は、呼び出し側が渡さないとき、登録簿
  またはスキルの置き場所から `plugin` を補い、両方のパイプラインにあるフェーズ名は拒否します（終了コード 2）
  （#381）。

## [0.86.1] - 2026-12-13

0.86.0 で `samples/ec-monolith` のデモの設計フェーズをやり直した際に見つかった 4 件の欠陥を直しました
（Issue #369、#371〜#373、PR #370・#374）。読み取り専用のツールを 3 つ追加・拡張しています。コマンドやフラグの
追加・削除はありません。

### 修正
- **フェーズの状態が書きかけのまま実行が終わることがなくなりました。** オーケストレーターが 2 つのフェーズを、
  `completed_at`・`outputs`・`summary` を書いたのに `in_progress` のまま残し、完了として報告していました。
  新しい `tools/lib/registry_check.py <project_dir> [end]` が、こうした項目を指摘します。`completed_at` のない、
  または出力が存在しない `completed` のフェーズと、実行の終了時に `in_progress` のまま残っているフェーズも
  対象です。`/architect:pipeline` は終了状態を決める前にこれを実行します（#369）。
- **無人実行で、プラグイン本体の配下をシェルから読めるようになりました。** 権限の許可リストのもとでは、
  セッションの作業ディレクトリの外を指すシェルコマンドは、リストの内容にかかわらず拒否されます。ステージした
  プラグインのルールへの `ls` は、`Bash(ls *)` があっても拒否され、`--add-dir` を付けると通りました（単独で
  実測）。この拒否に当たったフェーズは、ナレッジバンドルに到達できないと報告し、バンドルなしで設計していました。
  `tools/eval-outcomes.sh` と `evals/review-recall/run.sh` は、ステージしたプラグインを `--add-dir` で渡します。
  `evals/permissions/headless-shell-rule.txt` と `rules/okf-knowledge-bundle.md` には、プラグイン配下は Read・
  Glob・Grep で読むこと、シェルの拒否はファイルがない証拠にならないことを書きました。
  `/architect:design-security` と `/architect:design-disaster-recovery` は、ScalarDB 固有の記述について
  バンドルのルールを参照します（#373）。
- **各設計フェーズが、自分の書いたファイルの相互参照を自分で直します。** `tools/validate-cross-references.py`
  は、プロジェクトのルートの後にパスを受け取り、そのファイルの指摘だけを報告します。
  `/architect:design-state-machine`・`/architect:redesign`・`/architect:design-microservices` が、自分の出力に
  対してこれを実行します。これまで実行していたのは `design-scalardb` と `design-api` だけで、どちらも他の
  スキルのファイルは直さないため、参照先のない節番号や名前空間名の表記ゆれがレビューまで持ち越されていました。
  名前空間名が確定する `design-scalardb` は、それ以前の文書にある表記ゆれを差異として列挙します（#372）。

### 追加
- **`tools/validate-openapi-contract.py`** が、`/architect:design-api` の契約チェックリストのうち機械的に
  確かめられる部分を、何も書かずに検査します。`$ref` の解決、`operationId` の一意性、`security` と
  `x-authorization`、名前つきスキーマ、すべてのエラー応答の `application/problem+json`、操作ごとの成功例と
  エラー例、`problem-types.md` と照らした問題型が対象です。どの例にも使われていないレジストリの行は注記として
  出力します。スキルは `work/` に検査スクリプトを自作せず、このツールを実行します（#371）。

### 未検証
- このリリースについて、有料のパイプライン実行は行っていません。スイートが確認しているのはツールで、実行中の
  スキル本文の効き方ではありません。

## [0.86.0] - 2026-12-12

`samples/ec-monolith` を題材に、解析・再設計・移行を初めて通しで実行して見つかった 9 件の欠陥を直しました
（Issue #358〜#366、PR #367）。選択肢を 1 つ削除し（GraphQL プロバイダーとしての ScalarDB ネイティブ GraphQL）、
ツールを 3 つ追加しています。コマンドやフラグの追加・削除はありません。

### 削除
- **ScalarDB のネイティブ GraphQL インターフェースは選べなくなりました。**
  `reports/03_design/api-style-decisions.json` の `graphql_provider` は `spring-for-graphql` か
  `not-applicable` です。`scalardb-native` は検証エラーになり、メッセージは `rules/api-style-selection.md` を示して
  `/architect:design-api` の再実行を求めます。この経路のためだけにあった `native_exposure`・`approval`・
  `control_evidence` と `api-style-approvals.json` も削除しました。これらのキーを持つ古いファイルは読めますが、
  キーは無視されます。リリースを `work/version-decisions.json` と、エディションをエディション報告書と突き合わせる
  検査もネイティブ経路専用だったため削除しており、ScalarDB のピン項目は値の有無だけを検査します（#363）。

### 追加
- **`tools/lib/version_decisions.py`**（`set`・`require`・`list`）が `work/version-decisions.json` を追記方式で
  書きます。`/architect:design-scalardb` はこのツールで ScalarDB のピンを記録し、完了前に確認します。
  `/architect:pipeline` はピンがなければフェーズを失敗とします。権限の許可リストのもとでは、ファイルを書かないまま
  完了扱いになっていました（#359）。
- **`tools/lib/supersede_outputs.py`** が、フェーズをやり直す前に宣言済みの出力を
  `work/superseded/<UTC スタンプ>/<フェーズ>/` へ移します。`--rerun-from` は `mv` の代わりにこれを使い、移せなければ
  そのフェーズの前で止まります。やり直しが以前の設計をその場で上書きすることはなくなりました（#364）。
- **`tools/lib/review_synthesis.py`** が `reports/review/review-synthesis.json` を、何も書かずに検査します。
  `/architect:report` が読むキー、件数、そして個別レビューの指摘がすべて `SYN-` の指摘か `not_designed` の項目に
  含まれていることを確かめます。`/architect:review-synthesizer` は完了前にこれを実行します（#364）。
- **設計を分岐させる質問**（`rules/open-questions.md` §5）を定義しました。サービスをまたぐ処理のトランザクション
  方式、呼び出し側から見える振る舞い、移行中のデータの持ち主が該当します。無人実行はこれらを自分で選ばず、
  既存システムの振る舞いを保ち、もう一方の案を「採らなかった案」として記録します。最終メッセージではこれらを
  先頭に並べます。`/architect:design-microservices` はトランザクション方式の選択にこの規則を適用します（#365）。

### 変更
- **実行範囲に入っていない設計は、設計の失敗として扱いません。** `/architect:review-operations` は、
  `reports/08_infrastructure/` に設計書がない観点を `not_designed` とし、点数から外して `missing_inputs` に
  挙げます。`/architect:review-synthesizer` はこれらを指摘とは別に `not_designed` として列挙し、残っている間は
  判定を `CONDITIONAL_PASS` までとします。`/architect:pipeline` は最終メッセージで、それぞれを書くコマンドと
  ともに示します。これまで `--profile=full` の実行は、これらが原因で自分の品質ゲートに落ちていました（#366）。
- **`/architect:evaluate-ddd` は入力の大きさにかかわらず 3 つの評価役を使います。** 自分で採点するのは、
  サブエージェントの呼び出しが拒否されたときか、呼び出し元がそう指示したときだけで、その層は報告書の
  フロントマターの `self_scored_layers` に記録されます。それ以外の理由で手法を省いたフェーズを、パイプラインは
  `failed` と記録します（#360）。
- **設計書どうしの食い違いは、放置せず記録します。** `context-map.md` にない連携は、ADR と、
  `target-architecture.md` の `## Differences from the Context Map` の行として残します。
  `/architect:design-scalardb` が全体設計と異なるトランザクション構成を設計した場合は、置き換える ADR と
  `scalardb-transaction.md` の `## Differences from the Target Architecture` に残します。パイプラインは、
  古くなった文書を読む後続フェーズへそれぞれの差異を渡します（#361）。

### 修正
- **`samples/ec-monolith` が Basic 認証を受け付けるようになりました。** `PasswordEncoder` が登録されておらず、
  認証つきのリクエストがすべて失敗して注文が 1 件も通りませんでした。`LegacyPasswordEncoderConfig` が、保存済みの
  ハッシュに合う MD5 のエンコーダーを登録します。仕込まれた弱点 S3 は指摘対象のまま残しています。2 つの
  アウトカムタスクは新しい `input_sha256` を固定しており、参照スコアカードはそれ以前のものです（#358）。
- **`samples/README.md` が 6 つのサンプルをすべて載せるようになりました**（`legacy-order-desk` と
  `migration-shop` を追加）。`tools/docs_consistency.test.py` がサンプルのディレクトリごとに 1 行あることを
  確かめます（#362）。

### 未検証
- このリリースについて、有料のパイプライン実行や eval は行っていません。スキル本文の変更（#360・#361・#365・
  #366）は、ファイルを読むスイートで確認しただけで、実際に動かす実行では確認していません。

## [0.85.5] - 2026-12-12

0.85.2 のツールキット全体レビューで未確認のまま残っていた 3 点を確認しました。そのうち 1 点が欠陥だったので
直しています（Issue #355、PR #356）。コマンドやフラグの追加・削除はありません。

### 修正
- **ゲートのフックは、push と PR/MR の作成を、そのバックログ項目自身の判定で止めます。** Issue ごとの
  ワークツリーで進める場合（`/architect:deliver-backlog --parallel=N`、`--worktree-root`）、`reports/` は
  メインのチェックアウトにあり、全 Issue が共有します。判定ファイルは
  `reports/09_verification/quality-gate.json` の 1 つだけだったので、最後に実行したゲートの結果しか
  残りませんでした。その結果、ゲートに失敗した項目が、別の項目のゲートが通った後には push できてしまい、
  通った項目が別の項目の FAIL で止められていました。ゲートは `--item` を付けて実行すると
  `quality-gate-<item>.json` も書きます（`rules/ai-code-quality-gate.md` の「Gate result artifact」）。
  `hooks/block-on-gate-fail.sh` は `reports/backlog/claims.json` を見て、コマンドが作用するチェックアウトを
  ワークツリーかブランチに持つ有効なクレームから項目を特定します。共有ファイルの FAIL は、別の項目を
  名指ししていて、かつこの項目自身の判定がある場合だけ対象外にします。クレームがない場合や、項目ごとの
  判定がない場合は、これまでどおり共有ファイルで判定します。

### 確認済み
- **`hooks/hooks.json` の `if: Write(**/reports/**)` は、作業ディレクトリの外のレポートにも一致します。**
  プロジェクト直下、サブディレクトリ、`--add-dir` で追加したディレクトリの 3 か所にレポートを書かせ、
  3 件ともフィルタ付きのフックが動くことを確かめました。
- **`/architect:report` と `/product:report` は、0.85.4 の名前空間付きキーを書きます。** `report` の記録を
  相手側のパイプラインが持つプロジェクトでそれぞれ実行しました。どちらも相手の記録を残したまま、
  `architect:report`、`product:report` に自分の記録を書きました。

### 未検証
- Backlog Delivery の実行は行っていません。この指示からエージェントが項目ごとの判定ファイルを実際に書く
  場面は、まだ確かめていません。
- メインのチェックアウトから実行する `gh pr merge <n>` / `glab mr merge <n>` は、チェックアウトを
  指さないので項目を特定できません。この場合は共有ファイルで判定します。
- オーケストレーター（`/architect:pipeline`、`/architect:start`、`/product:start`）経由の名前空間付きキーと、
  0.85.3 の Backlog Delivery の修正は、実行して確かめていません。

## [0.85.4] - 2026-12-12

0.85.2 のツールキット全体レビューで残っていた最後の指摘を直しました。両方のパイプラインが定義するフェーズ名は、
レジストリに片方の記録しか持てませんでした（Issue #349、PR #353）。コマンドやフラグの追加・削除はありません。
既存の `work/pipeline-progress.json` は、これまでどおり読めます。

### 修正
- **後から実行したパイプラインが、`map-domains`・`design-api`・`create-domain-story`・`report` の相手側の記録を
  上書きしなくなりました。** この 4 つの名前は両方のマニフェストにあり、レジストリのキーはフェーズ名です。
  そのため、product の実行の後に `/architect:pipeline` を実行すると（逆の順でも）、相手側の成果物の一覧、
  要約、完了時刻が置き換わっていました。共有名を先に記録したパイプラインは、接頭辞なしのキーをそのまま持ちます。
  もう一方は相手の記録に触れず、自分の記録を `<plugin>:<phase>`（`phases["architect:design-api"]`、
  `phases["product:report"]`）に書きます。`work/token-usage.json` がすでに使っている書き方です。
  ルールは `skills/common/progress-registry.md` の「One Registry, Two Pipelines」にあり、
  `/architect:pipeline`、`/architect:start`、`/product:start`、両方の `init-output` と `report`、product 側の
  `map-domains`・`design-api`・`create-domain-story` が、それぞれ自分のキーを示します。
- **ツールは、このキーをそのパイプラインのフェーズとして読みます。** 対象は、ステータスのダッシュボード
  （`tools/lib/pipeline_status_data.py`）、トークン使用量のフック（`hooks/record_token_usage.py`。台帳の
  バケット名で接頭辞が二重になりません）、監査ログ（`tools/lib/audit_log.py`。イベントには接頭辞なしの
  フェーズ名と、`plugin` にパイプライン名が入ります）、レポートの検査、成果の採点です。
- **`/product:adapt-change` は、影響範囲をノードのファイルの置き場所で振り分けます**（`reports/00_core/` 〜
  `05_adaptation/` が product 側）。これまではノードの `skill` フィールドで分けていましたが、共有名の
  4 つのスキルは両方のパイプラインで同じ `skill` を書きます。そのため、architect の `design-api` が書いた
  `ADR-` ノードが product のノードと見なされ、`## Architect-Side Impact` に報告されずに再実行の対象に
  なる可能性がありました。

### 変更
- `tools/docs_consistency.test.py` は、レジストリの説明にこのルールがあること、共有名を記録するすべての
  スキルが自分のキーを示していることを確認します。

### 未検証
- パイプラインの実行は行っていません。両方のパイプラインの記録が並んだレジストリで読み手側は確認しましたが、
  この指示からエージェントが実際にこのキーを書く場面は、まだ確かめていません。

## [0.85.3] - 2026-12-12

0.85.2 のツールキット全体レビューで見つかった不具合を直しました。8 つの領域を並行して読み、各領域の上位の
指摘をコード・スキル・同梱バンドルと突き合わせて確認しています（Issue #337〜#347、追跡 #348、PR #351）。
コマンド、フラグ、`argument-hint` の追加・削除はありません。人が判断するゲートは、従来と同じか、より厳しくなっています。

### 修正
- **ゲートのフックが、よくある書き方の push を通していました**（`hooks/block-on-gate-fail.sh`、#337）。
  判定が FAIL でも、プロジェクトの外からの `cd <project> && git push` や `git -C <project> push`、
  `--dry-run` の後に続く本物の push、`/usr/bin/git`、`bash -c '…'` / `eval`、空白を含むオプション値、
  PR/MR を作成・マージする `gh api` / `glab api` が通っていました。1 行のコマンドに含まれる引き渡しを
  すべて判定し、作業ディレクトリに加えて、それぞれが対象とするディレクトリでも判定を調べます。
  `python3` が無い環境では、黙って通さず警告を出します。
- **`merge-issue --dry-run` はマージ済みの PR/MR でも何も書き込まず、マージはレビュー済みのコミットに固定されます**
  （`skills/merge-issue/SKILL.md`、#339）。`gh pr merge --match-head-commit <reviewed_head>`、
  `glab mr merge --sha <reviewed_head> --auto-merge=false` を使います。事前確認の途中でリベースや更新を
  したブランチはマージせず、`/architect:review-issue` に戻します。
- **統合ブランチもゲートを通ります**（`skills/deliver-backlog/SKILL.md`、#339）。既定ブランチへの PR/MR は
  push と PR の確認の後に作成し、マージは merge-issue の事前確認（CI、コンフリクト、必須の承認）を通します。
  Issue のブランチは統合ブランチから切ります。
- **`export-backlog --update` がトラッカーの状態を巻き戻さなくなりました**（#340）。タイトルと本文を同期し、
  足りない初期ラベルを足すだけで、`status::*` と `claim::*` には触れません。ラベルの作成は承認ゲートの後に
  行い、`--dry-run` では行いません。
- **`/architect:review-issue` は Issue のワークツリーで作業し**、競合したクレームを解放します。トラッカーに
  ラベルが無いローカルのクレームについて食い違っていた 2 つの指示をそろえました。`estimate-backlog` は
  `--auto` を定義し（`--write-tracker` の承認には答えません）、マニフェストを `shared-update` 経由で書きます。
  `capture-followup` を呼ぶ側は `--parent` を渡します（#340）。
- **ScalarDB 3.20 で削除された 2 フェーズコミットのインターフェイスを、新規の作業に勧めなくなりました**（#341）。
  `/scalardb:scaffold`、`/scalardb:config`、`skills/common/references/interface-matrix.md` は、組み合わせ
  2・4・6 を 3.19 以前に固定したプロジェクト専用とし、それ以外はマルチストレージの 1 フェーズトランザクション、
  Microservice Transaction API、SQL の `GLOBAL_TRANSACTION` モードへ案内します。「3.19 で非推奨」と書く箇所には、
  必ず 3.20 での削除も書きました。
- **移行まわりの記述を 3.20 のバンドルに合わせました**（#342）。`BIGINT` は -2^63 〜 2^63 - 1 で、-2^53 〜 2^53 の
  制限とその検査は Cosmos DB for NoSQL とオブジェクトストレージだけです（`database-adapters.md`）。Oracle の
  インポートでは `NUMBER` は `BIGINT` / `DOUBLE` になり、`BOOLEAN` は上書き指定のときだけ、`NCHAR` /
  `NVARCHAR2` は 3.20 で拒否されます（`schema-loader-import.md`、リリースノート）。
  `scalar.db.consensus_commit.serializable_strategy` を移行テンプレートと `configuration-reference.md` から
  外しました。ABAC・ベクトル検索・リモートレプリケーションは Public Preview です。ストレージの値に `s3`、
  `blob-storage`、`cloud-storage` を加えました。
- **`--profile=poc` で `/architect:design-api` が必須入力なしに始まることがなくなりました**（#343）。
  トランザクションの入力は、データ層のフェーズが実行プロファイルに含まれるときだけ必須です。マニフェストは
  design-api をその後に並べます。`/architect:redesign` はグリーンフィールドでの入力を明記し、グリーンフィールドで
  外れるフェーズは `skipped`（`greenfield path`）と記録します。`--skip-{phase}` の扱いも明文化しました。
- **レビューの統合は、今回の実行で走った観点だけを数えます**（`skills/review-synthesizer/SKILL.md`、#343）。
  以前の実行が残したファイルは無視し、観点が 2 つに満たなければ `FAIL` です。
- **プロダクトのフェーズは検証ゲートを待ちます**（`skills/product/start/SKILL.md`、#347）。プロファイルで
  `validate-assumptions` より後に並ぶフェーズは、判定が `go` になるまで始まりません。保存済みの `no-go` は
  どのプロファイルも止め、architect への引き継ぎでは、`go` でない判定を成果物を引き継ぐ前に報告します。
- **`/infra:design` と `/infra:start` は `infrastructure-architecture.md` を読みます**（#347）。
  `/architect:design-infrastructure` が実際に書くファイルです。ほかに、引き継ぎ時の判定を
  Adopt / Conditional / Reject にそろえ、ペルソナの発言を創作しないようにし、`--profile` だけでは対話を
  省かないようにし、`docs/design.md` §1.5 の規則番号を直しました。
- **`/architect:review-report` は、判定が違う、または無いレポートを通さなくなりました**
  （`tools/lib/report_review.py`、#344）。判定はラベルの隣にある語として比べ、統合が完了しているのに
  `review-synthesis.json` を読めない場合は重大な指摘にします。
- **ワークショップの回答を取り込んでも `work/context.md` が壊れなくなりました**
  （`tools/lib/workshop_sheet.py`、#344）。すべてのセルをエスケープし直し、改行コードを保ち、ロックを取った
  うえでファイルを置き換えます。
- **`worktree add` は、渡されたプロジェクトディレクトリにクレームを置きます**
  （`tools/lib/backlog_claims.py`、#344）。リポジトリのサブディレクトリにあるプロジェクトで、1 つの Issue を
  2 人が持てる状態を防ぎます。
- エージェントの効果は、記録された作業時間どうしでだけ比べます。読み取れない JUnit ファイルは、
  読み飛ばさずエラーに数えます。`estimates.json` と `calibration.json` はロックを取って書きます（#344）。
- トークンの記録は、サブディレクトリへ `cd` した後もプロジェクトを見つけます。Mermaid の検証は、C4 の全種類、
  `%%` コメント、シーケンス図のメッセージ文、非対称のノード形を受け付けます。秘密情報の検査は、`glpat-`、
  Stripe の本番キー、認証情報入りの Oracle thin URL、全角の `：` / `＝`、日本語のキー名を検出します。
  リポジトリの Stop フックは、途中で打ち切られた実行の後に、同じツリーをもう一度判定します（#338）。
- `tools/docs-site.sh` は macOS の bash 3.2 で動き、監視プロセスを止めます。`tools/run-tests.sh` は
  `.claude/worktrees/` を探索しません。`tools/omnigent/load-skill.sh` は先頭の `/` を受け付け、自身の場所から
  ルートを決め、push・PR/MR・マージ・リモート Issue のゲートは `--auto` では省かれないと述べます。
  `tools/validate-cross-references.py` はコードブロックと外部規格の参照を無視します。
  `tools/eval-outcomes.sh` は、セッションが失敗しても採点まで進み、その後に終了コード 1 で終わります（#345）。
- 文書: `README.md` と `docs/getting-started.md` のスキル数（138 コマンド）、`--recurse-submodules` 付きの
  クローン手順、`/infra:<name>` の対応、`docs/scalardb-development_ja.md` に欠けていた 2 項目（#346）。

### 変更
- **統合ブランチを作るときは必ず確認し、どのフラグでもこの確認は省けません。** `--yes-pr --yes-merge` を付けた
  無人の実行も、ここで一度止まります。
- `tools/build-report.py` は、ローカルに Mermaid が無いとき、11.17.2 を整合性ハッシュ付きで読み込みます
  （バージョンは 2026-12-12 に `npm view` で確認）。
- `tools/docs_consistency.test.py` は、文中の件数をマーケットプレイスの定義から導き、ScalarDB の記述 3 点を
  固定します。`tools/validate-cross-references.test.py` を追加しました（77 スイート）。
- 3.20 のバンドル自体が食い違っている箇所は、どちらかを選ばず両方を記録しました。3.19 での `VALIDATE`、
  インポート時の `NCHAR` / `NVARCHAR2`、Core での `active_transaction_management.expiration_time_millis` の
  既定値、Core で 2 フェーズコミット API の代わりになるもの、の 4 点です。

### 未検証
- 有償の eval とパイプラインの実行は行っていません。スキルの文面は読み合わせとスイートで確認したもので、
  セッションで動かしてはいません。
- `if: Write(**/reports/**)` のフック条件が作業ディレクトリの外のレポートに効くかどうか、
  `deliver-backlog --parallel` で Issue どうしが 1 つの判定ファイルを共有する点。
- 未対応: 両方のパイプラインが定義するフェーズ名は、レジストリに片方の記録しか持てません（#349）。

## [0.85.2] - 2026-12-12

ScalarDB Native JDBC の規則を、バンドルの 3.20 系ページと突き合わせて直しました（Issue #334、PR #335）。
コマンドの追加・削除はありません。

### 修正
- **Oracle では `scalar.db.jdbc.isolation_level` に `REPEATABLE_READ` を使えません。** 規則は全エンジンで
  この値としていましたが、Oracle の JDBC ドライバーが拒否し（`ORA-17030`）、ScalarDB の接続プールが起動
  しません。インライン形式のテーブルは `READ_COMMITTED`、分離形式は `SERIALIZABLE` です。
- **`scalardb-native-tools add` というコマンドはありません。** アプリケーションの稼働中にテーブルを足す
  ときは、`setup` をもう一度実行し、カタログの有効期間が過ぎてから ScalarDB の書き込みを許可します。

### 変更
- 規則に次を追加しました。読み取り専用トランザクションの READ COMMITTED、MySQL / MariaDB / SQL Server の
  SERIALIZABLE で ScalarDB 側の接続に設定する短いロック待ち、SQLState `57014`・`25001`・`25P02`、
  検査されない読み取りに RIGHT / FULL JOIN、READ COMMITTED での upsert の競合、キー列は `INTEGER` /
  `BIGINT`、エンジンごとの文の制約、Oracle でドライバーを上げたあとの `setup` の再実行。
- 規則はバンドルのページに合わせています。ページの内容はドライバー 3.20.2 です（索引の表記は 3.20.1）。

### 未検証
- ドライバーは動かしていません。バンドルのページを読んだ結果です。スキルをモデルで実行しての確認も
  していません。

## [0.85.1] - 2026-12-12

0.85.0 で「未確認」とした 7 点を確定しました（Issue #331、PR #332）。5 点は 3.20.2 のリリースと現行の
公式ドキュメントで確認し、2 点は Scalar 社の回答によります。コマンドの追加・削除はありません。

### 変更
- **SQL のグローバルトランザクションは 3.20 で使えます。ScalarDB Cluster 経由のみです。** ScalarDB SQL と
  その JDBC ドライバーの `GLOBAL_TRANSACTION` モード（`BEGIN BRANCH` / `END BRANCH`）です。ダイレクトモードは
  拒否し、Spring Data JDBC には経路がありません。パターンガイドの「CRUD のみ」はリリースより遅れています。
- **PostgreSQL ワイヤープロトコルのセッションは、サービスをまたぐトランザクションに参加できません。**
  サービス間トランザクションは ScalarDB クライアントで書きます。
- **Cluster の PostgreSQL ワイヤープロトコルは Enterprise Premium です**（Scalar 社の回答。リリースノートは
  Enterprise とだけ記載）。「Premium の SQL を契約していなくても使える代替」という記述は削除しました。
- **リモートレプリケーション中のクラスターは参加ノードになれません。** 分離クラスターのグローバル
  トランザクションとは併用できないので、共有クラスターか ScalarDB Saga を使います。
- **.NET クライアント SDK は Microservice Transaction API に未対応です。** ほかの Java 以外のクライアントも
  文書化されていません。
- **ScalarDB Analytics は 3.20 から 2 版あります。** Community（Apache-2.0、ライセンスキーもメータリングも
  不要）と Enterprise Option（両方必要）です。`design-scalardb-analytics` は版を明記し、`estimate-cost` は
  版ごとに見積もります。
- **ScalarDB Saga は、独自のライセンスでサポート対象です**（Scalar 社の回答）。エンジンは Apache-2.0 のままで、
  動かすのに Enterprise エディションは不要です。`estimate-cost` はサポートライセンスを別の行として出します。
- `review-scalardb` は、分離クラスターの設計でこれらを 1 つずつ確認します。

### 未検証
- 実際の ScalarDB 環境では何も動かしていません。リリースとドキュメントを読んだ結果です。スキルをモデルで
  実行しての確認もしていません。

## [0.85.0] - 2026-12-12

ScalarDB に関する記述を、2026-12-02 版のナレッジバンドルと突き合わせて直しました。対象は PostgreSQL
インターフェース、サービス間トランザクション、ScalarDB Saga、ScalarDB Analytics です（Issue #318〜#323、
PR #324〜#329）。コマンドの追加・削除はありません。

### 変更
- **ナレッジバンドルを `975847d` に更新**（v1.4.0、2026-12-02 ビルド、#318）。PostgreSQL フロントエンド 3.20.2
  と、新しい 2 製品（ScalarDB Native JDBC 3.20、ScalarDB Analytics Labs）を含みます。Native JDBC は
  「バンドル外」ではなくなりました。
- **「共有クラスターを優先」「2PC は 2〜3 サービスまで」はツールキットの方針**と明示しました（#320）。
  ScalarDB の推奨としては書きません。パターンガイドは、どちらのパターンも既定ではないとしています。
  分離クラスターについてドキュメントが述べている制約（Transaction Coordinator はクライアントを認証しない、
  リモートレプリケーション、Java 以外のクライアント、SQL のグローバルトランザクションの記述の食い違い）を
  規則に並べ、`review-scalardb` が確認します。
- **`postgres_sql` 経路で `MERGE` を受け付けます**（#321）。フロントエンドは 3.20.2 から `MERGE` を実行
  します。マニフェスト検査は拒否しなくなり、生成されるチェックリストが必要なパッチレベルを示します。
- **`postgres_sql` を対話の既定にするのは、移行元が PostgreSQL のときだけ**です（#321）。Oracle / MySQL では
  下書きの経路が既定で、書き換え経路は選択肢です。`--auto` と `--postgres-sql` の組み合わせは変わりません。
- **`migrate-postgresql` の最後に、SQL 移行と PostgreSQL ワイヤープロトコルへの案内**を足しました（#321）。
- **Saga のチェックリストは ScalarDB Saga を前提**にしました（#322）。回復戦略とピボット、前進側だけに効く
  リトライ方針、分離性、エンジン自身の状態ストアと回復の仕組みを設計します。手作りのオーケストレーターは
  ADR に記録する逸脱です。
- **`design-scalardb-analytics` を製品ドキュメントから書き直しました**（#323）。カタログサーバー・メタデータ
  DB・Apache Spark の構成、カタログサーバーは単一インスタンス、ScalarDB Core 経由の `READ_COMMITTED` の
  全件スキャン、ライセンスとメータリングは要確認、を述べます。`define-requirements` は分析の候補を記録し、
  `design-infrastructure` と `estimate-cost` は Analytics の設計があれば読みます。

### 修正
- **2PC の API は 3.20 で「非推奨」ではなく「削除」**です（#319）。Core、Cluster クライアント、ScalarDB SQL
  （`TWO_PHASE_COMMIT_TRANSACTION`、`PREPARE`、`VALIDATE`）、Spring Data、GraphQL のすべてです。スキルと
  規則のコード例には「ScalarDB 3.19 以前のみ」と書き、書かれていない例があるとスイートが落ちます。
- **PostgreSQL インターフェース**（#321）: ミリ秒より細かいタイムスタンプの書き込みは、精度が落ちるのでは
  なくエラーになります。2 つの配置形態それぞれの `scalar.db.postgres.auth` の既定値を書きました。
- **Saga**（#322）: `SAGA` モードのステップには必ず補償が要ります（なくてもよいと書いていました）。
  「エディションもライセンスも関係しない」という記述は、バンドルが述べている内容に置き換えました。
- **Analytics**（#323）: 製品にない「タイムライン整合の読み取り設定」を求めなくなりました。
- **ダッシュボードのモデル表示**（#323）: `design-scalardb-analytics`、`generate-scalardb-code`、
  `design-infrastructure`、`report-token-cost` を各 SKILL.md の宣言に合わせました。実際に動くモデルは
  変わりません。

### 未確認（規則にもそう書いてあります）
SQL のグローバルトランザクション、PostgreSQL のセッションがグローバルトランザクションに参加できるか、
ワイヤープロトコルを含む Enterprise のエディション、リモートレプリケーション中の Coordinator の
トランザクション、Java 以外のクライアントからの Microservice Transaction API、ScalarDB Analytics の
ライセンスとメータリング、ScalarDB Saga がサポート契約の対象か。

## [0.84.0] - 2026-12-12

不合格の項目を引き渡さないためのフックと、v0.69.0 のレビューで持ち越していた最後の項目です
（Issue #309・#311〜#313、PR #310・#314〜#316）。コマンドの追加・削除はありません。

### 追加
- **品質ゲートの判定が FAIL のあいだ、push・PR 作成・マージを止めます**（#313）。
  `hooks/block-on-gate-fail.sh` は Bash に対する `PreToolUse` フックです。作業ディレクトリかその上位
  （git worktree からは本体のチェックアウトの上位）にあるパイプラインのプロジェクトで、
  `reports/09_verification/quality-gate.json` の判定が FAIL のとき、`git push`（`--dry-run` を除く）、
  `gh pr create|merge`、`glab mr create|merge` を拒否します。パイプラインのプロジェクトでない場合、
  判定ファイルがない・読めない場合、PASS と CONDITIONAL の場合は何もしません。フックのないランタイムでは、
  それぞれの前に `hooks/block-on-gate-fail.sh <プロジェクト>` を実行します。0 以外なら中止です。

### 変更
- **移行した SQL 文の `unit` の証明は、テストの実行結果を指します**（#312）。`verification.test_results` に
  プロジェクト内の JUnit XML を列挙します。テストが 1 件以上あり、`verified` なら失敗もエラーもないこと、
  `failed` なら 1 件以上あることが必要です。証拠のメモだけでは、マニフェストの検証を通らなくなりました。
- **`plan_validate` は検証方法ではなくなりました**（#312）。これを出すツールも手順もなかったためです。
  `plan` の文は `difftest` か `unit` で証明します。記録済みのマニフェストは検証で落ちます。
- **`/infra:design --auto` は、環境やクラウドが決まっていなければ止まります**（#311）。Step 0 で両方を
  確定してから設計に入ります。`--auto` で `--env` か `--cloud` がなければ停止し、`unasked` として記録します。

### 修正
- **サーバーに拒否されていた Oracle のカタログ問い合わせ**（#309）。データディクショナリにない列名を
  使っていたため、オブジェクト権限・列権限・ディレクトリ権限・ビューの列・マテリアライズドビューの
  リフレッシュ予定が常に空でした。ビューが存在しない場合（`ORA-00942`）は注記として表示し、それ以外の
  拒否は警告のままです。

### 含まれないもの
- フックはコマンドの文字列を見るので、コマンドが呼び出すスクリプトの中の push は検出できません。
  判定ファイルはプロジェクトに 1 つなので、別の項目が残した FAIL でも、ゲートを再実行するまで止まります。
  確認は手で組み立てたイベントで行い、Claude Code のセッションからは発火させていません。
- マニフェストの検証は、指定されたテストがその文を実際に実行しているかどうかまでは確かめられません。
- Oracle の問い合わせは Oracle Free 23 でだけ確認しました。
- このリリースでは、どのスキルもモデルで実行していません。

## [0.83.0] - 2026-12-12

データベースのスキーマ抽出スクリプトを共通のアダプター層に通し、アウトカム評価で実行時の
オーケストレーションを測れるようにしました（Issue #218・#221、PR #306・#307）。コマンドの追加・削除は
ありません。

### 変更
- **`migrate-*` の抽出スクリプトは、アダプター層を通して Python のドライバーで接続します**（#218）。
  `/architect:investigate-db-live` と同じ層です（`skills/common/database-investigation/scripts/core/extraction.py`）。
  `pymysql`・`cryptography`・`psycopg[binary]`・`oracledb` を入れてください。`psql`、SQL*Plus、
  `mysql-connector-python` は使わなくなり、`POSTGRES_PSQL_PATH`・`ORACLE_SQLPLUS_PATH`・`ORACLE_HOME`・
  `ORACLE_TNS_ADMIN` は読まれません。クライアントプログラムを起動しないので、パスワードが
  コマンドラインやスクリプトファイルに載ることもありません。
- **ループバック以外の Oracle には、サーバー名を検証する TCPS で接続します**。`ORACLE_WALLET_LOCATION` と
  `ORACLE_WALLET_PASSWORD_ENV` を追加しました。平文の TCP だけ、またはネイティブ・ネットワーク暗号化だけの
  リスナーには、別のマシンから接続できません。暗号化を無効にする設定はありません。
- **3 つの移行スキルの接続テストは、抽出スクリプト自身の `--test` を実行します**
  （`skills/common/subagents/*/0-test-connection.md`）。抽出と同じ条件で拒否され、同じように暗号化されます。
- Oracle のサーバーが拒否した問い合わせは、警告を出して 0 行として扱います。これまでは何も言わずに
  空の結果として読んでいました。

### 追加
- **アウトカム指標 `orchestration`**（#221、`tools/lib/outcome_graders.py`）。同時に進行したフェーズ数の最大、
  マニフェストのモデルでトークンを使っていない完了フェーズ、必須の依存先が完了する前に始まった
  フェーズを、実行が残した台帳と監査ログから読み取ります。3 つのアウトカムタスクにしきい値を入れました。
- `tools/eval-outcomes.sh run` がスコアカードに `run_manifest` を記録します。ツールキットのコミット、
  未コミットの変更の有無、バージョン、`claude` CLI のバージョン、コマンドです。
- 3 つの参照スコアカードに `regrade` を加えました。同じ実行結果を、このバージョンのグレーダーで
  採点し直したものです。3 つとも、同時進行は 3 フェーズ以内、モデルの不一致なし、依存先より先に
  始まったフェーズなしでした。

### 修正
- **MySQL 8**: インデックスと CHECK 制約の問い合わせが存在しない列名を使っていて、どちらも常に空でした。
- **PostgreSQL**: 改行や `|` を含む値があると、その行ごと落ちていました（関数本体、複数行コメントの
  付いたテーブル、ビュー定義）。
- PostgreSQL と Oracle の抽出スクリプトが出す移行順序が、実行のたびに変わっていました。

### 含まれないもの
- Oracle のカタログ問い合わせ 5 つは Oracle 23 で拒否されます（`ALL_TAB_PRIVS`・`ALL_COL_PRIVS`・
  `ALL_CONTEXT` とビューの問い合わせ 2 つの列名の誤り）。以前は黙って空でしたが、今は警告が出ます。
- 抽出スクリプトは MySQL 8.4、PostgreSQL 16.4、Oracle Free 23 に対して、ループバックで最後まで
  実行しました。リモートホストへの TLS 接続は試していません。
- 参照スコアカードは 0.65.2〜0.67.0 の実行のままです。新しいモデル実行はしていないので、
  `run_manifest` の入ったカードはまだありません。このリリースでは、どのスキルもモデルで実行していません。

## [0.82.1] - 2026-12-12

v0.69.0 の全体レビューで残っていた指摘（Issue #216〜#223、PR #295〜#302）と、ScalarDB の利用判定に関する
#210 の続き（Issue #303、PR #304）を修正しました。コマンドの追加・削除はありません。

### 変更
- **ライブ DB への接続が、既定でより多くを拒否します**（#218）。ホスト名に `prod`・`production`・`prd` を
  含むか、`NEXUS_PRODUCTION_HOSTS` に一致するホストは、明示的に許可しないかぎり接続前に拒否します
  （接続設定の `allow_production`、抽出スクリプトでは `MYSQL_ALLOW_PRODUCTION` /
  `POSTGRES_ALLOW_PRODUCTION` / `ORACLE_ALLOW_PRODUCTION`）。MySQL と PostgreSQL の抽出スクリプトは、
  CA 証明書（`MYSQL_SSL_CA`、`POSTGRES_SSL_ROOT_CERT`）のないリモート接続を拒否し、読み取り専用の
  セッションで接続します。Oracle は読み取り専用トランザクションで実行します
  （`skills/common/database-investigation/scripts/core/target_guard.py`）。
- **`options.scalardb_enabled` が未記録のとき、`true` ではなく「未決定」として扱います**（#303）。
  ダッシュボードは、オプション、`scalardb-applicability.md` の frontmatter（`scalardb_enabled`）、
  片方の経路だけが書いた成果物の順に判定します。どれもなければ `design-scalardb` と
  `design-data-layer` の両方を保留にし、警告を出します。`/architect:define-requirements` が結果を
  記録し、2 つの設計スキルも単独実行時に記録します（逆の決定は上書きしません）。
- **インフラの決定記録を別系列にしました**（#223）。`/infra:design` は `IADR-<NNN>` を
  `iadr-<NNN>-<slug>.md` に書き、architect の ADR と番号が重ならなくなりました。
  `reports/08_infrastructure/adr/` にある既存の `adr-…` ファイルは改名しません。
- `/architect:pipeline` のフラグは `--resume-from=<phase-name>` と `--rerun-from=<phase-name>` です（#216）。
- `argument-hint` は引数を取るスキルにだけ必須としました。ScalarDB とコード生成の 7 スキルに
  `[--confirm-versions|--no-confirm-versions]` を追加しています（#222）。
- マーケットプレイスの `metadata.version` をプラグインのバージョンにそろえました（#220）。

### 修正
- **pipeline と start**（#216）: 並列グループのスタンプを 3 フェーズずつにしました。依存先の失敗で
  スキップされたフェーズは保留として表示し、再開時に実行します。`/architect:start` が学習ルールに
  ついて尋ねる質問は 1 回 4 件までです。
- **Backlog Delivery**（#217）: `/architect:review-issue` がレビューした先頭コミットを記録し、
  `/architect:merge-issue` はその後に先頭が動いた PR をマージしません。品質ゲートは `test:` コミットで
  テストを実行して Red を確認します。sub-agent の戻り値は `STATUS:` / `COMMITS:` の行で終わり、
  git と照合します。
- **トークン記録フック**（#219）: 書きかけのトランスクリプト行を読み飛ばさず、次回に数えます。
  壊れた `work/token-usage.json` は置き換えずに `.bad-<日時>` へ退避します。
- **スキル本文**（#222）: OCC 競合率の目標を、根拠のない 5% から NFR 由来に変えました。
  `generate-scalardb-code` の誤った引用と削除済みのテスト名を直し、`review-code` の検査を 17 項目に
  そろえ、`design-api` の出力に `api-style-approvals.json` を加えました。
- **product と要件定義**（#223）: `/product:map-domains`・`/product:design-api`・
  `/product:create-domain-story` が `plugin: "product"` 付きでレジストリにスタンプします。
  `/architect:define-requirements` は `plugin: "architect"` を付け、`work/traceability.json` は
  ノードがあるときだけ「あり」と判定します。
- **ドキュメント**（#220）: `AGENTS.md` のランタイム語彙表に 3 行を追加し、`workflow/` と `research/` を
  説明に加え、Python 依存を「任意」と書いていた箇所を直しました。
- **テスト**（#221）: 3 つの参照スコアカードに、過去の記録であり再採点できないことを明記しました。
  doctor のスイートは、`claude` がなくても代役を置いて実際に検査します。

### 含まれないもの
- #218 は開いたままです。抽出スクリプトはまだアダプター層を通っておらず、SQL*Plus の接続は
  暗号化されません。
- #221 は開いたままです。参照スコアカードは再採点していません（タスクごとに有料の実行が必要です）。
- このリリースでは、どのスキルもモデルで実行していません。抽出スクリプトの変更は、実際の
  MySQL・PostgreSQL・Oracle では試していません。

## [0.82.0] - 2026-12-12

証跡にもとづくシステム移行パイプライン（#248）の残りをすべて追加しました。差分検証、レディネスゲート、
オーケストレーターとそのサンプル、ウェーブ段階（共存、データ移行、カットオーバー、共存検証、
リプレイとシャドー）、ステータスダッシュボードと廃止ゲートです（Issue #254〜#263、PR #283〜#292）。
12 のスキルをまとめたガイドも加えました（PR #293）。

### 追加
- **9 つのコマンド**（拡張ティア。コマンドは 138 個になりました）:
  - `/architect:verify-behavioral-equivalence`（sonnet）: 1 つのシナリオを両方のアダプタで実行し、
    観測結果を比較します。結果は `equivalent`、`approved_change`、不一致のいずれかです
    （`tools/lib/migration_diff.py`）。
  - `/architect:assess-migration-readiness`（sonnet）: バージョン管理された分母の 11 の次元で
    カバレッジを測り、承認済みのしきい値と比べて、レディネスゲートを実行します
    （`tools/lib/migration_readiness.py`）。
  - `/architect:migrate-system`（opus）: 入口です。オフラインの 6 フェーズを順に実行し、中断した
    実行を再開し、上流の変更で古くなったフェーズをやり直し、4 つの人のゲート（`catalog_review`、
    `contract_approval`、`adapter_review`、`readiness_decision`）で止まります
    （`tools/lib/migration_run.py`、状態は `work/migration-run.json`）。
  - `/architect:design-migration-bridge`（opus）: 移行をウェーブに分けます。共有される状態の
    書き手は、どのウェーブでも 1 つだけです（`tools/lib/migration_waves.py`）。
  - `/architect:design-data-migration`（opus）: スナップショット、変更の取り込み、照合を設計します。
    `tools/lib/migration_reconcile.py` はサンプルの変更ストリームを冪等に適用し、同じ
    ウォーターマークでだけ照合します。
  - `/architect:design-cutover`（opus）: ウェーブごとの手順書を書きます。
    `tools/lib/migration_cutover.py` がリハーサルのログを判定し、承認には `happy_path` と
    `failure_during_transfer` の合格が必要です。
  - `/architect:verify-coexistence`（sonnet）: 名前を付けた不変条件を途中の状態でも検査します。
    ウェーブごとに 7 つの分類のシナリオが必要です（`tools/lib/migration_coexistence.py`）。
  - `/architect:design-replay-shadow`（opus）: 取得、サニタイズ、リプレイ、シャドーの隔離を
    設計します。`tools/lib/migration_replay.py` はサニタイズされていないファイルを拒否し、本番に
    届いた実行を不合格にします。
  - `/architect:plan-decommission`（opus。`--status-only` でダッシュボードだけ）: すべての成果物から
    移行の現在地を計算し、廃止ゲートを実行します。サインオフには根拠のフィンガープリントが付きます
    （`tools/lib/migration_status.py`）。
- コア移行成果物の **スキーマ v6 と v7**: `migration-verification.json`（9 つ目。共通モデルの効果に
  任意の `ordered` を追加）と `migration-readiness.json`（10 個目。証拠の種類に `readiness_gate` を
  追加）。古いプロジェクトを昇格しても、何も作り足されません。
- **6 つのステージ成果物**。それぞれ独自の `schema_version` を持ち、スキーマは
  `skills/common/system-migration/stages/` にあります: `migration-waves.json`、
  `data-migration.json`、`cutover-runbook.json`、`coexistence-verification.json`、
  `replay-shadow.json`、`decommission-plan.json`。任意で、存在すれば検証されます
  （`tools/lib/migration_stage.py`）。
- **`samples/migration-shop/`**: レガシープログラム、3 サービスの新システム、仕込んだ 10 の欠陥と
  9 つの隠し方、その正解データです。`python3 samples/migration-shop/evaluate.py` はモデルも
  ネットワークも使いません。
- `rules/system-migration.md` §13〜§21 と、ツールごとのスイート（`tools/lib/migration_*.test.py`）。
- **`docs/system-migration.md`** と `docs/system-migration_ja.md`。README、スキルリファレンス、
  getting started からリンクしています。

### 変更
- 差分検証は、承認済みの差異が「順序を持たない」と宣言した効果の行を、順不同で照合します。

### 含まれないもの
- どのスキルもモデルでは実行していません。スイートで使うリハーサルのログ、共存トレース、リプレイの
  シーケンスは合成データです。
- ツールが判定するのは、ハーネスが記録したものです。記録されなかった書き込みや配信は見えません。
- 本番に対しては何も行いません。取得、複製、カットオーバー、廃止の各手順を実行するのはチームです。

## [0.81.0] - 2026-12-11

証跡にもとづくシステム移行パイプライン（#248）の 4 つ目のスキルとして、検証用アダプタを追加しました。
API もスキーマも異なるレガシーとターゲットに対して、同じ業務シナリオを実行できます
（Issue #253、PR #281）。

### 追加
- **`/architect:generate-migration-adapters`**（拡張ティア、sonnet。コマンドは 129 個になりました）:
  振る舞い契約から、技術に依存しない語彙（操作・状態・副作用・エラー分類）を導き、システムごとの
  宣言的な `ADP-` アダプタを `http`・`cli`・`db` の経路で書きます。アダプタは検証用で、ターゲットが
  出荷する腐敗防止層とは分けて置きます。
- 8 つ目の移行成果物 **`migration-adapters.json`**（**スキーマ v5**）。既存の 7 成果物は変わりません。
  v1〜v4 のプロジェクトを昇格しても、アダプタは作られません。
- **`tools/lib/migration_adapter.py`**（`check`、`run`）: アダプタを解釈する実行ランタイムです。
  リセット → 準備 → 実行 → 観測の順に動き、シナリオの観測結果を共通の形で返します。
  - アダプタにできるのは、名前の付け替え・型変換・表によるコードの読み替えだけです。式、条件、
    既定値、状態を観測するクエリの中の関数は検証エラーになります。
  - システムが返した項目は、取り込むか、理由を付けて無視するかのどちらかです。どちらでもない
    項目があれば実行が止まります。システムが見せられないものは `$not_observed` として残ります。
  - リセットが効いていない場合と、初期状態がシナリオと合わない場合は、操作を実行する前に
    ブロックします。接続の失敗もブロックで、業務エラーとは扱いません。
  - 環境に本番は指定できません。HTTP の接続先は、列挙したホスト以外はこのマシンだけです。
    外部への送信は、マニフェストが本番変更を承認していない限り、スタブか遮断です。
  - 認証情報は `${env:NAME}` の参照で渡します。未設定なら失敗し、代わりの値は使いません。
    解決した値は結果の中でマスクされます。
- `rules/system-migration.md` §12 と、スイート `tools/lib/migration_adapter.test.py`。模擬システムを
  2 つ起動し、同じシナリオを両方で実行します。

### 含まれないもの
- 2 つの観測結果を突き合わせて合否を決めるのは、差分検証ランタイム（#254）の役割です。スキルの
  モデルでの実走はまだで、#257 の範囲です。

## [0.80.0] - 2026-12-11

証跡にもとづくシステム移行パイプライン（#248）の 3 つ目のスキルとして、振る舞い契約とマッピングを
追加しました。ターゲットシステムが果たすべきことと、レガシーの各振る舞いの行き先を決めます
（Issue #252、PR #279）。

### 追加
- **`/architect:define-behavioral-contracts`**（拡張ティア、opus。コマンドは 128 個になりました）:
  技術に依存しない `BCT-` の契約を given / when / then の形で書き、レガシーの振る舞いから
  ターゲットのサービスへの多対多の `MAP-` マッピングを作ります。実例マップ（`RULE-`、`EX-`）や
  受け入れシナリオが該当する場合は、その文言を引き写して参照します。契約・マッピング・ターゲット
  機能は、対応する `FR-` / `RULE-` / `EX-` / `AGG-` / `STM-` のノードへリンクします。スキルが書くのは
  下書きの契約と「提案」の逸脱までで、承認は指名された人が行います。`--auto` では何も承認されません。
- 移行成果物の**スキーマ v4**:
  - レガシーの振る舞いを動かすすべてのマッピングに「処遇」（`preserve`・`improve`・`retire`・
    `unknown`）を持たせました。`improve` と `retire` は逸脱を、`unknown` は未決の質問を参照します。
  - `target_inventory`: 設計に書かれたターゲット機能の一覧です。マッピングの行き先はこの中に
    なければならず、新規の機能はそれを求めている要求を示す必要があります。
  - 契約ごとの改訂番号（`revision`）と内容の指紋（`fingerprint`）。検証結果には、どの内容に
    対して実行したかの指紋を記録します。
  - 承認済みの逸脱の責任者（`owner`）。決定者・日時・理由と並べて記録します。
- **`tools/lib/behavior_contracts.py`**: `links` は、どのマッピングにも載っていない振る舞いと、
  どのマッピングも届いていないターゲット機能を列挙します。処遇ごとの振る舞い、複数サービスに
  分かれる振る舞い、複数をまとめるマッピング、承認済みと承認待ちの変更、既知の欠陥ごとの対応状況も
  出します。どちらかの側に行き先のないものがあるか、未決が残っている間は `mapping_is_complete` が
  false です。`revise` は内容が変わった契約の改訂番号を上げ、以前の検証結果を
  `verification.invalidated` へ移します。その契約は未検証に戻ります。
- `tools/lib/behavior_contracts.test.py`: 63 本目の契約スイート（111 チェック）。

### 変更
- 欠陥と判定された振る舞いは `observed` のまま残りますが、自動では受け入れられなくなりました。
  `preserve` でマッピングすること、`observed_legacy` を根拠にその振る舞いを含む契約を承認することは、
  検証エラーになります。
- `revise` を通さずに編集した契約と、実行していない内容に持ち越した検証結果は、検証エラーに
  なります。
- スキーマ v1〜v3 で書かれたプロジェクトは、そのまま検証とトレースが通り、
  `system_migration_artifacts.py upgrade` で書き換えられます。昇格では何も作り出しません。処遇は
  v3 の関係と参照済みの逸脱から読み替え、契約は改訂 1 として読み込みます。ターゲット機能の一覧は
  空で注記が付き、承認済みの逸脱の責任者は決定者と同じ人になります。
- `rules/system-migration.md` に §11（契約とマッピング）を追加しました。`docs/skill-reference.md` と
  `_ja`、`docs/pipeline-map.md`、`README.md`、`docs/rules-index.md`、`docs/test-suites.md` に
  スキル・件数・スイートを記載しました。

## [0.79.0] - 2026-12-11

証跡にもとづくシステム移行パイプライン（#248）の 2 つ目のスキルとして、移行ベースラインの取得を
追加しました。レガシーシステムを実際に動かして得た結果を、コードを読んで推定した内容と分けて
記録します（Issue #251、PR #277）。

### 追加
- **`/architect:capture-baseline`**（拡張ティア。コマンドは 127 個になりました）: 振る舞いカタログの
  シナリオ候補ごとに、隔離してリセットできる環境で時計と採番を固定し、レガシーシステムを 2 回
  実行します。初期状態・リクエスト列・応答・エラー・DB の変化・トランザクション結果・副作用を
  記録します。接点の選定、システムの起動、記録モードは
  `/architect:generate-characterization-tests` を呼び出して使います。モデルが決めるのは入力だけで、
  期待結果を出すのはレガシーシステムだけです。
- **`migration-baseline.json`**（ケースは `BSL-`、マスクは `MSK-`）: 7 つ目の移行成果物で、
  **スキーマ v3** として追加しました。期待値を書く欄はなく、ケースは自分の実行記録を指します。
  検証器はその記録を読んで項目単位で比較します。観測済みのケースには、動くレガシーシステム、
  検証済みのリセット、スキル自身が取った 2 回の実行記録が必要で、2 回の間で違った項目には
  提案者以外の指名された人が承認したマスクが必要です。業務上の値が違った場合、そのケースは
  「不安定」のままです。代替データベースを使うときは、何の代わりか、何を再現できないかを書き、
  各ケースが影響の有無を申告します。
- **`tools/lib/migration_baseline.py`**: `status` は観測済み・不安定・実行不能のケースを分けて数え、
  承認待ちのマスク、代替データベースの影響を受けるケース、試していないシナリオを列挙します。
  レガシーシステムが動かなかった場合、`observed_baseline` は false です。`promote` は観測済みの
  ケースをカタログへ反映します。実行結果が発見時の推定と食い違った場合は、推定をそのまま残し、
  質問 ID つきの矛盾として記録します。
- `tools/lib/migration_baseline.test.py`: 62 本目の契約スイート（131 チェック）。

### 変更
- スキーマ v1・v2 で書かれたプロジェクトは、そのまま検証とトレースが通ります。
  `system_migration_artifacts.py upgrade` は既存の 6 ファイルを書き換えます。ベースラインを
  勝手に作ることはなく、既存 6 成果物の中身は v3 でも変わりません。
- `rules/system-migration.md` に §10（ベースライン）を追加し、成果物を 7 つと記載しました。
  `docs/skill-reference.md` と `_ja`、`docs/pipeline-map.md`、`README.md`、`docs/rules-index.md`、
  `docs/test-suites.md` にスキル・件数・スイートを記載しました。

## [0.78.0] - 2026-12-11

証跡にもとづくシステム移行パイプライン（#248）の最初のスキルとして、振る舞いの発見を追加しました。
レガシーシステムが何をしているかを、発見が届いた範囲と届かなかった範囲の両方とあわせて記録します
（Issue #250、PR #275）。

### 追加
- **`/architect:discover-behaviors`**（拡張ティア。コマンドは 126 個になりました）: 移行の前に、
  コード・画面・ルーティング・SQL・トリガ・バッチ・設定・ロールと、利用者から渡されたログや
  インタビューをもとに、レガシーシステムの振る舞いをカタログ化します。すべての入口の棚卸し、
  根拠箇所・依存・リスク・情報源どうしの矛盾・判定表・シナリオ候補を持つ `BHV-` の振る舞い、
  そして読めた範囲と読めなかった範囲を書き出します。ファイルを読むだけで、何も実行しません。
  読んで見つけた振る舞いは `inferred` であり、実行結果から取っていない期待結果も同じです。
- **`tools/lib/behavior_discovery.py`**: `inventory` は分母となる棚卸しを記録し、入口の集合が
  変わるたびに新しい版を振って前の版を残します。`gaps` は、未カバー・対象外・推定のみ・未観測・
  稀または高リスクで未実行・リスク未評価・棚卸しの外にある振る舞いを ID つきで列挙し、未解決の
  矛盾と読めなかった情報源もあわせて出します。読めなかった情報源や不明な範囲が残る間は
  `denominator_is_known` が false のままで、レポートにカバー率は書きません。
- 移行成果物の**スキーマ v2**（`skills/common/system-migration/schemas/v2/`）: 棚卸し、調査範囲、
  振る舞いごとのリスク、証跡の出所を追加しました。
- **`samples/legacy-order-desk/`**: テストが一切ない小さなシステムです。稀な分岐、トリガだけで
  起きる振る舞い、どこからも起動されないバッチ、コードと食い違う設定を含みます。
- `tools/lib/behavior_discovery.test.py`: 61 本目の契約スイート（79 チェック）。

### 変更
- スキーマ v1（0.77.0）で書かれたプロジェクトは、そのまま検証とトレースが通ります。
  `system_migration_artifacts.py upgrade` で書き換えられます。昇格では何も作り出しません。
  棚卸しは空、範囲は不明、リスクは `unrated`、出所は `unrecorded` として読み込まれ、
  計測では「分母不明」と報告されます。
- **`system_migration_artifacts.py stamp` の引数が `summary=`・`output=`・`note=`・`at=` に
  なりました**。`--summary=` などの 0.77.0 の書き方は読まれません。
- `rules/system-migration.md` に §9（発見、分母、抜けの計測）と、出所・昇格の規則を追加しました。
  `docs/skill-reference.md` と `_ja`、`docs/pipeline-map.md`、`README.md`、`docs/test-suites.md` に
  スキル・件数・スイートを記載しました。

## [0.77.0] - 2026-12-11

証跡にもとづくシステム移行パイプライン（#248）の土台として、以降の移行スキルが読み書きする成果物の
形式と、その検証ツール・ルールを追加しました（Issue #249、PR #273）。コマンドの追加はまだありません。
あわせて、チェックリスト検証ツール導入後のレビュー計測の記録を載せました（PR #272）。

### 追加
- **`rules/system-migration.md`**: 移行で `reports/10_migration/` に置く 6 つの JSON 成果物
  （移行マニフェスト、振る舞いカタログ、振る舞い契約、マッピング、証跡インデックス、承認済み逸脱）の
  契約です。振る舞いを「どう知ったか」（`observed`・`inferred`・`unobserved`）と「業務として残すか」
  （`unreviewed`・`approved`・`defect`・`retired`）は別の項目で、契約が `passed` になるのは合格した
  差分実行の証跡があるときだけです。`unobserved`・`unverified`・`inconclusive` は `passed` に
  含めず、別に数えます。
- **`skills/common/system-migration/schemas/v1/`**: 各成果物の JSON Schema。`schema_version` ごとに
  ディレクトリを分けます。
- **`tools/lib/system_migration_artifacts.py`**: `validate`（スキーマファイルによる形の検査、参照する
  ID がすべて実在すること、証跡ファイルが存在し記録時の SHA-256 と一致すること、成果物とテキストの
  証跡ファイルにマスクされていない秘密情報がないこと）、`upgrade`（古い版の成果物を現行版に書き換え、
  元の内容は隣に残す。新しすぎる版は読まずに拒否）、`next-id`、`trace`、`stamp`。`trace` と `stamp` は
  `work/traceability.json` と `work/pipeline-progress.json` への追記だけを行い、自分のものでない
  ノード・フェーズ・オプション・ゲートは読んだとおりに書き戻します。
- ID プレフィックス `BHV-`・`BCT-`・`MAP-`・`EVD-`・`DEV-` を新設しました。使用中のプレフィックスを
  監査したうえで割り当てており、同じ監査をスイートが毎回やり直します。
- 移行マニフェストで `offline` 以外のモードにするには、承認者・日時・範囲を伴う明示の承認が必要です。
  計画は承認ではありません。
- `tools/lib/system_migration_artifacts.test.py`: 60 本目の契約スイート（178 チェック）。
  フィクスチャは `skills/common/system-migration/tests/fixtures/baseline/` にあります。

### 変更
- `docs/rules-index.md`、`docs/test-suites.md`、`docs/pipeline-map.md` に、新しいルール・スキーマ・
  スイートと、移行成果物が追加するトレーサビリティのノードを記載しました。
- `evals/README.md` に、チェックリスト検証ツール導入後の review-recall 実行結果を記録しました。

## [0.76.1] - 2026-12-11

出典が非公開のみの k8s-tf 文書 2 本を、リポジトリ所有者の指示で再検証しました（PR #270）。

### 変更
- `architecture/platform-architecture.md` と `architecture/supporting-stack.md` を、所有者の権限で
  非公開の 2 リポジトリを読み取り専用で参照し、1 項目ずつ照合しました。記述は記録済みの snapshot と
  現行のリポジトリの両方で成立しており、本文は変更していません。`verified.at` は 2026-12-11、
  `stale_after` は 2027-03-11 です。非公開リポジトリの内容はバンドルに転記していません。
- `architecture/technology-stack.md` の確認事項に 1 項目を追加しました。対象実装の基準 snapshot
  以降もリポジトリは更新されており、snapshot を取り直すかどうかは未決定です。本書の日付は
  動かしていません。

### 修正
- `tools/refresh-okf-k8s-tf.py --offline` が、出典が非公開のみの文書の日付が動いたときに
  `REPORT.md` の「Private sources only」欄を更新するようにしました（これまでは再検証待ち一覧が
  変わったときにしか書き直されませんでした）。

## [0.76.0] - 2026-12-11

レビューの計測で一度も見つからなかった種類の欠陥、つまり「チェックリストの項目がただ欠けている」
ことを、機械的に検査するようにしました（PR #268）。

### 追加
- **`tools/lib/transaction_checklists.py`**: `reports/03_design/scalardb-transaction.md` の
  サガ設計チェックリスト（0〜5）と TCC / 期限付き状態チェックリスト（1〜4）について、項目の欠落と
  空欄を検査します。表の行と番号付きリストを番号で判定するので、日本語のレポートでも通り、
  行を消して番号を振り直しても不足として検出されます。該当の節がない文書は注記つきで通します
  （その設計にチェックリストが要るかどうかは、ツールでは判断しません）。
- `tools/lib/transaction_checklists.test.py`: 59 本目の契約スイート。

### 変更
- `/architect:design-scalardb`: 各チェックリストの見出しと番号の書き方を明記し、該当しない項目は
  省かずに理由を書くこととし、完了前に検証ツールを実行します。
- `/architect:review-scalardb`: 最初に検証ツールを実行し、違反はレビュアーの結果にかかわらず
  `major` の指摘として出力します。レビュアーは書かれている内容を読むので、欠けた項目は何も
  語りません（削除した 1 行は、8 回のレビュー実行のどれでも見つかりませんでした）。

## [0.75.4] - 2026-12-11

レビュー構成とヘッドレス実行の権限を計測し、そこから出たランナーとプロンプトの修正を入れました。
出典が非公開のみの文書は、週次の再検証待ち一覧から外れます（PR #266）。

### 変更
- **`/architect:pipeline` が各フェーズに「スキルが名指しするツールは単独のシェル呼び出しで実行する」
  「拒否はそのコマンド行の拒否で、シェルが使えないわけではない」と伝えるようにしました。**
  `dontAsk` + 許可リストでの計測では、連結コマンド（`P=…; pwd; ls … | head`）が 1 回拒否されると
  セッションがシェルを使わなくなり、`design-api` はレンダラを試さないまま出力不足で失敗しました。
- **出典がすべて非公開の k8s-tf 文書は、`stale_after` を過ぎても週次一覧に載せません**
  （`platform-architecture.md`、`supporting-stack.md`、`technology-stack.md`）。`REPORT.md` の
  「Private sources only」に別枠で載り、リポジトリ所有者の指示
  （`/architect:revise-knowledge --doc=<path>`）で再検証します。引用時に期限切れと明記する規則は
  変わりません。
- `evals/permissions/headless-run.settings.json` に、拒否された連結で使われていた読み取り系
  コマンドを追加し、`find -delete` / `-exec` を拒否に入れました。`headless-shell-rule.txt` は
  ヘッドレス実行のシステムプロンプトに追加するルールです。

### 追加
- `evals/review-recall/defects-hard.json`: `REVIEW_RECALL_DEFECTS` で選ぶ、難しい欠陥 10 件の
  正解表（一貫して書かれたルール違反、文書間の矛盾、数値の関係、欠落）。

### 修正
- review-recall ランナーがセッションから `ScheduleWakeup` を外します（予約済みの wakeup が残り、
  結果を書いたあと `claude -p` が 22 分終了しませんでした）。書き込みルールは絶対パスでも渡します
  （`Edit(./**)` はセッションの現在のディレクトリ基準で、`cd` のあとの書き込みが拒否されました）。

### 計測（`evals/README.md` に記録）
- 難しいセットでのレビュー構成、各 4 回: 6 視点は 10 件中 9・9・8（不完全な実行）・9、
  単一レビュアー 2 ラウンドは 8・9・9・9 で、費用は約 3 分の 1。優劣はつきません。削除した
  チェックリストの 1 行は 8 回とも検出されませんでした。
- 許可リストでの `greenfield-brief`: FAIL 8/9、リスト拡大で FAIL 7/9、セッションにリストの形を
  伝えて PASS 9/9。既定は `bypassPermissions` のままで、コード生成を伴うタスクは未検証です。

## [0.75.3] - 2026-12-11

k8s-tf ナレッジバンドルを公開 upstream と照合して再検証しました（PR #232、#264）。スキル・ルール・
フック・ツールの変更はありません。

### 変更
- **`security/kyverno.md` から「Kyverno v1.20 で従来型 policy が removal される」という記述を
  改めました。** v1.20.0（2026-11-12 GA）は `kyverno.io` の ClusterPolicy・Policy・CleanupPolicy・
  従来の PolicyException を実行しなくなり、作成と spec 更新を拒否しますが、CRD は残ります。削除は
  v1.21 の予定で、日付は公表されていません。Helm の upgrade gate とその acknowledge flag、
  `policies.kyverno.io` の storage version の `v1beta1` → `v1` 移行、upgrade 時に従来型の結果が
  report から削られる点も加えました。出典に 1.20 の release 告知を、確認事項に 2 項目を追加して
  います。`stale_after` は v1.21 の前に再確認するため 2027-03-01 です。
- `secrets/external-secrets.md`: `CreatedOnce` だけでは既存の target Secret の上書きを防げず、
  防げるのは `immutable: true` である、と明記しました。
- `architecture/technology-stack.md`: 確認事項に残っていた「v1.20 で removal」の 1 行を直しました。
- 8 文書は指針を変えずに再確認し、日付を更新しました。`delivery/argocd.md`・
  `delivery/gitlab-cicd.md`・`architecture/design-build-checklist.md`・`foundation/helm.md`・
  `delivery/docker-cosign.md`・`secrets/vault.md`・`operations/observability.md`・
  `foundation/kustomize.md` です。
- `knowledge/okf-k8s-tf-upstream/` は 2026-12-11 時点の状態です。再検証待ちには
  `architecture/platform-architecture.md` と `architecture/supporting-stack.md` の 2 文書が残って
  います。どちらも出典が対象実装の非公開 2 リポジトリだけで、公開情報からは再確認できません。

## [0.75.2] - 2026-12-11

秘密のマスキング検査が動かないときに失敗するようにし、統合レポートにも同じ検査をかけ、フックの
コマンドを現行の Claude Code の strict 検証に通る形にしました（PR #246）。

### 修正
- **`validate-security-masking.sh` は、検査できないときに失敗します。** `PATH` に `python3` が
  無いとレポートを無検査で通しており、スキャナが落ちたときは「秘密を検出した」と報告していました。
  どちらも「SECURITY MASKING CHECK DID NOT RUN」というメッセージと原因を出して失敗します。
- **`tools/build-report.py` は、まとめたレポートを自分で検査します。** このツールはシェルから
  動くため、Write/Edit のフックは `full-report.html` とその Markdown 版を見ていませんでした。
  同じスキャナをかけ、元のレポートに生の秘密があれば何も書かずに終了コード 1 で止まります。
- **`hooks/hooks.json` の `${CLAUDE_PLUGIN_ROOT}` を 8 か所すべて引用符で囲みました。** 新しい
  Claude Code は引用符のない形に警告を出します。インストール先のパスに空白があると、コマンドが
  分割されるおそれもありました。

### 変更
- CI の `claude plugin validate --strict` を Claude Code 2.1.293 から 2.1.345 に上げました。
- `docs/skill-authoring.md` に上の 3 点を書き、「`AGENTS.md` はちょうど 32,768 バイト」という
  古い記述を直しました。

## [0.75.1] - 2026-12-11

設計レビューが埋め込んだ欠陥を見つけるかを測る eval、ヘッドレス実行の権限を絞る設定、eval 用に
stage したプラグインがエージェントを運ぶ修正を加えました（PR #243、#244）。スキル・ルール・フックの
変更はありません。

### 追加
- **review-recall eval**（`evals/review-recall/`）。凍結した設計書一式、埋め込み欠陥 12 件
  （設計レビューの 6 視点に 2 件ずつ）、2 つのレビュー構成（6 つのレビュースキルと synthesizer、
  同じ基準を持つレビュアー 1 人の 2 ラウンド）を実行するランナー、採点ツール、モデルを呼ばない
  契約スイート（`evals/review-recall/review_recall.test.py`）です。初回の計測は各 1 回で、
  どちらも 12 件中 12 件を検出しました。費用と時間は 6 スキルが USD 22.21・458 秒、レビュアー
  1 人が USD 8.19・731 秒です。この欠陥セットでは検出率に差が出ず、レビュースキルは変えていません
  （`evals/README.md` § Review-recall eval）。
- **`evals/permissions/headless-run.settings.json`**。eval を `bypassPermissions` ではなく
  `--permission-mode dontAsk` と `--setting-sources project,local` で実行するための許可リストです。
  計測したのはレビュー段だけで、9 セッションが完走し、拒否 12 件はすべて連結したシェルコマンド
  でした。パイプライン全体はこの設定で実行していないため、outcome ランナーの既定は
  `bypassPermissions` のままです。

### 修正
- **eval 用に stage したプラグインが `agents` を運ぶようになりました。** `tools/eval-outcomes.sh`
  と `tools/eval-plugin.sh` は `agents` のない `plugin.json` を書いていたため、eval の中では
  `architect:design-reviewer` が登録されず、レビューはすべて `general-purpose` にフォールバック
  していました。どちらも `tools/lib/stage_plugin.py` を通すようにしました。

### 変更
- `docs/skill-authoring.md` § Plugin agents に、0.75.0 の公開後に marketplace エントリ経由で計測した
  結果を記録しました。エージェントは architect プラグインにだけ登録され、使える道具は Read・Grep・
  Glob です。

## [0.75.0] - 2026-12-11

書き込めないレビュー用サブエージェント、強調語を使わない指示文、検査とその対象を同時に緩める変更を
指摘するレビュー規則を加えました（PR #241）。

### 追加
- **architect プラグインに読み取り専用エージェント `architect:design-reviewer` を同梱しました**
  （`skills/common/agents/design-reviewer.md`、`tools: Read, Grep, Glob`）。設計レビューの 7 スキル
  （`review-consistency`・`review-scalardb`・`review-data-integrity`・`review-api-security`・
  `review-operations`・`review-risk`・`review-business`）は、観点ごとのレビュアー 24 個を
  `general-purpose` ではなくこのエージェントとして起動します。レビュアーが指摘を返し、起動した
  スキルがレポートを書く流れは従来どおりです。変わるのは、レビュアーが書き込めないことを
  プロンプトではなくハーネスが保証する点です。Claude Code v2.1.345 で検証用プラグインを使って
  計測したところ、サブエージェントの中から起動したこのエージェントが使えたのは Read・Grep・Glob
  で、ファイルは作成できませんでした。エージェントの型が登録されていない場合、各スキルは
  `general-purpose` で呼び直します。説明は `skills/common/sub-agent-patterns.md`
  § Read-only reviewers と `docs/skill-authoring.md` § Plugin agents にあります。
- `skills/common/subagent-model.test.py` が次の 3 点を検査します。スキルが起動するプラグイン
  エージェントの型が marketplace に登録されていること、レビュアーのエージェントの道具が読み取り
  専用であること、ルートの `agents/` ディレクトリにエージェントのファイルがないこと（4 つの
  プラグインがソースのルートを共有しており、置くとそれぞれが読み込むためです）。
- **`REVIEW.md`** — 検査と、その検査が裁く対象を同じ変更で緩めた場合を Important としました。
  保証そのものを変える旨が説明に書かれていれば対象外です。あわせて、変更の説明にどう検証したかを
  書くことを求めます。

### 変更
- **スキル・ルール・サブエージェントのプロンプト 47 ファイルで、指示文を平叙の文に直しました。**
  `Evaluate ONLY`、`Return ONLY this JSON`、`EXACTLY this format`、大文字の `MUST`・`ANY`・`ALL`、
  レビューと評価のプロンプトにあった全大文字の観点名、移行スキルの `(CRITICAL)` 付き見出しが
  対象です。大文字の強調語は、現行のモデルにその行を必要以上に強く適用させます。指示の内容は
  変えていません。重大度のラベル（`CRITICAL`）、表のセル（`NOT SUPPORTED`）、コードのコメント、
  スキルが埋める出力テンプレートは指示ではないので、そのままです。
- `tools/docs_consistency.test.py` の表現の検査を広げました。対象の語を増やし、トップレベルの
  ルールと、`Agent(` のコードフェンス内に書かれたプロンプトも検査します。規則は
  `docs/skill-authoring.md` § Wording に書きました。
- `AGENTS.md` § Repository Mechanics に、コミットやプルリクエストにどう検証したかを書くことを
  加えました。

### 未計測
- このエージェントが `plugin.json` ではなく、この marketplace 自身のエントリ経由で読み込まれるか
  どうか。また、表現の変更がレビューの出力に与える影響。今回のリリースでは有料の outcome eval を
  実行していません。

## [0.74.2] - 2026-12-11

このリポジトリ自身のエージェント設定を、Claude Code のベストプラクティスに合わせて見直しました
（PR #239）。プラグインとして配布するもの（スキル・ルール・フック・ツール）に変更はありません。

### 変更
- **`AGENTS.md` を 304 行・32.7 KB から 161 行・15 KB に縮めました。** このファイルはどの
  ランタイムでもセッション開始時に全文が読まれ、ここ数リリースは Codex の上限 32 KiB ちょうどに
  ありました。コマンドグループの表、パイプライン依存関係の説明、モデルの表は、新しい
  `docs/pipeline-map.md` へそのまま移しました。ルールの全表と出力規約の要約は、新しい
  `docs/rules-index.md` へ移しました。`AGENTS.md` に残るのは、参照先へのポインタ、Codex が
  必要とするランタイムの読み替え、領域別のルール索引です。2 つのページは `README.md` から
  リンクしています。
- `tools/docs_consistency.test.py` は、グループ表と tier の説明を `docs/pipeline-map.md` から、
  ルール一覧を `docs/rules-index.md` から読みます。`AGENTS.md` がこの 2 ページとコマンド一覧を
  指していることも検査します。

### 追加
- **`AGENTS.md` の上限 200 行**を `tools/docs_consistency.test.py` が検査します。
- **`.claude/skills/release` と `.claude/skills/add-skill`** — リリースの手順と、スキルを追加した
  ときに直す場所の一覧です。Claude Code では `/release`（ユーザーだけが起動できます）と
  `/add-skill` として使い、他のランタイムではファイルを開いて従います。`AGENTS.md`
  § Repository Mechanics は手順を繰り返さず、この 2 つを指します。
- **`.claude/rules/`** — スキル・フック・スイート・ルールを編集するときにだけ Claude Code が読む、
  パス指定つきの短い案内を 4 本置きました。
- **`.claude/settings.json`**（このリポジトリで作業する人向け）:
  - deny ルール — `.env` の読み取り、`CLAUDE.md` の編集、ScalarDB ナレッジバンドルの
    サブモジュールの編集を拒否します。
  - Stop フック `.claude/hooks/contracts-on-stop.sh` — 対象のパスに HEAD との差分があるとき、
    ターンを終える前に `tools/run-tests.sh` を実行し、失敗したスイートを Claude に差し戻します。
    同じ作業ツリーの状態は 1 回だけ判定します。`NEXUS_SKIP_STOP_CHECK=1` で無効にできます。
    契約は `.claude/hooks/contracts-on-stop.test.sh` で、`docs/test-suites.md` に載せています。
- SQL 移行のスイートは `sqlglot` がないとローカルでは SKIP になり、CI では失敗することを
  `AGENTS.md` に書きました。

## [0.74.1] - 2026-12-10

工数の算出方法を説明するガイドを追加し、その執筆中に見つかった不整合を 1 件修正しました（PR #237）。

### 追加
- **`docs/effort-estimation.md`**（および `_ja`）— 工数がどう算出されるか：計算式、段階ごとに
  何を数えるか、係数と補正要因の一覧、設計段階の計算例とエージェント利用時の内訳、実績記録から
  言えることと言えないこと、実績が次の見積もりをどう補正するか、日付の予測、制限事項。
  `README.md` と `rules/effort-estimation.md` からリンクしています。
- `tools/lib/effort_model.test.py` が、両ガイドに計算例の数値と、モデルのすべての設計要素・
  補正要因・係数値が載っていることを検査します。

### 修正
- **`/architect:estimate-backlog` が、保存されていない実績中央値を参照していました。** スキルは
  同種の完了作業の中央値から Issue を見積もるとしていましたが、`calibration.json` にその値が
  ありませんでした。`estimate_variance.py analyze` が `history_hours`（作業種別 × 規模クラスごとの
  中央値・p25・p75）を、記録された作業時間だけから、`min-n` 件以上のセルについて書き出すように
  しました。GitHub だけのチームには記録された作業時間がないため、Issue は常に設計要素から
  見積もられます。

## [0.74.0] - 2026-12-10

工数見積もり：各段階で人の工数を見積もり、GitHub / GitLab から実際にかかった時間を集め、後者で
前者を補正する 6 コマンドを追加しました。メンバー別・作業種別・コーディングエージェントの有無別に
乖離を分析できます（PR #235）。

### 追加
- **`rules/effort-estimation.md`** — すべての見積もりに共通の形（数えた規模 × 係数、low〜high の
  幅つき、`EST-` ID で記録）、段階ごとの手法（構想は参照クラス・T シャツサイズ・三点見積もり、
  要件は COSMIC 機能規模、既存システムは移行ステップ、設計は設計要素の数、バックログは Issue ごとの
  実績、DB 移行は Effort Units）、補正要因とその根拠、エージェント利用時の内訳、実績記録から
  言えることと言えないこと、時間ではなくスループットから日付を予測する方法を定めます。
- **`skills/common/references/effort-model.json`** — 係数。すべて未較正の仮値で、ファイル自身が
  そう明記しています。プロジェクトの `calibration.json` があればそちらで補正します。
- **`tools/lib/effort_model.py`** — 計算本体。カウントファイルを入力に、時間・人日・幅、
  グループ別と活動別の内訳を出力します。`ai` は記録済みの見積もりを、エージェントで構築した場合に
  人に残る時間（手作業・指示・レビュー・手直し）へ、楽観・標準・悲観の 3 ケースで分解します。
  `work/estimation/estimates.json` は追記のみです。
- **`tools/lib/delivery_metrics.py`** — GitHub（`gh`）と GitLab（`glab`）のマージ済み PR / MR を
  作業項目ごとの記録にします：作成者と担当者、サイクルタイムとリードタイム、記録された作業時間、
  規模、見積もり（GitLab の weight / time estimate、`estimate:` / `points:` / `size/` ラベル、
  バックログのマニフェスト）、エージェントの関与。関与は根拠（エージェントの `Co-Authored-By`、
  エージェントの作成者、AI ラベル、PR のフッター）があるときだけ `ai`、なければ `unknown` です。
- **`tools/lib/estimate_variance.py`** — 同種の作業（作業種別 × 規模クラス）に対するメンバーごとの
  相対速度と得意・不得意、見積もり精度（絶対値は記録時間と時間見積もりが揃う場合のみ）、層ごとの
  中央値の比としてのエージェント効果、`min-n` 未満のセルは「未計測」と報告、1 回でまとめて
  コミットされた記録の除外、週次スループットのシード付きモンテカルロ予測。`write` で
  `work/estimation/calibration.json` を保存します。
- **`/product:estimate-effort`** — 構想段階でスコープ項目に規模を付け、×0.25〜×4 の幅つきの人月に
  集計し、RICE の Effort に戻します。
- **`/architect:estimate-effort`** — 要件・既存分析・設計・DB 移行のうち、プロジェクトが到達した
  段階での見積もり。
- **`/architect:estimate-backlog`** — バックログ Issue ごとの時間、Epic 集計、完了予測。トラッカー
  への書き込みは承認ゲートの後だけです。
- **`/architect:estimate-ai-effort`** — エージェントが構築のどの部分をどれだけ短縮し、人の時間が
  何に残るか。チームで実測されるまでは仮定値です。
- **`/architect:collect-delivery-metrics`**、**`/architect:analyze-estimate-variance`** — 収集と
  分析。分析はメンバーをアカウント名、または渡された表示名で示します。
- **契約スイート** `effort_model.test.py`、`delivery_metrics.test.py`、
  `estimate_variance.test.py`（計 56 スイート）。

### 変更
- **拡張ティア** — architect の 5 コマンドを追加（24 → 29、全 125 コマンド）：
  `EXTENSION_PHASES`、`AGENTS.md`、`README.md`、両言語のスキルカタログ。
- **`/architect:export-backlog`** — マニフェストのノードが `estimate` を持ちうることを追記。
- **`AGENTS.md`** — 参照表にこのルールの行を追加。Codex の 32 KiB 上限に収めるため、プロダクトの
  ワークフロー行と、入力要件ドキュメントへの重複した案内を短くしました（32,755 バイト）。

### 既知の制限
- GitLab の収集はフィクスチャでの検証のみで、実プロジェクトでは未実行です。
- GitHub には記録された作業時間がないため、超過はチーム中央値との相対値で、絶対値では示しません。
- Jira は収集元に含みません。

## [0.73.0] - 2026-12-09

Scalar 製品アイコン：システム構成図に Scalar 製品が含まれる場合、その製品を専用アイコンで描きます。
スタイルは図が描くクラウドの公式アイコンに並べられるものを使います。図は従来どおり Mermaid で、
アイコンは画像ノードとして置きます。このツールキットが持つレンダラーは画像を埋め込むので、
レポートは別のマシンでも 1 ファイルで開けます（PR #233）。

### 追加
- **`templates/scalar-cloud-icons/`** — Scalar クラウドアイコン一式を無改変で同梱。7 コンポーネント
  （ScalarDB Cluster、ScalarDB Saga、ScalarDB Analytics、ScalarDL Ledger、ScalarDL Auditor、
  Scalar Envoy、Scalar Manager）を 4 スタイル（AWS、Azure、Google Cloud、OCI）の SVG と PNG で
  収録し、クラウドごとの draw.io ライブラリと標準構成図、アイコン集自身の `ICON_GUIDELINES.md` を
  含みます。
- **`rules/scalar-product-icons.md`** — 適用範囲（システムのデプロイ構成や実行時構成を描く
  `flowchart`。シーケンス図・ER 図・クラス図・状態遷移図・ドメインストーリー・コンテキストマップは
  対象外）、製品とアイコンの対応表とアイコンのないもの（アプリに組み込む ScalarDB Core、
  Schema Loader のジョブ、クライアント SDK、バックエンド DB）、図が描くクラウドで決める 1 図 1
  スタイル（単一のクラウドがなければ `gcp`）、レポートからの相対パスで書く画像ノードの構文、
  編集可能な追加成果物としての draw.io、そして根拠の扱い（アイコンと標準構成図は作図の素材であり、
  製品の事実の出典にはしない）を定めます。
- **`tools/lib/scalar_icons.py`** — `install <project> --style <aws|azure|gcp|oci> --for <report>` は
  そのスタイルの SVG を `reports/assets/scalar-icons/<style>/` にコピーし、製品ごとの Mermaid
  ノードを、指定したレポートからの相対パスで出力します（`--drawio` でクラウドのライブラリと
  標準構成図もコピー）。`inline <file>` は相対パスを解決できないレンダラー向けに、図のローカル画像を
  data URI として埋め込みます。`list` は製品とスタイルを一覧します。
- **`tools/lib/scalar_icons.test.py`** — 同梱したアイコン集・ルール・ツールが一致していること、
  インストール・埋め込み・縮退・パスの付け替えが文書どおりに動くことを検査します。

### 変更
- **`tools/build-report.py`** — Mermaid の画像ノードが指すローカル画像を `full-report.html` に
  data URI として埋め込み、HTML は 1 ファイルで完結したままです。`full-report.md` は自身の
  ディレクトリ基準に付け替えたパスを保ちます。読めない画像があっても図全体は失敗しなくなり、
  そのノードをラベルだけの箱として描き、パスを stderr に報告します。
- **ドキュメントサイト**（`tools/docs-site/sync_reports.py`）— ページは独自のルートで配信される
  ため、図の画像を同じ方法で埋め込みます。
- **`hooks/validate-mermaid.sh`** — 画像ノードのパスが絶対パスの場合、または文書から解決できない
  場合はエラーにします。画像が欠けると描画時に図全体が失敗するためです。
- **`/architect:design-infrastructure`、`/architect:design-microservices`、
  `/architect:select-scalardb-edition`、`/product:design-architecture`、`/infra:design`** — 構成図を
  描く箇所でこのルールを参照します。`templates/infra/design-doc.md` も各レイヤーの図について
  同じことを述べます。それ以外のスキルは `rules/mermaid-best-practices.md` と
  `rules/output-conventions.md` から辿ります。
- **`/architect:render-mermaid`** — ファイルを `mmdc` に渡す前に、`scalar_icons.py inline` で
  画像ノードを埋め込みます。
- **`templates/output-structure.md`** — `reports/assets/scalar-icons/` を宣言しました。
- **`AGENTS.md`** — 参照表にこのルールの行を追加。Codex の 32 KiB 上限に収めるため、近くのセルを
  数か所短くしました（32,760 バイト）。

## [0.72.0] - 2026-12-08

動機のある UI：product パイプラインが生成する画面から「AI が作った」と分かる癖を取り除きます。
生成器は放っておくと見慣れた平均に収束します。見出し上の小さなラベル、常時点灯のステータスバッジ、
藍色のグラデーション、カードの入れ子、絵文字のアイコン、宣伝調のコピーです。さらに、自分が受けた
指示を画面に漏らします。これに対抗するルールファイルを 1 本追加し、UI を生成・検査する product の
4 スキルに適用しました（PR #230）。

### 追加
- **`rules/product/ui-restraint.md`** — 動機テスト（要素は位置を示す・状態を伝える・次の操作へ導く
  のいずれかを担い、どれでもなければ削除する。記録されたブランド上の事実は動機になる）、8 つの臭いと
  その代替（アイブロウラベル、コンテキスト漏洩、偽テレメトリ、既定の配色、カードの入れ子、絵文字
  アイコン、宣伝調コピー、「上品」への過剰補正）、スキルごとの適用箇所、画面単位の 8 行の監査表。
  birep の *LLM UI Smells & How to Avoid Them* をパイプライン向けに書き直したもので、出典として
  明記しています。
- **`/product:generate-ui-mock` のステップ 6b** — 全画面に監査を実行し、落ちた行は要素の削除か
  文言の書き直しで直します。別の装飾への置き換えはしません。監査を実行したことと削除した内容は
  探索ノートに記録します。

### 変更
- **`/product:design-system`**（build モード）— すべてのトークンとコンポーネントのバリアントに動機を
  求めます。配色はニュートラルと、`POS-` に根拠を持つアクセント 1 色（ポジショニングに根拠が
  なければ質問し、未回答なら `TBD`）。記録された理由のないグラデーションや環境モーションの
  トークンは作らず、バッジのバリアントは既定でない状態に限り、アイコンは 1 セットで絵文字は使いません。
  `guidelines.md` には、この見た目がドメインとペルソナに合う理由の 1 文と、voice & tone 節のコピー
  規則が加わります。incorporate モードは取り込んだブランドをそのまま正規化し、気づいた点を記録する
  だけで、作り変えません。
- **`/product:generate-ui-mock`** — UI のコピーはドメインストーリーにあるペルソナの言葉で書き、
  ポジショニング文・技術スタック・パイプライン ID は使いません。`STORY-`/`JNY-`/`JOB-`/`CMP-` の
  注記、ステップ表示、戻るリンクはプロトタイプ用の部品として、画面枠の外の 1 本の帯にまとめます。
  製品 UI の中に ID は現れません。デザインシステムがない場合のフォールバックは、白地に黒、
  システムフォント、アクセントカラーなしです。
- **`/product:generate-frontend`** — 移植するだけで盛りません。`CMP-` のエントリやモック画面にない
  アニメーション・グラデーション・バッジ・アイコン・コピーは足さず、プロトタイプの帯は描画しません。
  検証ステップでは、モックが通った監査行にページが落ちていないことを確認します。
- **`/product:review`** — UI モックがある場合、整合性レンズが画面に監査を実行します。落ちた行は
  `minor`、コピーが内部情報を漏らす場合や事実でないことをバッジが示す場合は `major` です。
- `AGENTS.md` の product ルールファイル数は 21 になり、32,768 バイトのままです。
- `okf-k8s-tf` の上流収集状態の週次更新（`knowledge/okf-k8s-tf-upstream/`、PR #204）。バンドルの
  文書自体は変わっていません。

## [0.71.0] - 2026-12-02

Backlog Delivery が開く pull request に Claude Ship を使えるようにしました。GitHub プロジェクトでは
既定で ON、オプション 1 つで OFF にできます。Claude Ship（2026-11-23 発表）は GitHub の pull request
に作用する 3 つのホスト型サービス（Code Review・PR Steward・Claude Approvals）と、利用者が入力した
ときだけ起動する Claude Code の 2 つのコマンド（`/ship`・`/steward`）です。そのためツールキットは
Ship を実行しません。リポジトリを Ship 向けに整え、Ship が pull request に書いた結果を読み、
`/steward` を入力する価値がある時点を案内します。ゲートは 1 つも減らず、従来のゲートを経ずに
マージされることもありません。

あわせて、ScalarDB 3.20 が PostgreSQL ワイヤプロトコルで PostgreSQL の SQL 方言を受け付けるように
なったことを受けた SQL 移行の `postgres_sql` ルートと、このリリースに対するツールキット全体レビューの
修正を含みます（PR #228）。

### 追加
- **`/architect:setup-ship`** — プロジェクトの設計・ワークフロー・ビルドファイルから `REVIEW.md`
  （Code Review が Important とみなすもの、CI が既に見ているもの、差分ごとに確認すること）と
  `.claude/skills/steward/SKILL.md`（PR Steward と `/steward` の監視のハウスルール）を書きます。
  `--approvals` を付け、課金の確認に同意した場合に限り、Claude はコメントのみ・作成者以外の人が
  すべての枠を埋める observe モードの `.claude/approvals.yml` も書きます。`--status` は設定・
  セッションで使える範囲・3 ファイルの状態を表示し、`--off` / `--on` は `options.claude_ship` を
  書きます。ファイルを書くだけで、コミット・プッシュ・GitHub の設定は行いません。コマンド数は 119。
- **`rules/claude-ship.md`** — Ship とは何か、ホスト側とローカル側の区別とランタイムごとの可否、
  設定、各デリバリースキルの振る舞い、3 ファイルの制限、公式ドキュメントが述べていないこと
  （分けて記載）。
- **`tools/lib/claude_ship.py`** — `status`（設定、`hosted`、`local` とその理由）、`pr <number>`
  （`Claude Code Review`・`Claude Approvals` のチェックランと PR Steward のラベルを `blocking` と
  `advisory` に整理）、`files`（3 つのリポジトリファイルを文書化された制限に照らして検査）。
  契約は `tools/lib/claude_ship.test.py`。
- **`options.claude_ship`**（未設定は `true`）と、`deliver-backlog`・`review-issue`・`merge-issue`
  の **`--no-ship`**。`CLAUDE_CODE_DISABLE_SHIP=1` は読むだけで書きません。
- **このリポジトリ自身の `REVIEW.md` と `.claude/skills/steward/SKILL.md`。** ポリシーファイルは
  置いていません。コミットすると Claude Approvals とその課金が始まるためです。

- **SQL 移行: `postgres_sql` ルート。** ScalarDB 3.20 は PostgreSQL ワイヤプロトコル（ScalarDB Cluster
  ノード内、またはスタンドアロンの `scalardb-postgres-frontend`）で PostgreSQL 16 の SQL 方言を受け付ける
  ため、文を**変換せずに**移行できるようになりました。文は PostgreSQL の SQL のまま ScalarDB の
  トランザクションとして実行され、結合・集計・ウィンドウ関数・サブクエリ・CTE はフロントエンドが
  計画します。`design-sql-migration` は移行元が PostgreSQL のときこのルートを最初に提示し
  （`--postgres-sql=cluster|standalone` で既定のルートになる）、このルートでは得られないもの
  （ロック、主キー以外の制約、文字列の照合順序、メモリ上限）を利用者と確認します。バリデータは
  `target.postgres` を必須とし、community エディションでの Cluster 形態、DDL、フロントエンドが拒否する
  12 種の文の形を拒否し、PostgreSQL 以外の文は `postgres_sql.rewrite: transpiled` の場合に限り認めます。
  `implement-sql-migration` は各文の PostgreSQL テキスト（Oracle・MySQL の移行元では sqlglot で書き換え）、
  接続テンプレート、文ごとのチェックリスト `POSTGRES-SQL.md` を生成し、
  `verify-sql-migration --postgres-profile` は生成したテキストをフロントエンド経由で実行して移行元の
  結果と比較します。スキーマの所有者は引き続き Schema Loader のみなので、テーブルは ScalarDB の型の
  ままです（`numeric(p,s)` の宣言型は持たない）。この点はルールと各チェックリストに明記しています。
  実機のフロントエンドでは未検証で、比較の経路は偽の接続でテストしています。
- **知識バンドル `5c3f64a`**（2026-11-22）: 製品 `scalardb-postgres-frontend` 3.20（フロントエンド自身の
  SQL リファレンス、制限事項、設定、トランザクション、セキュリティの各ページ）を追加。
  `rules/scalardb-postgres-frontend-patterns.md` をこれに基づく記述に改め（拒否される文の一覧、最上位の
  データ変更 `WITH`、Cluster での `NUMERIC` 15 桁の上限、宣言型はフロントエンドが作成したテーブルのみ）、
  フロントエンドを「バンドル外」としていた記述を修正しました。

### 変更
- **`/architect:review-issue`** — PR を開いて告知した後、`/steward <番号>` の引き継ぎ案内と入力
  すべきチェックアウトを表示します（PR Steward が既に監視中なら省略）。`/ship` や `/steward` を
  自分で起動することはありません。
- **`/architect:deliver-backlog`** — 人間の承認ゲートで Code Review の未解決の指摘、Approvals の
  タイトル、PR Steward の状態を表示します。Claude による承認レビューはこのゲートの回答になりません。
- **`/architect:merge-issue`** — 未解決の Important 指摘、実行中のレビューまたは Approvals チェック、
  失敗している `Claude Approvals` チェック、PR Steward の push 中はプリフライト失敗になります。
  Nit、observe モードの判定、severity 行のないレビューは確認時に一覧表示します。
- **`/architect:doctor`** — `claude`・`gh`・`git` が `/ship` と `/steward` の必要バージョン
  （2.1.330・2.63・2.38）未満のとき、`CLAUDE_CODE_DISABLE_SHIP` が設定されているとき、
  `options.claude_ship` が真偽値でないときに警告します。
- **他のランタイム。** Codex、Gemini CLI、Omnigent など Claude Code 以外のエージェントでは、
  これらのコマンドが存在しないため引き継ぎ案内を表示しません。ホスト側はそのまま使えます。
  サービスは、どのエージェントが開いたかにかかわらず pull request に作用します。ただし文書化
  された例外として、PR Steward は bot / App が作成した pull request をスキップします
  （`docs/codex-usage.md`、`docs/runtimes-assessment.md`）。GitLab プロジェクトでは何も変わりません。
- 新しい行を加えても Codex の 32 KiB に収まるよう `AGENTS.md` を整理しました。現在は上限ちょうどで、
  今後の追加をどう賄うかは `docs/skill-authoring.md` に書いています。
- **ドキュメント。** README、getting-started、2 つの入力要件ページ、Codex ガイド、
  `docs/runtimes-assessment.md`、`docs/decision-roles.md`（Ship のファイルと課金を伴うものを誰が
  承認するか）、`docs/skill-authoring.md`（`--strict` 検証は固定した Claude Code 2.1.293 で判定。
  より新しい版は未変更のツリーでも警告を出す）。
- `skills/common/backlog-gates.test.py` が `claude_ship.py` の動詞を claim の動詞として読まなく
  なりました。

### 修正
このリリースに対するツールキット全体レビュー（6 領域、Issue #216〜#223 以外の約 50 件）とその修正。
外部に影響する操作や判定を守るものを先に挙げます。

- **Backlog Delivery。** `--integration-branch` が pull request に届くようになりました。
  `deliver-backlog` は `implement-backlog`（新設の `--integration-branch`。claim に記録）へ渡し、
  `review-issue` へは `--base` として渡します。これまでは各 Issue の PR/MR がデフォルトブランチ宛て
  になり、Epic の最終ゲートを通りませんでした。`--steal` も `implement-backlog`（新フラグ）に届き
  ます。タイトルと本文はインラインではなくファイルから `gh` / `glab` に渡します。トラッカーの
  テキストに `$(…)` やバッククォートがあると利用者のシェルで実行されていました
  （`capture-followup`、`export-backlog`、`review-issue`、`backlog-checklists.md`）。
  `capture-followup` の承認ゲートは公開する本文を表示します。`review-issue` はゲートの前に、開いて
  いる PR/MR の有無と claim を再確認するので、再開時に 2 つ目を開かず、claim の競合に負けた場合は
  push 前に止まります。`capture-followup` は中断した実行が作成済みの Issue を引き取ります。
  `merge-issue` はマージ済みの場合に「open でない」で止まらず後処理を再開します。`--parallel` の
  サブエージェントは `--yes-pr` がなければ push+PR ゲートの手前で止まり、オーケストレーターが尋ねます。
- **`backlog_claims.py`。** `worktree remove` は git-ignore されたファイルだけが残る checkout を
  拒否します（人が確認した後に `ignored=discard`）。git は黙って削除していました。保持者以外による
  `release` は、`reason=merged` / `reason=tracker` か `force=true` でない限り exit 3 です。
- **SQL 移行。** 両側が 0 行の差分テストは `skipped`（「何も比較していない」）で、`verified` には
  なりません。pass には行数を記録します。`implement-sql-migration` は再生成時に手書きのソースと
  テストを保持し、新しい雛形が異なる場合は `work/sql-migration/superseded/` に退避します。以前は
  モジュールごと削除していました。`verify-sql-migration` は、プロパティファイルが指す ScalarDB
  クラスタへ行をロードする前に確認します。
- **フック。** `validate-frontmatter.sh`（frontmatter と ELI5）は PyYAML なしでも動き、
  マーケットプレイスのみのインストールで書かれるレポートをすべて拒否することがなくなりました。
  `validate-mermaid.sh` は `%%{init}%%` ディレクティブ、`---` 設定ブロック、図種別の前のコメントを
  受け入れ、ブロックの文字列をそのまま表示します。`record_token_usage.py` は、Stop 時にレジストリが
  書き込み途中だった場合、費用を `_unassigned` に確定させず保留します。
- **product パイプライン。** `--profile=ux-to-spec` が実行できます。プロファイルに含まれない
  生成元は必須の前提ではなく、ファイルがあれば読み、なければ必要な事実を利用者に尋ねます
  （`/product:start` 手順 7、`generate-persona`、`define-features`）。`/product:start --auto` は
  計算上の `go` で進むとき、`GATE_SKIPPED` とスポンサー宛ての `unasked` の質問を記録します。
  `adapt-change` は変更が前提に及ぶとき検証ゲートを再実行します。`gates` をレジストリのスキーマと
  加算的書き込みの規則に加え、両方の `init-output --reset` は他方のパイプラインのエントリ
  （共有する 4 つのフェーズ名を含む）・`options`・`gates` に触れません。実際に読んでいる 3 つの
  入力をマニフェストの辺（`soft_depends_on`）にし、マニフェストの `start` の階層を `inherit` にしました。
- **Claude Ship（初回リリース前）。** severity 行は位置によらず検出し、読めないレビュー結果は
  「問題なし」とせずマージを止めます。Claude のアプリが書いたチェックランだけを読み、チェックランは
  全ページ取得します。プラットフォームはリモートのホストで判定します（`github-sync` という名前の
  GitLab プロジェクトは GitLab。GitHub Enterprise Server は `gh` のサインイン済みホストで認識）。
  ポリシーファイルの引用符付きの値を検出します。`--no-ship` は `deliver-backlog` の (b)・(d) の
  コマンドラインと並列サブエージェントに渡ります。`merge-issue` は Ship の状態が読めないとき
  止まります。`setup-ship` はプロジェクトディレクトリ（設定）とリポジトリルート（ファイル）を区別します。
- **レビュー判定。** `review-synthesizer` は、`review-registry.json` が CONDITIONAL PASS に既に
  適用していた観点ごとの下限 2.0 を明記しました。
- **ワークフロー。** `refresh-okf-k8s-tf.yml` は外部ページの取得と解析を読み取り専用ジョブで行い、
  pull request は別ジョブで開きます。両ワークフローのアクションをコミット SHA で固定しました。
- **Evals。** outcome ランナーは、タスクの閾値・参照スコアカード・説明を検証対象のプロジェクトに
  コピーしなくなりました。`evals/README.md` に、スコアカードの PASS は品質ゲートの PASS ではない
  こと、`eval-plugin.sh` は `--threshold` を付けたときだけスコアで失敗することを書きました。
- **移植性とドキュメント。** 移行スキルは、どのランタイムでも解決される波括弧付きの
  `${CLAUDE_PLUGIN_ROOT}` を読み、checkout のルートをフォールバックにします。`generate-frontend`
  の生成エンジンは任意です。インストール手順に infra プラグインを加えました。`review-consistency`
  は自身の `CON-` 指摘 ID と product の制約 ID を区別します。`generate-characterization-tests` は
  スクリプトをプラグインのツールのように書かなくなりました。`.claude/settings.local.json` を
  git-ignore しました。

## [0.70.0] - 2026-11-30

ツールキット全体レビュー（追跡 Issue #224、Issue #205〜#215、PR #225）の優先度高の指摘への対応と、
`reports/` に認証情報を残さないための 3 つ目のレポートバリデータ。レビューはオーケストレーション、
フックとツール、スキルコーパス、product と infra、副作用を伴うパイプライン、移植性と検証の 6 領域を読み、
構造は整合しているがゲートが散文で守られていることを確認した。本リリースは、外部に作用する操作を守る
ゲートを明示し、検査できるようにする。優先度中の指摘は Issue #216〜#223。

### Added
- **`hooks/validate-security-masking.sh`** と **`tools/lib/security_masking.py`** — パイプライン
  プロジェクトの `reports/` 配下に書かれるテキストファイル（`.md`・`.html`・`.json`・`.yaml`・`.txt`・
  `.csv`）を走査し、クラウド／ベンダーのキー、秘密鍵ブロック、データベース URI、JWT、Bearer トークン、
  パスワードやシークレットの代入（引用符あり・なし、`MYSQL_PASSWORD=…` 形式、JSON、接続文字列）を検出する。
  キーワードに続く散文とプレースホルダは通す。検出結果はルール名・行・文字数のみで、値の文字は一切出さない。
  Codex と Omnigent では他の 2 つと同様に手動で実行する。
- **`hooks/hook_input.sh`** — `jq` が無い環境ではバリデータが python3 でイベントを読む。これまでは
  ツール名が空に見えて黙って何もしなかった。
- **`backlog_claims.py verify | stale | shared-hash | shared-update`** — クレームを書く直前にトラッカーを
  再読し、書いた後に読み戻す。`days` より古いクレームは一覧するだけで失効させない。マニフェスト、決定記録、
  レビュー知識ベース、フォローアップキューはロックとダイジェスト照合のもとで書く（#208）。
- **`--yes-pr`**（`review-issue`・`deliver-backlog`）と **`--yes-issues`**（`capture-followup`）— push と
  PR/MR 作成、リモート Issue 作成を許可するフラグ（#207）。
- **`skills/common/backlog-gates.test.py`** — ゲートの文言と順序、クレーム手順、共有ファイルの書き手、
  判定のロールアップ。`docs/test-suites.md` に行を追加。
- **`doctor`** が各ツールのバージョンを表示し、Claude Code のランタイムを固定バージョンと照合し、
  新規／進行中のプロジェクトで次に実行するコマンドを案内する。

### Changed
- **`--auto` は外部に作用するバックログ操作を許可しなくなった。** push、PR/MR 作成、リモート Issue 作成には
  それぞれのフラグが要る。`export-backlog` は作成と `--update` の前に必ず確認する。無人実行は
  `--auto --yes-pr --yes-merge`。計画の確認より前にトラッカーへ書かず、`--dry-run` はどこにも何も
  書かない（#207）。
- **移行ルーターはデータベースパスワードそのものではなく環境変数の名前を受け取る。** チャットで尋ねず、
  設定ファイルに書かず、サブエージェントのプロンプトや生成ガイドにも埋め込まない。設定ファイルに
  リテラルがあれば表示せずに削除し、抽出スクリプトはリテラルを拒否する（#205）。
- **`/infra:implement`** はステップ 0 でリポジトリ・パス・環境・クラウドを確認する。`--auto` で不足が
  あれば `unasked` として停止する。決して実行しない操作（apply・destroy・push）の一覧を持ち、
  `terraform plan` は既定の検証から外した。`/infra:start` の事前承認はバンドルの `status` のみ（#206）。
- **SQL 移行: `verified` は主張ではなく証明になった。** 文 ID を記し、現在の生成モジュールの指紋を持つ
  証拠ファイルが、そのルートに許された検証方法で必要。再生成すると証明の切れた状態はリセットされる。
  文章だけの証拠を持つマニフェストは再検証まで検証に失敗する（#209）。
- **`/architect:pipeline` と `/architect:start`** は `options.scalardb_enabled` を記録する（#210）。実行は
  Complete・Gate failed・Incomplete のいずれかで終わり、シンセサイザの判定と根拠となった観点数を
  報告する（#211）。再実行するフェーズの旧出力を `work/superseded/` に退避し、開始以降に書かれた出力が
  あるときだけ完了とする（#212）。
- **マニフェストは `design-api`・`design-scalardb`・`design-data-layer` を戦術設計フェーズの後に並べる。**
  失敗した任意の依存は順序のみで、依存先はその出力なしで実行してその旨を記す。必須の依存の失敗は
  従来どおり連鎖する（#213）。
- **`/product:validate-assumptions`** に状態（`untested`・`testing`・`passed`・`killed`）を導入し、キル閾値を
  割ると No-Go を返す。`--auto` では No-Go で停止し、`pending` を go と読まない（#214）。
- **traceability への書き込みは upsert**（`docs/design.md` §1.5 rule 5）。`/product:review` は ID の重複、
  `NFR-` の振り直し、`FR-` の到達性を検査する。`/product:adapt-change` は `--type` が無ければ本文一致で
  起点を決め、訪問済み集合を持って辿る（#215）。
- **`backlog_claims.py release`** はクレームが無いとき 2 ではなく 4 で終了する。`worktree add` は保持者の
  いない項目をロックの中でクレームする。

### Fixed
- **`/architect:review-issue`** — `glab mr create` のターゲットブランチは `-b`。`-t` はタイトルで、
  `--integration-branch` 指定時にすべての MR がデフォルトブランチ向けになっていた。

## [0.69.0] - 2026-11-16

`review-report` を委譲ではなく計測にした。5 つの次元レビュアーはそれぞれ 4 MB の統合レポートを読むよう
指示されていたが、サブエージェントには読めない。そのため pipeline がこのフェーズに到達した 2 回とも自前で
検査し、どの予算でも解消できない不足として記録していた（Issue #201、PR #202）。

### Added
- **`tools/lib/report_review.py <project> [out=<file>]`** — HTML、`work/pipeline-progress.json`、
  `review-synthesis.json`、評価レポートから 5 次元を計測する: `reports/` 配下に Markdown 出力を持つ完了
  フェーズごとの文書、ラベルの近くにある MMI / DDD / 総合スコア / 判定、各ドメインストーリー・集約・
  状態機械の図と表、観点スコア・総合・判定・P0/P1 ID、全 Mermaid ブロック、`output_language` に対する
  見出し・段落ごとの CJK 比率、サイドバーのアンカー、ヘッダなしの表、プレースホルダ、ID なしの `TBD`、
  title、h1。所見は `RPT-1xx…5xx`（重大度・位置・推奨つき）、スコアはスキル自身の尺度、加重スコアと判定は
  その閾値による。legacy の参照レポートではエージェント自身のレビュー（4.9、minor 1 件）を再現する。
- **`tools/lib/report_review.test.py`** と `docs/test-suites.md` の行。

### Changed
- **`/architect:review-report`** — ステップ 1 でツールを実行（`allowed-tools`）、ステップ 2 はスクリプトに
  できない判断（後続フェーズより前に作られたレポート、薄い文書、誤カウントの `TBD`）、ステップ 3 は同じ式で
  再計算。レビューの `## Method` 行に計測内容と取り下げ・追加した所見を記す。5 つの `Agent()` プロンプトは
  削除（419 → 223 行）、pipeline の「自前で検査した」警告もなくなる。

## [0.68.1] - 2026-11-16

0.68.0 のテンプレート欠落を横展開で点検: 技術スキルのテンプレートがさらに 4 つ ELI5 セクションなしで始まって
いたのを修正し、スイートが全テンプレートを検査するようにした（Issue #198、PR #199）。

### Fixed
- **`evaluate-ddd`**（評価ファイル 2 つ。ステップ 4 がルールを名指し）、**`design-state-machine`**
  （状態モデル）、**`design-sql-migration`**（設計ビュー）— 出力テンプレートが `## ELI5` で始まる。
  パイプラインのサブエージェントはテンプレートを写し、フロントマターフックの差し戻しに応じないことが
  あるため、セクションをテンプレート自体に置く。

### Added
- **`tools/docs_consistency.test.py`** — フロントマターの skill が `TECHNICAL_REPORT_SKILLS` にある
  ```markdown テンプレートはすべて、題名の次の見出しが `## ELI5` であること。ADR テンプレート
  （`decided_at`）と `eli5: false` の opt-out は対象外。0.68.0 ではちょうど 4 つを名指しする。

## [0.68.0] - 2026-11-16

最後まで残っていた手作業の参照値がなくなった。`ec-monolith-legacy` は初回ランナー実行のスコアカードを
参照値として持ち（Issue #195、PR #196）、その実行で唯一不正だったレポートはテンプレートの欠落として
同じリリースで修正（Issue #194）。

### Added
- **`evals/outcomes/ec-monolith-legacy/reference-scorecard.json`** — ツールキット 0.67.0 での 2026-11-15 の実行
  （`--max-budget-usd 120` の `claude -p` 1 セッション、75 分、定価 USD 71.55）をタスクの閾値で採点したもの:
  フェーズ 23 完了・6 スキップ・0 失敗、ADR 20 件、Open Question 46 件、レポート 65 件で失敗 1。
  手作業の 2026-11-01 のカード（USD 39.24 はサブエージェント分を取りこぼし、品質ゲートは手動のコード生成
  連鎖の値）を置き換える。`report_validity.failures` が 1 である理由は `reference_run.caveats` に、
  数値は `task.md` と `evals/README.md` に記載。

### Changed
- **`ec-monolith-legacy` のコスト閾値** 60 → 90 USD: 旧上限は不完全な台帳から決めたもの。実測 71.55 に
  他タスクと同じ 4 分の 1 の余裕を持たせた。

### Fixed
- **`evaluate-mmi`** — 2 つの出力テンプレート（`mmi-by-module.md`、`mmi-overview.md`）が `## ELI5`
  セクションで始まり、ステップ 4 が `rules/eli5-summary.md` を名指しする。モジュール別のテンプレートが
  スコア表から始まっていたため、パイプラインのサブエージェントがそのまま従い、実行で唯一の不正レポートに
  なっていた（#194）。

## [0.67.0] - 2026-11-16

参照値のなかった最後のアウトカムタスク `greenfield-brief` に、初回ランナー実行の参照値を登録（Issue #191、
PR #192）。これで 3 タスクすべてがランナー由来の `reference-scorecard.json` を持つ。

### Added
- **`evals/outcomes/greenfield-brief/reference-scorecard.json`** — ツールキット 0.66.1 での 2026-11-15 の実行
  （`claude -p` 2 セッション、40 分、定価 USD 20.63）をタスクの閾値で採点したもの。9 項目すべて PASS:
  要件カバレッジ 12/12、フェーズ 8 完了・21 スキップ・0 失敗、レポート 31 件で失敗 0、ADR 9 件、
  Open Question 35 件（支店間の hold 優先度 OQ-004、「通知」の意味 OQ-011、期限切れ hold の保持 OQ-019 を
  含む）。設計レビューの FAIL（3.34/5、ILS 境界の major 9 件）は設計の所見であり、フェーズの失敗ではない。
  `reference_run.caveats` に depth `minimal` での自己採点レビューと `--auto` での英語既定を記録。`task.md`
  に数値を記載。

### Changed
- **`greenfield-brief` のコスト閾値** 25 → 30 USD。実測 20.63 では余裕が 2 割しかなく、他タスクより薄かった。
  他の閾値は据え置き。

## [0.66.1] - 2026-11-16

2026-11-15 の `ec-monolith-implementation` 参照実行で見つかった、予算とは無関係の所見 3 件の修正
（Issue #186–#188、PR #189）。

### Fixed
- **統合レポートが実行されなかったフェーズを示す。** `tools/build-report.py` がエグゼクティブサマリに
  「実行されなかったフェーズ」表を追加し、レジストリの `skipped` / `failed` 項目をオーケストレータが記録した
  理由とともに、HTML と Markdown の両方に出力言語で載せる。全フェーズが実行されたときは何も出さない。
  レポートは存在するディレクトリから組み立てるため、参照実行でスキップされた 6 フェーズは
  `work/pipeline-progress.json` でしか分からなかった。`tools/build_report.test.py` が検証する。(#186)
- **`tools/eval-outcomes.sh run` がスクラッチプロジェクトを独立した git リポジトリにする。** `git init` し、
  `reports/` / `generated/` / `work/` を `.git/info/exclude` で無視（入力の `.gitignore` は指紋の一部なので
  触らない）、入力を 1 コミットとしてランナーのローカル識別子で記録する。`verify-implementation` は
  「このディレクトリの git 履歴はプラグインリポジトリのもの」として test-first 記録を not-applicable に
  していた。(#187)
- **テストクラス 1 つは Gradle タスク 1 つで走る。** `rules/ai-code-quality-gate.md` のステージ 3 は
  プロジェクトが `contractTest` を宣言していればそれを使い、「各テストクラスはちょうど 1 つのタスクで走る」
  と明記。`generate-contract-tests` のステップ 7 は contract パッケージを `test` から、acceptance
  パッケージを `contractTest` から除外し、`generate-acceptance-tests` のステップ 6 は `test` /
  `integrationTest` / `contractTest` から acceptance パッケージを除外して各タスクを 1 回ずつ走らせて
  確かめる。参照実行では contract テスト 806 本が二重に数えられ、acceptance の `@Suite` が
  `NoTestsDiscoveredException` でゲートのステージ 3 と 4 を赤にしていた。(#188)

## [0.66.0] - 2026-11-16

アウトカムタスク `ec-monolith-implementation` の初めて有効なランナー実行（`claude -p` 8 セッション、4 時間 43 分、
定価 USD 187.39）を参照値として登録し、その実行で見つかった問題を修正した（Issue #181–#183、PR #184）。

### Added
- **`evals/outcomes/ec-monolith-implementation/reference-scorecard.json`** — 2026-11-15 のランナー実行をこの
  タスクの閾値で採点したもの。34 フェーズ（28 完了・6 スキップ）、Open Question 48 件、ADR 17 件、レポート 78
  件で失敗 0、ゲートは 9 ステージ中 4 で FAIL（unit テスト 967 本、mutation 98%）、テスト 1956 本で合格率
  99.69%、USD 187.39、16,998 秒。`reference_run.caveats` に pipeline セッションの予算による縮退と刻印のない
  2 フェーズを記す。`task.md` はこの実行を中心に書き直し、2026-11-01 の手作業の実行は履歴として残す。(#183)
- **`claude_options`** を `run` の全スコアカードに記録する。`tools/eval-outcomes.sh run` がタスク名の後ろに
  渡したオプションで、参照値がどの予算上限・モデル・権限モードで走ったかを示す。(#182)

### Changed
- **拡張層の全スキルが自分のフェーズを `work/pipeline-progress.json` に刻印する。** `EXTENSION_PHASES` の
  24 スキルの SKILL.md に `## Progress Registry` 節を置く（23 件を追加、`design-sql-migration` は既に記述済み）。
  最初のステップの前に `in_progress`（`plugin`、`started_at` 付き）、終わりに `completed`（`outputs`、`summary`
  付き）を書く。`skills/common/progress-registry.md` § The `in_progress` Contract のとおり。
  `tools/lib/pipeline_status_data.test.py` が節の有無を検証する。参照実行では `generate-test-specs` と
  `verify-implementation` が刻印せず、USD 17.01 が `_unassigned` に落ち、ダッシュボードには実行が見えなかった
  一方、兄弟の 5 スキルは自発的に刻印していた。`docs/skill-authoring.md` に規則を記載。(#181)
- **`ec-monolith-implementation` の閾値**を実測値から余裕を持たせて設定: コスト ≤ USD 240（旧 120 は台帳の
  裏付けのない推定値）、ADR ≥ 12、Open Question ≥ 30、ゲート下の unit テスト ≥ 500、生成テスト ≥ 1000 本で
  合格率 ≥ 0.95。(#183)
- **`tools/eval-outcomes.sh`** と `evals/README.md` § Outcome evals に、`--max-budget-usd` は実行全体ではなく
  セッションごとの上限であること、pipeline セッションだけで `samples/ec-monolith` では約 USD 65 かかること、
  USD 60 では方法を縮めて収める（`review-risk` のレビュアーごとの一次ファイル削減、`evaluate-mmi` /
  `evaluate-ddd` の軸別サブエージェント省略、`review-report` の 1 パス実行）うえで `warnings` に記録すること、
  推奨は USD 100 以上であることを記載。(#182)
- **`rules/token-pricing.md`** に台帳のバケット名を記載: 基本はフェーズ名そのままで、両マニフェストが定義する
  4 つの名前だけ項目の `plugin` を接頭辞に付ける。`architect:design-api+design-scalardb` は並列 2 フェーズ
  （片方が共有名）の 1 バケット。

## [0.65.2] - 2026-11-15

アウトカムタスク `ec-monolith-implementation` の初回有償実行で見つかった不具合の修正（Issue #176–#178）。
その実行は 8 コマンドを載せた `claude -p` を 1 回だけ発行し、費用を 20 分の 1 に記録し、毎回同じレポート 1 件で
失敗していた。スコアカードは参照値にならない。

### Fixed
- **`tools/eval-outcomes.sh run`** は各 `claude -p` の stdin を `/dev/null` から取る。`claude -p` は TTY でない
  stdin をプロンプトに読み込むため、最初のセッションがコマンド一覧の残りを飲み込んで全コマンドを自分で実行
  しようとし、`disable-model-invocation` の 4 スキルを拒否し、`quality_gate` と `test_results` が未計測のまま
  だった。`evals/evals.test.py` がリダイレクトを検証する。(#176)
- **`hooks/record_token_usage.py`** は Claude Code がセッション transcript の隣に書くサブエージェントの
  transcript（`<transcript dir>/<session>/subagents/agent-*.jsonl`、および SubagentStop の
  `agent_transcript_path`）をファイルごとのオフセットと recent ids で読む。`/architect:pipeline` は全フェーズを
  サブエージェントで走らせるため、パイプラインの台帳はオーケストレータの分しか記録していなかった（その実行で
  記録 USD 2.68 に対し請求 57.79。修正後の hook で 35 ファイルを再集計すると 57.79）。`rules/token-pricing.md`
  の「サブエージェントも同じ transcript に入る」という記述を訂正。(#177)
- **`reports/03_design/api-style-decisions.md`** に `eli5: false` を付ける（`rules/eli5-summary.md` §1 が
  技術スキルの非散文出力に与えるオプトアウト）。`design-api` が JSON から描画する表ビューを frontmatter hook が
  落とさなくなる。ec-monolith の 2 つのスコアカードの唯一の `report_validity` 失敗だった。(#178)
- **`tools/run-tests.sh`** は `evals/results/` を除外する。アウトカム実行はサンプルのコピーをそこに置き、
  `samples/ec-monolith/reference-set.test.py` のコピーがスイートとして走って失敗していた。

## [0.65.1] - 2026-11-15

0.60.1–0.65.0 のリリースに対するドキュメントの最新化（`/document-release`。出荷したコードとドキュメントを独立に
照合するレビュー付き）を単独でリリース。スキルやツールの挙動は変えていない。frontmatter のシグネチャを 2 つ補完。

### Changed
- **README** が出荷したものを述べる: `/architect:doctor` は checkout と比較し（`--checkout`）、`enabledPlugins`・
  フック登録・バンドルの pin を確認する。`analysis` プロファイルは `redesign` に依存する設計フェーズを除外し、
  プロファイルを広げれば skipped のフェーズを拾い直す。product パイプラインのプロファイルは
  `options.product_profile`。監査イベントの時刻はレジストリのスタンプ。アウトカム eval はしきい値を検証し、
  必須なのに測れない指標を失敗とし、`compare` で 2 つの実行を並べ、入力を pin する。タスクは 3 つで、参照
  スコアカードをコミット済み。ワークショップは回答済みの行を保つ。claim は tracker にミラーされ、Issue を
  あきらめたら release、worktree は保持者のもの。プラグインの件数を訂正（architect 75、infra の項目を追加）。
- **`docs/codex-usage.md`（+ ja）と `tools/omnigent/README.md`** に、フックのないランタイムが `PHASE_*` 監査
  イベントを自分で追記する方法を記した（`PHASE_STARTED` / `PHASE_COMPLETED` というイベント名で、レジストリの
  status 語ではない）。AGENTS.md のランタイム表も同じ名前を挙げる。
- **`docs/getting-started.md`（+ ja）**は `tools/doctor.sh` でのインストール確認と、バックログ納品の複数人向け
  フラグを説明する。**`docs/skill-reference.md`（+ ja）**の `deliver-backlog`・`implement-backlog`・`merge-issue`
  の行は claim・worktree・tracker ラベルを挙げる。**`docs/test-suites.md`** の監査ログ・claim・hooks・学習
  ルール・pipeline status・ワークショップ・Open Questions の各スイートの行は、いま守っている内容を述べる。
- **`evals/README.md`**: コミット済みの参照スコアカードは `run` ではなく手動実行を採点したものだと明記。トリガー
  ケースは 6 ではなく 7。**`skills/common/backlog-claims.md`** にツールの動詞（`list active=`、claim の
  `worktree=` キー、`worktree add` の `by=` / `steal=true`）、ロックファイル `claims.json.lock`、`#42` →
  `issue-42` のブランチ名を載せた。
- manifest の `profiles` コメントは `define-requirements` がすべてのプロファイルにあるとは言わない（`analysis`
  には greenfield の入口がない）。

### Fixed
- `/product:start` が `--import=<path>`（本文が既に受け付けていたデザインシステムの取り込み）を、
  `/architect:init-output` / `/product:init-output` が `--reset` を `argument-hint` で宣言する。カタログの
  シグネチャには既に載っていた。

## [0.65.0] - 2026-11-15

#157 のうち 2 項目 — Issue #125 と #126 が求め、0.55.0 / 0.56.0 が届けなかったもの — を、仕様判断なしに正しさが
上がるものとして選んだ（PR #173、tracking #158）。#157 の残りは理由を添えてクローズ。

### Changed
- **`PHASE_*` 監査イベントの時刻はフックではなくレジストリから。** `diff_registry` は各イベントの `ts` を、その
  status に対応するレジストリのスタンプから取る — `in_progress` は `started_at`、`completed` / `failed` / `skipped`
  は `completed_at`、`awaiting_approval` / `revising` は `updated_at` — エントリにスタンプがないときだけフックの
  時計に戻る。2 回の発火の間に `pending` から `in_progress` を通り越したフェーズには、フックが見逃した
  `PHASE_STARTED` を `started_at` から復元する。`registry_statuses` はスタンプを運ぶ（解析できないものは `null`）。
  フック自体は変更なし。
- **`workshop_sheet.py collect` が 8 列のストアでも役割を保つ。** 署名された役割が届き、ストアに Role 列が
  ないときは列を追加する — ヘッダに `| Role |`、区切り行にセル、表の他の行に空セル — 役割を黙って落とさない。
  `rules/open-questions.md` §6 はこのツールを最初の書き手の一つとして挙げる。

## [0.64.0] - 2026-11-15

0.57.0 のアウトカム eval が、測ると言ったものを測るようになった（#154、PR #171。v0.53.1..v0.60.0 のレビュー、
tracking #158）。新タスクの有料実行は別途。

### Added
- **`tools/eval-outcomes.sh compare <a> <b> [<task>]`** — 2 つのスコアカード（またはその場で採点するプロジェクト
  ディレクトリ）を、主要な指標とタスクのしきい値について並べ、片側が測っていない行には `not comparable` を付ける。
  `evals/README.md` の AI-DLC 比較プロトコルのステップ 2。
- **入力の pin。** `tools/lib/outcome_graders.py fingerprint <dir>` はタスク入力の sha256（出力・ビルド
  ディレクトリ・タスク自身のファイルは除く）。各 `task.json` が `input_sha256` として pin し、`run` は不一致を
  警告して両方のハッシュをスコアカードに記録し、`evals/evals.test.py` は入力が変わったら新しい pin が来るまで
  失敗する。
- **タスク `ec-monolith-implementation`**: パイプラインの後に `design-implementation --layering=ddd`・
  `generate-test-specs`・`generate-scalardb-code`・`generate-api-code`・`generate-contract-tests`・
  `generate-acceptance-tests`・`verify-implementation --gate` をすべて `--auto` で — `quality_gate` と
  `test_results` を測るタスクで、しきい値はすべて必須。`task.md` に 2026-11-01 の手動実行の参照値を載せた。
  ランナーでの実行は未実施。
- **`evals/outcomes/ec-monolith-legacy/reference-scorecard.json`**: 2026-11-01 の実行を 2026-11-15 に採点した、
  スコアカードのコミット済みの例（`report_validity.failures` で FAIL: 77 レポート中 1 件）。

### Changed
- **しきい値を先に検証する。** `validate_expected` は未知のキー、素の値、未知の grader、数値でない境界、リストでない
  `in`、真偽値でない `required`、比較のないルールを拒否し、採点の前に各問題を挙げて exit 2。値の型がルールと
  比較できないときは、トレースバック（FAIL と同じ exit 1 で出ていた）ではなく、エラーを添えた失敗チェック。
- **unmeasured は、任意でなければ失敗。** 測れていない指標へのしきい値は失敗する — 実行はその成果物を出すはず
  だった — ただしルールが `"required": false` なら unmeasured として列挙する。`ec-monolith-legacy` は codegen を
  走らせないので `quality_gate.verdict` をそう印し、空振りで通らなくなった。
- **`requirement_coverage` は設計層の引用だけを数える。** `RULE-` / `EX-` / `CHAIN-` ノードや、`define-requirements`
  ほか要件層スキルが書いたノードが自分の `FR-` を引用するのは要件の作業で、`cited_only_by_requirement_tier` として
  別に列挙する。greenfield のカバレッジが設計の中身にかかわらず 1.0 近くになることはなくなった。
- `evals/README.md` に、ヘッドレスの `run` にはタスク名の後に `--permission-mode bypassPermissions`（または
  `--dangerously-skip-permissions`）が必要なこと、実行結果をタスクの参照にする手順を記した。

## [0.63.0] - 2026-11-15

`/architect:doctor` が checkout と比較し、#130 が求めたチェックを行う（#155、PR #169。v0.53.1..v0.60.0 の
レビュー、tracking #158）。

### Added
- **`--checkout=<path>`**（`tools/doctor.sh` では `checkout=`）: インストール済みプラグインの比較対象となる
  checkout。省略時は、カレントまたはプロジェクトディレクトリがこの marketplace の checkout ならそれ、そうでなければ
  doctor 自身が走っている複製 — スラッシュコマンドではインストール済みの複製そのものなので、「新しい checkout が
  ある」は決して検出できなかった。レポートは何と比較したかを述べ（`compared against …`、JSON では
  `checkout_source`）、それが利用者の問いならスキルはパスを尋ねる。checkout でないパスの `checkout=` は exit 2。
- **新しいチェック。** 各プラグインが `~/.claude/settings.json` の `enabledPlugins` で有効か（無効・未記載は警告）、
  インストール済みの複製の `hooks.json` が checkout のフックをすべて登録しスクリプトが揃っているか
  （`hooks registered (<plugin> <version>)`）、リポジトリのすべてのフックスクリプトが 1 ツール呼び出しにつき 1 回の
  ガード `claim.sh` を呼ぶか、ScalarDB/ScalarDL バンドルの pin — タグかコミット、その日付、各製品の
  `latest_version` — で 180 日より古い pin は `tools/update-okf-bundle.sh` を挙げて警告、プロジェクトの
  `reports/` / `work/` / `generated/` レイアウト。

### Fixed
- 学習ルールのチェックは常に `work/learned-rules.json` ではなく `options.learned_rules_path` が指すストアを読む
  （共有ストアがなければ警告）。監査ログの非 UTF-8 バイトはクラッシュではなく malformed line。

## [0.62.0] - 2026-11-15

0.59.0 の claim ライフサイクルを、複数の人が複数のマシンで使っても安全にした（#153、PR #167。v0.53.1..v0.60.0 の
レビュー、tracking #158）。

### Added
- **他のマシンから見える事実は tracker。** claim は tracker 上に Issue の assignee と `claim::<login>` ラベル
  （GitLab は scoped、GitHub は `claim:<login>`、`<login>` は `glab` / `gh` のサインインアカウント）として
  ミラーされ、実行は Epic の `claim::*` ラベルをこの checkout の `reports/backlog/claims.json` より先に読む —
  このファイルは gitignore 対象の `reports/` 配下にあり、マシンの外に出ることがなかった。他の login のラベルは
  ファイルが何と言おうと保持中、ラベルが消えたローカル claim は `reason=tracker` で release、ラベルのない
  ローカル claim は再ミラー。`deliver-backlog`（Step 1）・`implement-backlog`（claim とミラー）・`merge-issue`
  （release とラベル削除）が、どのステップが何を書くかを述べる。`--dry-run` は何も書かない
  （`skills/common/backlog-claims.md` § Claims）。
- **あきらめたら release、一時停止なら保持。** ブロックされたレビューやサブスキルの失敗で利用者が Issue を
  skip / abort すると、`deliver-backlog` は claim を release（`reason=aborted` / `blocked`）してラベルを外す。
  halt なら claim を保持し、サマリーに再開コマンドとともに名指しする。
- **`worktree add … [by=] [steal=true]`** は他の人が保持する Issue を拒否する（exit 3）。`steal=true` なら先に
  claim を奪う — worktree は保持者のもの。

### Changed
- `tools/lib/backlog_claims.py` はすべての read-modify-write の間 `claims.json.lock` を保持し、プロセスごとの
  一時ファイル経由で書く。1 つの item に 6 並列で claim すると保持者は 1 人、残り 5 つは exit 3。12 item に
  12 並列ならすべて記録される。
- steal は奪う側の `ITEM_CLAIMED` の前に、保持者の claim を `ITEM_RELEASED` イベント（`detail` = `stolen from
  <holder>`）付きで release する。
- `git config user.name` も `by=` もないときは usage error（exit 2） — `unknown` という保持者は作らない
  （名前のない人全員が 1 人の保持者になってしまう）。
- `--parallel` では `deliver-backlog` がステージ (b) の `review-issue` を、sonnet の実装サブエージェントが
  戻った後に独立した `model: opus` サブエージェントで実行する。内側で走らせるとレビューのティアが黙って
  落ちていた。

## [0.61.0] - 2026-11-15

0.58.0 の学習ループが自動実行でも閉じるようになった（#152、PR #165。v0.53.1..v0.60.0 のレビュー、tracking #158）。

### Added
- **`/architect:start` が `proposed` のまま残ったルールを決める**（実行開始時のステップ 3b）: 以前の
  `/architect:pipeline` 実行や、共有ストアを使う別プロジェクトが提案して誰も決めていないルールを、
  発生回数と根拠を添えてルールごとに 1 問ずつ利用者に問い、最初の設計フェーズの前に
  `learned_rules.py decide` で記録する。受理したものはその実行から効く。`/architect:pipeline` の最終
  メッセージは `proposed` のまま残したルールを列挙し、そのことを述べる。`rules/learned-rules.md` §3 に
  2 つの決定時点を記した。
- **読者を 3 スキル追加。** `redesign`・`design-aggregate`・`design-data-layer` が、
  `design-microservices`・`design-api`・`design-scalardb`・`design-implementation` と同じく、決定の前に
  自分のフェーズの受理済みルールを読む。§4 と README は 7 スキルすべてを挙げる。
- **`learned_rules.py propose … phase=<skill>`** が `RULE_PROPOSED` イベントに提案したスキルを書く
  （既定は `review-synthesizer`、`review-issue` は自分を渡す）。すべての提案を synthesizer に帰属させなくなった。

### Changed
- `review-synthesizer` のステップ 3b から「`--auto` のとき」を削除 — このスキルにそのフラグはなく、条項は
  一度も効かなかった。`options.learnings`（オーケストレータの `--no-learnings`）が唯一のスイッチで、自動
  実行も対話実行と同じように提案する。
- 学習ルールストアへの書き込みは read-modify-write の間 `<store>.lock` を保持し、プロセスごとの一時
  ファイル経由で書く。並列の提案者 — サブエージェントや、共有ストアを使う 2 プロジェクト — が id を
  共有したりルールを失ったりしない（テストでは 12 並列）。

## [0.60.3] - 2026-11-15

v0.53.1..v0.60.0 のレビューのドキュメント項目（#156、PR #163、tracking #158）: ルール・スキル・カタログが、
0.54.0–0.60.0 のコードがしないことを約束していたり、誤って説明していた箇所。

### Changed
- **フックのないランタイムでの `PHASE_*` イベント。** `skills/common/progress-registry.md` § Audit Log は
  Codex と Omnigent に「フックを手で実行する」と書いていたが、フックは標準入力の Claude Code ペイロードを
  読むもので、手で実行しても何も出さない。オーケストレータがレジストリへのスタンプ直後に自分でイベントを
  追記する — `/architect:pipeline` のステップ 8 にコマンドを、AGENTS.md のランタイム表に行を加えた。
- **監査イベントの書き手表**に `/product:validate-assumptions`（`GATE_*` と `go` / `no-go` の
  `VERDICT_RECORDED`）、`tools/lib/workshop_sheet.py`（`render` で `QUESTION_ASKED`、`collect` で
  `QUESTION_ANSWERED`）、`RULE_PROPOSED` の提案者としての `review-issue`（どちらが実行してもイベントの
  `phase` は `review-synthesizer`。#152 まで）、ADR を書く 5 スキルの名前を載せた。
- **ADR を書く 5 スキル**（`redesign`・`design-microservices`・`design-scalardb`・`design-data-layer`・
  `design-api`）が、ルールを指すだけでなく `schema_version: 2`・`deciders`・`approved_by`・`ADR_RECORDED`
  イベントを自分で述べる。
- **`--workshop` を持つ 5 スキル**が `--auto --workshop` はエラーだと述べる（「`--auto` とは併用しない」だった）。
- **Usage 行の規則**（AGENTS.md、`docs/skill-authoring.md`）を `tools/docs_consistency.test.py` が実際に
  強制する内容に揃えた: シグネチャを本文に再掲する — `**Usage:**` 行か呼び出しのコードブロック（26 スキルは
  コードブロック）。
- **件数。** AGENTS.md と README の utility 行は n = 8 に合わせて 8 コマンドを列挙する — `report-token-cost`
  は extension tier。AGENTS.md は Codex の 32,768 バイト予算に対して 32,737 バイト。
- `tools/lib/audit_log.py list tail=` は整数でなければ usage error（exit 2）。`0` か省略で全件（文書化）。
  `tools/lib/outcome_graders.py` は受け付ける `equals` しきい値を docstring に載せた。`/scalardb:build-app`
  は両カタログで `SKILL.md` どおり `sonnet`。

## [0.60.2] - 2026-11-15

v0.53.1..v0.60.0 のレビュー（tracking #158）からさらに 2 件、#150 と #151 を修正（PR #161）。

### Fixed
- **ワークショップの `collect` がストアを優先する**（#150）。`tools/lib/workshop_sheet.py collect` は、
  ストアで既に `answered` の行を書き換え（ルールでは古いシートはストアに取って代わられる）、実行ごとに
  `QUESTION_ANSWERED` を再度追記し、`|` をエスケープせずに書くため、パイプを含む回答で以降の列がずれていた。
  その間に回答済みになった行は `superseded` として報告して触らず（`overwrite=true` でシートを優先）、
  実際に変わった行だけを記録し、パイプは `\|` として保存する（`open_questions.escape_cell`、`split_cells`
  が `|` に戻す）。
- **除外フェーズが古いスタンプを引き継がない**（#151）。実行の profile・depth・`skip_phases` の外にある
  フェーズが記録済みの `in_progress` / `awaiting_approval` / `revising` を保持して現在のフェーズとして表示され、
  除外理由（"outside profile poc"、"depth minimal"）を summary に持つ `skipped` は profile を広げた後も skipped
  のままで、`resume_point` は何を指していてもそのまま通していた。`tools/lib/pipeline_status_data.py` は、
  除外下の live な status を警告付きで `skipped` として表示し、除外理由が成り立たなくなった skip を `pending`
  として読み直し、除外フェーズや存在しないフェーズを指す resume point を警告付きで落とす。レジストリ契約、
  `/architect:pipeline`、`/architect:start` に規則を記した。

## [0.60.1] - 2026-11-15

v0.53.1..v0.60.0 のレビュー（tracking #158）で 12 件の欠陥と差分が見つかった。このリリースは、データを失うか
既存の挙動を変える 4 件（#146–#149、PR #159）を修正する。

### Fixed
- **`options.profile` が 2 つのパイプラインで衝突しなくなった**（#146）。`/product:init-output` は
  `"profile": "full"` を書き、product manifest の profiles は素のフェーズ配列なので、すべての product
  プロジェクトでダッシュボードと `/architect:doctor` が「product manifest の profile ではない」と警告し、
  handoff 後のレジストリにある `mvp` は未知の architect profile として読まれていた。product の実行は
  `options.product_profile` に記録するようにし、`tools/lib/pipeline_status_data.py` の `profile_option`
  は旧来の綴りも product のものとして読む。architect 側が product の名前を読んだときは未設定扱いで、
  警告しない。配列形の profile は depth なしの `{"phases": [...]}` に解決する。doctor は両パイプラインを
  解決する。
- **`analysis`（`--analyze-only`）が `redesign` に依存する設計フェーズを通さなくなった**（#147）。
  `profile_exclusions` は evidence-gated フェーズを depth でしか除外しなかったため、`design-aggregate`・
  `design-state-machine`・`create-domain-story` が、土台になる redesign がないまま standard depth で
  実行対象に残っていた。依存先（他の gated フェーズを経由した推移的なものも含む）を profile が実行しない
  gated フェーズは、どの depth でも profile の外になる。`poc` では引き続き `depth` として外れる。
  manifest のコメントと 2 つのオーケストレータにも記した。
- **`worktree remove` が未コミットの作業を含む checkout を拒否する**（#148）。`git worktree remove --force`
  を実行しており、`merge-issue` がマージごとに呼ぶため、Issue の worktree にある未保存の作業が黙って
  消えていた。先に `git status --porcelain` を実行し、ファイルを列挙して exit 3 で止まる。`force=true`
  なら破棄するが、`merge-issue` は自分では渡さない。
- **読めないレジストリで `PHASE_*` 監査イベントが重複しなくなった**（#149）。`hooks/record_token_usage.py`
  は書き込み途中や解析不能な `work/pipeline-progress.json` を空として読み、checkpoint を `{}` に戻して
  次の発火で全フェーズを再発火していた。読めないレジストリでは checkpoint を保ち、何も出さない。イベントは
  台帳の保存後に追記するので、checkpoint より先に書かれることがない。

## [0.60.0] - 2026-11-14

### Added
- **`/architect:doctor`**（#130、#144）。これから実行するものが思っているとおりかを 1 画面で示す:
  リポジトリ（marketplace、4 プラグインの版が揃っているか、登録スキルすべてに `SKILL.md` があるか、
  フックのスクリプト、`claim.sh`）、ツール（`bash`・`git`・`python3` は必須、`gh`・`glab`・`claude`・`rtk`
  は任意）、インストール済みの Claude Code プラグインとリポジトリの版の比較 — セッションが使うのは
  インストール済みの複製なので、新しい checkout が最もよくある驚きになる — 2 つの知識バンドルが揃っていて
  `stale_after` を過ぎていないか、プロジェクトではレジストリの options・profile・depth、全フェーズの
  status、承認待ちのフェーズ、Open Questions ストア、監査ログ、学習ルール、claim。チェックごとに 1 行、
  `ok` / `warn` / `FAIL`、失敗があれば exit 1、何も書かない（セッション外では `tools/doctor.sh`）。
  コマンドは 118 に。
- **`docs/runtimes-assessment.md`**: Kiro・GitHub Copilot・Cursor がスキル・フック・サブエージェントに
  ついて文書で述べていること、このツールキットのファイルにとって何が帰結するか、確認できなかったこと、
  対応を約束する前に行う 5 つの計測。これらのランタイムでは何も実行していない。`AGENTS.md` は引き続き
  3 つのランタイムを挙げる。

### Changed
- AGENTS.md の Tool Priority 節を 1 文に縮め、Codex の 32 KiB 予算内に収めた。
- 0.59.0 の項の PR 参照を #142 に訂正（#141-#142 と書いていた）。

## [0.59.0] - 2026-11-14

### Added
- **複数チームでのバックログ納品**（#129、#142）。契約は `skills/common/backlog-claims.md`、
  ツールは `tools/lib/backlog_claims.py`。**claim**（`reports/backlog/claims.json`）は誰がいつから、
  どのブランチと worktree で、どの統合ブランチに向けて Issue を持っているかを記録する — `claim` は他の人が
  持っていれば保持者を名指しして exit 3、`steal=true` は奪って前の保持者を記録、`release` は理由付きで終える。
  claim と release はすべて `ITEM_CLAIMED` / `ITEM_RELEASED` の監査イベント。**Issue ごとの worktree**
  （`worktree add <item>` が `../<project>-worktrees/<item>` を `feat/<item>` で作り、既存ブランチは再利用、
  `worktree remove` はブランチを残す）で、同じ Epic の 2 つの Issue が checkout を共有しない。
  `/architect:deliver-backlog` は claim を読んで他の人が持つ Issue を外し（`--steal` で奪う）、順番が来た
  Issue を claim し、`--parallel=N` で独立した Issue を各自の worktree（`--worktree-root`）の前景
  サブエージェントとして 3 つずつ並列に進め、承認はまとめて問い、`--integration-branch=<name>` では
  すべての PR/MR をそのブランチに向け、Epic の最後に統合ブランチ自身の PR/MR を既定ブランチへ送る
  人のゲートを置く。`/architect:implement-backlog` は `--worktree-root` を受け取り、ソースルートを Issue の
  worktree 内に解決する（reports と work はメインの checkout に残す）。`/architect:merge-issue` は
  `--integration-branch` を受け取り、PR/MR の base を確認し、マージ後に claim を解放して worktree を消す。
  `/architect:review-issue` は claim に統合ブランチがあればそれを base に PR/MR を出す。

## [0.58.0] - 2026-11-14

### Added
- **学習ループ**（#128、#140）。レビューが繰り返し見つけるものが、次の設計が読むルールになる。
  `rules/learned-rules.md` がストアを定める — `work/learned-rules.json`、または
  `options.learned_rules_path` で指すプロジェクト横断の 1 ファイル — `LR-###` のルールは適用フェーズの
  scope、`review-knowledge.md` と同じ語彙の category、ガードレールの一文、anti-pattern と rationale、
  提案ごとの origin、出現回数を持つ。書き込みはすべて追記で、ルールは `rejected` になるだけで削除されない。
  `tools/lib/learned_rules.py` が唯一の書き手: `propose` は文で重複排除し（同じルールは scope を広げた
  出現 1 回、却下済みを再提案すれば新 ID）、`decide` は誰がなぜ受理・却下したかを記録し、
  `list scope=<phase>` はスキルが読む受理済みルールを返し、`render` は Markdown ビューを書く。
  `review-synthesizer`（Step 3b）は繰り返す指摘 — 2 観点以上、既存ルールに一致、P0/P1 — からルールを
  提案する（`--auto` または `options.learnings: false` では提案しない）。`review-issue` も一般化できる教訓を
  提案する。`/architect:start` は synthesizer の提案を利用者に受理・却下で問い、`/architect:pipeline` は
  `proposed` のまま残して列挙する。両方に `--no-learnings`。`design-microservices`・`design-api`・
  `design-scalardb`・`design-implementation` は判断の前に自フェーズの受理済みルールを読み、形作った判断で
  その `LR-` を引用する。`RULE_PROPOSED` / `RULE_ACCEPTED` / `RULE_REJECTED` が監査語彙の `learning`
  カテゴリとして加わる。

## [0.57.0] - 2026-11-14

### Added
- **アウトカム Eval**（#127、#138）。Eval は「正しいスキルが発火したか」だけを測っていたが、実行が何を
  生み出したかも測るようになった。`tools/lib/outcome_graders.py` はプロジェクトディレクトリだけを読み
  （トランスクリプトは読まない）、10 の指標を出す: `work/traceability.json` 上の要件カバレッジ（未到達と
  宙に浮いた ID を名指し）、状態別の Open Questions（`unasked` は実行が一度も聞かなかったもの）、ADR の
  件数・検証エラー・承認者、全レポートの 2 つの出力バリデータ通過、品質ゲートの判定とステージ、JUnit の
  スイート別合格率、プロファイル付きのフェーズ状態、フェーズ別コスト、レジストリの時刻からの壁時計と
  フェーズ時間、監査ログからの人的労力（質問・却下されたゲート・手直し）。存在しない入力は「未計測」で
  あり、決して 0 ではない。しきい値はタスクの `expected.json`（`<metric>.<field>` に対する `min` /
  `max` / `in` / `equals`）に置き、未計測のしきい値は列挙され、計測済みのしきい値に失敗が無ければ PASS。
  `tools/eval-outcomes.sh grade <project> [<task>]` は実行済みプロジェクト（このツールキットでも、同じ
  ブリーフを与えた他のツールキットでも）を採点し、`run <task>` は固定タスクをステージして `claude -p`
  でコマンドを実行し、結果を `evals/results/` に採点する。`evals/outcomes/` に 2 タスク:
  `ec-monolith-legacy`（サンプルのモノリスを `--profile=full` で。しきい値は 2026-11-01 の参照実行から）
  と `greenfield-brief`（図書館予約の 1 ページのブリーフを `define-requirements` と `--profile=poc` で。
  他のツールキットに渡すタスク）。`evals/README.md` § Outcome evals に比較プロトコル: 同じブリーフ・
  モデル・ハーネス、同じ物差し、相手側で計測できない指標は「比較不能」と報告、主張の前に複数回実行。
  `evals/evals.test.py` がタスクの読込可能性を保つ。

## [0.56.0] - 2026-11-14

### Added
- **決定の役割と、誰が何を承認したか**（#126、#136）。`docs/decision-roles.md` が 8 つの役割（product
  owner、business sponsor、domain expert、architect、security、operations、legal、engineering lead）と、
  それぞれが何を決め、どのゲートを承認するかを定める。Open Questions ストアに `Owner` の隣の `Role` 列を
  追加 — 質問の回答を必要とする「席」であり、人だけではない（`rules/open-questions.md` §6。読み手は
  ヘッダで列を探すので、8 列の既存ストアもそのまま読める）。`tools/lib/open_questions.py <project>
  by=role|owner|status|phase` が「誰の回答待ちか」を一覧し、`/architect:report-status` に行を追加。
  ADR に `deciders`・`approved_by`・`evidence` を追加（`rules/architecture-decision-records.md` §2）。
  `schema_version: 2` では必須（`deciders` は常に、`approved_by` は `accepted` のとき）、どちらの版でも
  形を検証し、版 1 の既存レコードはそのまま。`proposed` の昇格は `approved_by` を書く。
- **ワークショップモード**（`rules/open-questions.md` §9、`tools/lib/workshop_sheet.py`）。
  `define-requirements`・`design-aggregate`・`design-state-machine`・`/product:define-scope`・
  `/product:validate-assumptions` の `--workshop` は、フェーズの質問をセッションではなく「部屋」に渡す。
  質問をストアに記録し、チェックボックスの選択肢・役割・`Answer:` / `Answered by:` / `Role:` 行を持つ
  `work/workshop/<phase>.md` に描き出し（質問ごとに `QUESTION_ASKED`）、フェーズを `awaiting_approval`
  にして止まる。人はどのエディタでも回答して署名する。次の実行が各回答をストアの行と監査ログ
  （署名者を actor とする `QUESTION_ANSWERED`）に集めて続行するか、未回答の質問が待つ役割を名指しして
  再び止まる。`--auto --workshop` はエラー。
- `/product:validate-assumptions` が `go` / `no-go` を `VERDICT_RECORDED` として記録する。

## [0.55.0] - 2026-11-14

### Added
- **プロジェクトの監査ログ**（#125、#134）。`work/audit/events.jsonl` は実行の履歴を追記専用で持つ —
  1 行 1 イベントの JSON、両パイプラインで 1 ファイル、書き換えない — 「いまどこか」を示すレジストリの
  隣に「何が起きて誰が決めたか」を置く。`tools/lib/audit_log.py` がライブラリ兼コマンドライン
  （`python3 tools/lib/audit_log.py <project> <EVENT> phase=… ref=… detail=…`、`list tail=N` で読む）。
  actor は `git config user.name` で、メールは読まない。語彙は 5 カテゴリ 16 種: `PHASE_STARTED /
  COMPLETED / FAILED / SKIPPED / AWAITING_APPROVAL / REVISING`、`GATE_APPROVED / REJECTED / SKIPPED`、
  `QUESTION_ASKED / ANSWERED / DEFERRED`、`ADR_RECORDED`、`VERDICT_RECORDED`、`PR_OPENED / PR_MERGED`。
  未知のイベントは exit 2 で何も追記しない。レジストリを既に監視している `hooks/record_token_usage.py`
  が、2 回の起動の間に観測した status 遷移ごとに 1 件の `PHASE_*` イベントを追記する（初回の起動は
  ベースラインのみ）。残りはゲートを持つスキルが書く — `deliver-backlog`・`merge-issue`・
  `capture-followup` が `GATE_*`、`review-issue` と `merge-issue` が PR イベント、`review-synthesizer` が
  判定、質問するすべてのスキルが `rules/open-questions.md` §6 に従って質問イベント、ADR を書くすべての
  スキルが `rules/architecture-decision-records.md` §4 に従って `ADR_RECORDED`。契約は
  `skills/common/progress-registry.md` § Audit Log。
- **人のゲートを表す 2 つの status と再開位置。** `awaiting_approval` — 成果物は書かれ、人の回答か承認を
  待っている。依存先をブロックし、runnable にはならず、再開時はもう一度聞く（スキップしない） — と
  `revising`（却下や回答を受けた手直し中。トークンは `in_progress` と同様に帰属）。`/architect:start` は
  サブエージェントのフェーズが返した質問の前後でこれらを押す。`/architect:pipeline` はどちらも書かず、
  見つけた `awaiting_approval` はそのまま残して最終メッセージで `start` に委ねる。レジストリのトップレベル
  `resume_point`（`phase`・`step`・`note`）は中断した対話フェーズの続きを示し、`start` が step 間で書き、
  完了時に消す。`/architect:report-status` は両 status、「承認待ち」のヘッダ行、再開位置を日英で表示し、
  `--json` にも出す。

### Changed
- README に監査ログの説明、AGENTS.md のフック項目に名前を追加。`docs/test-suites.md` に
  `tools/lib/audit_log.test.py` の行と、recorder・ダッシュボードの新しいチェックを追加。

## [0.54.0] - 2026-11-14

### Added
- **architect パイプラインのワークフロープロファイルと実行深度**（#124、#132）。コアパイプラインは依頼の
  内容にかかわらず 29 フェーズすべてを実行していた（product プラグインには既に `--profile` があった）。
  `skills/common/skill-dependencies.yaml` に 2 つのデータ表を追加した。`profiles` は実行する基幹フェーズを
  名指しする — `full`（全フェーズ。指定が無いときの実行）、`enterprise`（`full` を comprehensive 深度で）、
  `poc`（目標アーキテクチャと API 契約までの最短経路、レビュー 2 観点）、`analysis`（調査と評価のみ。
  `--analyze-only` が実行していたもの）。`depths` は `minimal` / `standard` / `comprehensive` で、
  `review-synthesizer` に入るレビュー観点、`evidence_gated: true` を付けた 6 つの任意フェーズに対する
  `optional_phases` モード（`none` / `evidence` / `all`）、観点が独立レビュアーを起動するかを決める。
  `/architect:pipeline` と `/architect:start` は `--profile` と `--depth` を受け取る。pipeline の
  § Profile and Depth に、フェーズ集合の解決と記録（`options.profile`、`options.depth`）、実行対象外の
  フェーズを summary `outside profile <name>` / `depth <name>` の `skipped` として記録すること、minimal 深度で
  レビュー観点が自分で採点するのは利用者の選択であり `warnings` ではなく options に記録することを書いた。
  `/architect:start` は初期化時の質問バッチで依頼文からプロファイルを提案し、3 つの Option 節は深度に従う。
  どのプロファイルも、列挙したフェーズの必須依存を同じプロファイル内で実行することを
  `tools/lib/pipeline_status_data.test.py` が固定する。
- **ダッシュボードがプロファイルを読む。** `/architect:report-status` は `options.profile` / `options.depth` を
  manifest に対して解決し、実行対象外のフェーズを `profile` または `depth` として除外表示する（詳細欄に理由、
  ヘッダに `profile … · depth …`、日英）。未定義の名前は警告を出して何も除外しない。手動拡張ティアには
  触れない。除外された依存先が依存元をブロックすることはない。

### Changed
- `skills/common/subagent-model.test.py` は manifest の `phases:` ブロックだけを読む（追加したプロファイル名を
  スキルディレクトリとして読んでいた）。
- ドキュメント: 進捗レジストリの options 表（`profile`、`depth`）、両言語のスキルカタログ、README
  § Profiles and Depth、AGENTS.md（1 文）、`docs/test-suites.md`。

## [0.53.1] - 2026-11-12

### Changed
- **Kyverno の指針: 従来型の非推奨スケジュールと CEL への移行。** 同梱の Kubernetes/Terraform バンドルの
  `security/kyverno.md` を、kyverno.io のドキュメント再構成を受けて再検証した。Policy types overview は
  CEL ベースの type だけを掲げる構成になったため、`ClusterPolicy` / `Policy` の非推奨スケジュール
  （1.18 で stable、1.19 で deprecated、1.20 で削除）は同ページの 1.19 版を出典に追加して引用し直した。
  移行ガイド（Migrating to CEL Policies）を 2 つ目の出典として追加し、その内容を反映した。
  `kyverno_legacy_policies_total` gauge とその alert、`kyverno-pre` の `LegacyPolicyPresent` event、
  `kyverno migrate` は形を変換するだけで policy logic は変換しないこと、CEL に直接の対応が無い rule
  （`validate.podSecurity`・`allowExistingViolations`・`failureActionOverrides`・
  `mutate.patchStrategicMerge`・`validate.manifests`）、書き換えが要る Chainsaw test、Audit から Enforce
  への切替に相当する `validationActions`（`Audit` / `Deny` / `Warn`）、report の結果種別の `warn` である。
  確認事項に 2026-11-12 時点の release 状況（最新 stable は 1.19.2、v1.20.0 は rc.5）を記録し、
  `stale_after` は v1.20 GA 待ちのため 2026-12-01 のまま。
- **Argo CD と Helm の指針。** `delivery/argocd.md` に Sync Phases and Waves の hook の注意点
  （hook は毎回の sync で実行される、PreSync hook の credential は Application 外か低い wave の hook
  Secret に置く、`ttlSecondsAfterFinished` でなく `hook-delete-policy` を使う、Job の exit 0 だけで
  phase が成功になり長い migration は operation timeout にかかる、prune は wave の逆順で進む）、
  設計上未認証の `/swagger-ui` と無効化する `server.disable.swagger.ui`、同じ commit で失敗した sync の
  ための `syncPolicy.retry`、および rollback の記述の訂正（automated sync が有効な Application は
  rollback できない。無効化して rollback し、再有効化すると Git が再適用される）を追記した。
  `foundation/helm.md` に `helm.sh/resource-policy: keep` と `helm uninstall --cascade orphan`、
  uninstall した release は `--keep-history` で record を残した場合を除き rollback できないことを追記した。
  `delivery/gitlab-cicd.md` と `architecture/design-build-checklist.md` は再確認のみで日付以外は変更なし。
  upstream の状態（`knowledge/okf-k8s-tf-upstream/`）は 2026-11-12（JST）の収集結果で、再検証待ちの
  文書はない。

## [0.53.0] - 2026-11-01

### Added
- **`full-report.html` の横に `full-report.md`。** `/architect:report` と `/product:report` は、1 回のビルドで統合レポートを 2 つ書く。HTML はこれまでどおりで、同じレポートを Markdown でも出力する。Git ホスティング、エディタ、差分、別のモデルへの入力で読むためのものである。章、文書、アンカーは HTML と同じものが同じ順に並ぶ。各文書はその文書自身の Markdown で、リンクと見出しは HTML と同じ変換をし、フェンスはそのまま残すので、Mermaid は Markdown を表示できる場所ならどこでも描画される。エグゼクティブサマリはパイプ表になる。フロントマターに `title`、`schema_version`、`skill` を持ち、本文に H1 はないので、レポートの 2 つのフックを通る。ビルダー自身の HTML を Markdown にする処理は `tools/lib/report_markdown.py` で、`tools/build_report.test.py` に検査を加えた。`.md` で終わる `--output` は Markdown の出力先になり、HTML はその横に書く。両方のマニフェストに新しい出力を宣言した。`tools/docs-site.sh` はこのファイルを取り込まない。各文書はすでに個別のページになっているからである。

### Changed
- **すべてのスキルの説明文を書き直した。** 117 件すべてを、スキルが何をするかを具体的な言葉で書き、いつ使うかを添える形にそろえた。繰り返しの決まり文句（「parallel review system の 1 観点として使う」「X の出力が前提」）、大文字の警告、Markdown は除いた。Claude Code が上限をかける一覧は 24,000 文字から 17,053 文字に、モデルが実際に見る部分（`disable-model-invocation` のない 96 件）は 19,123 文字から 14,175 文字に減った。他のプラグインのスキルが約 300 件ある環境では、この 96 件のうち 21 件が説明文なしで一覧に出ていた。その中には `/scalardb:*` の 11 件のうち 8 件、データベース移行の 4 件、`/infra:design` と `/infra:implement` が含まれていた。`tools/docs_consistency.test.py` は、モデルが見る部分にも 16,000 文字の上限を設けた。`docs/skill-authoring.md` に説明文の形を書いた。

## [0.52.0] - 2026-11-01

### Added
- **architect 側の Example Mapping。** `/architect:define-requirements` に Step 3b を追加した。product が扱っていない `FR-` ごと（High はすべて、Mid と Low は希望があれば）に、業務ルール（`RULE-`）と、ルールごとに正例と反例の具体例（`EX-`）を決め、product と同じ形で `reports/00_requirements/examples/example-map-{fr}.md` に書く。ID は 1 つのグラフで `max + 1` で発番する。これまで architect だけのプロジェクトでは、合意した例が 1 つもないまま Gherkin が作られ、シナリオは設計のマニフェストから推測されていた。`RULE-` と `EX-` は `NFR-` と同じく両方のマニフェストが使う。`design-aggregate`、`generate-test-specs`、`generate-acceptance-tests`、`export-backlog` は両方の場所のマップを読む。
- **`tools/lib/example_chain.py`** を追加した。すべての `RULE-` / `EX-` を、マップから追跡グラフ、Gherkin のタグ、受け入れテストの記録までたどる。不変条件はプロパティテストまでたどる。品質ゲートの単体テスト段階にテスト先行の記録があり、外側のループが実在するシナリオを指すことも確かめる。`define-requirements`、`/product:example-map`、`generate-test-specs`、`generate-acceptance-tests`、パイプラインの最後のメッセージが実行し、`verify-implementation` はそのエラーを `VER-4xx` の指摘にする（ゲートの記録の検査は、ゲートの結果を書いたあとに行う）。契約スイートは `tools/lib/example_chain.test.py`。ec-monolith の参照セットもこの検査を通る。成果物がない段階は合格扱いにせず、検査を飛ばす。例のマップがないままシナリオがある場合だけ、それ自体を警告する。参照セットの例のマップを ec-monolith のパイプライン実行のシナリオの横に置くと、8 つのルールと 20 の例がどのシナリオにも届いていないと報告する。
- **`generate-test-specs` の Gherkin Tags 節**で、結合キーごとにタグの形を 1 つに決めた（`@RULE-`、`@EX-`、`@example=<AGG>.<INV>.<kind>`）。`generate-acceptance-tests` は、どこも出力しない `@INV-` の形を挙げなくなった。
- **`/architect:pipeline` の After the Run 節。** 最後のメッセージで、例のマップの状態と、連鎖の次のコマンドを順に示す（design-implementation → generate-test-specs → generate-acceptance-tests → export-backlog / deliver-backlog → verify-implementation --gate）。

### Changed
- **生成コードとテスト先行。** `rules/tdd-workflow.md` §5 に、`generated/` に生成したコードはテスト先行ではないと書いた。`test_first` の記録は理由つきの `not-applicable` で、省略しない。代わりの証拠はミューテーションスコアで、実際のソースツリーへのテスト先行の経路は `implement-backlog` だけである。
- **ドキュメントを連鎖に合わせた。** README、getting-started、入力要件ガイド、コマンド一覧、成果物マップ、AGENTS.md の引き継ぎの表、`docs/design.md` §1.3 と §7 に、Step 3b、例のマップの 2 つ目の置き場所、連鎖検査、生成コードの例外を書いた。

## [0.51.2] - 2026-11-01

### Changed
- **`samples/` を整理した。** 新設の `samples/README.md` に、4 つのサンプルの用途、呼び出すスキル、実行と検証の
  方法、そして前提を書いた —— `ec-monolith` と `legacy-ui-shop` は欠陥を意図的に埋め込んだ fixture であり決して
  「整理」しない（`legacy-ui-shop` は `planted-defects.json` でファイルと行番号を固定している）、`expected-reports/`
  はコミットされたスキルの出力である、リファクタしてよいコードは `scalardb-transaction-tests` だけで、条件は
  `./gradlew integrationTest` が通り続けること。Gradle の 3 サンプルの `.gitignore` を同じ 2 行に揃えた。
- **`samples/scalardb-transaction-tests` の重複を除いた。** namespace とテーブル名は `OrderSchema` に 1 回だけ
  置く（2 つのサービスとテストバックエンドがそれぞれ定義し、バックエンドは 2 テーブルをリテラルで呼んでいた）。
  `Rows` にテーブルごとの `Get` / `Put` ビルダーと、5 つのシナリオスイートがそれぞれ再実装していた
  「1 トランザクションで読んでコミットする」読み取りを置いた。シナリオ本体は変えていない —— 前後とも 34 テスト。
  直前の行の繰り返しだったアサーションと `assertTrue(x == n)` を締め、Saga スイートの Javadoc は 3.19 の alpha
  ではなく ScalarDB Saga が 3.20.0 で GA であることを言うようにした。
- **`samples/ec-monolith/README.md` をコードと規則に合わせた。** `OrderService` は「500 行超」ではなく約 200 行、
  移行ターゲットは Microservice Transaction API を指す（アプリケーション主導の 2PC インターフェースは 3.19 で
  非推奨、3.20 の Core jar には無い。`rules/scalardb-2pc-patterns.md`）、コミット済みの `expected-reports/` への
  案内を加えた。

## [0.51.1] - 2026-11-01

### Fixed
- **ADR の index が ELI5 の検査に引っかからないようにした。** `reports/03_design/adr/index.md` は再生成する
  スキル名（`redesign`、`design-aggregate` など）を持つ標準の frontmatter で `decided_at` が無いため、既定モードの
  redesign 実行で hook が自分の index を拒否するところだった。`adr/` ディレクトリ配下はすべて対象外とした
  （ADR 本体と `eli5: false` に加えて）。
- **技術系スキルすべてが節を指示するようにした。** 技術リストの 14 スキル —— product の データモデル / ドメイン /
  SLA / NFR / アーキテクチャ、SQL 移行の 2 つ、DB 調査の 2 つ、`analyze-ui`、`design-graphql`、
  `design-state-machine`、`review-synthesizer`（固定の見出し順を ELI5 から始めた）、infra の 2 つ —— は
  `rules/output-conventions.md` も ELI5 の規則も引用しておらず、hook の無い Codex / Omnigent では誰も節を
  求めていなかった。各 Output 節の冒頭に参照を置いた。infra のスキルとテンプレートには、`docs/infra/` に書く
  単独実行には `options.eli5` も hook も無く、既定の `technical` でスキル自身が節を書くことを明記した。


### Added
- **技術レポートは ELI5 の節から始まる。** エンジニア向けのレポート —— 調査、分析、評価、設計、レビュー統合、検証、
  コスト見積、product パイプラインのデータモデル / ドメインマップ / SLA / NFR / アーキテクチャ、infra の設計と
  レビュー —— は `## ELI5` の節で始まるようにした。文書が決めたこと・見つけたことの日常的なたとえ 1 段落、
  「あなたにとっての意味」3〜5 点、「決めてもらうこと」（未決の `OQ-` / `ADR-` / 指摘 ID を列挙）の固定形で、
  その下の技術的な本文は変えない（次のスキルが読むため）。`work/pipeline-progress.json` の `options.eli5` で
  `technical`（既定、未設定時も）/ `all` / `off` を選び、`/architect:start` と `/product:start` が出力言語と
  一緒に尋ね、`init-output` が既定値を書く。どのスキルを技術系とみなすかは `tools/lib/report_audience.py` の
  1 つのリストで、規則（`rules/eli5-summary.md`）、frontmatter hook、ドキュメント整合テストが同じリストを読む。hook は節の
  無い技術レポートを拒否し（exit 2 で書き手が追加する）、ADR と `eli5: false` を宣言した文書は対象外。
  `tools/build-report.py` は各文書の節をエグゼクティブサマリの「やさしい説明（ELI5）の一覧」に集め、文書へ
  リンクする。infra のテンプレートは節の雛形（`design-doc.md`、`review-report.md`）または opt-out
  （`env-matrix.md`、`adr.md`）を持つ。

### Changed
- **Kubernetes/Terraform バンドルに確認事項を 3 件追加し、うち 2 件は新しい公式出典で裏付けた。**
  `foundation/helm.md` は、Helm 4 の `helm upgrade` に `--atomic` が無く、失敗時の rollback は
  `--rollback-on-failure`、置換による強制更新は `--force-replace`、`--wait` は strategy を取ることを記し、
  対象実装の Terraform helm provider の `atomic` / `force_update` / `wait` 属性が provider 3.x でどう対応するかを
  確認事項にした（出典: Helm 4.3.1 の `helm upgrade` reference）。`secrets/vault.md` の audit device の指針は
  Vault の Audit logging ページを出典に持ち（2 つ以上の device を推奨、有効な device のどれにも書き込めない要求は
  拒否される）、プラットフォームの device 数と blocked 時の運用を確認事項にした。`security/kyverno.md` は
  `stale_after` 当日に再検証し、従来型 ClusterPolicy の removal は v1.20（2026年11月見込み、最新 stable は
  1.19.2）のままで、`wgpolicyk8s` から `openreports.io` への移行に report の利用側が追従できるかを確認事項に
  追加。v1.20 のリリース後に再確認する（`stale_after: 2026-12-01`）。

## [0.50.1] - 2026-11-01

### Changed
- **GitLab CI/CD の指針: merge request pipeline を source project で絞る。** 同梱の Kubernetes/Terraform
  バンドルの `delivery/gitlab-cicd.md` を GitLab の ID token ドキュメントと照合し、1 点を追記した。trust policy で
  source code を持つ project を明示する場合は、既存の `project_id` / `namespace_id` の併用と
  `job_project_id` / `job_project_path` に加えて `source_project_id` / `source_project_path`（GitLab 19.5
  以降）を使う。週次更新が挙げた他の 4 文書 —— `architecture/design-build-checklist.md`、
  `delivery/docker-cosign.md`、`foundation/helm.md`（Helm 4.3.1 版の 5 ページと照合）、`secrets/vault.md` ——
  は再確認のみで日付以外は変更なし。`docker-cosign.md` の確認事項は最新 stable を Docker Engine 29.9.2・
  Cosign 3.1.4 に更新した。upstream の状態（`knowledge/okf-k8s-tf-upstream/`）は 2026-11-01（JST）の収集結果で、
  再検証待ちの文書はない。

## [0.50.0] - 2026-10-31

### Added
- **Saga 参加者の適性評価。** ScalarDB Saga の要件 —— ステップの冪等性、ステップごとの補償、最終的に必ず成功する
  補償 —— は、参加者を全部このプロジェクトが実装する前提で全ステップに課されていたが、外部 API に対しては
  先に確かめるべき事実である。`rules/scalardb-saga-patterns.md` § External Participants が評価を定義する:
  ステップ × 参加者ごとに 1 行、プロバイダーの冪等化の仕組み、重複リクエストへの応答、補償操作とその期限
  （Saga の最長所要時間と比較）、タイムアウト時の結果照会、TCC への分解可否、レート制限、根拠 URL を記録し、
  ギャップには処置を 1 つだけ付ける —— `idempotency_layer`（`X-Saga-Id` + `X-Saga-Step` をキーに業務トランザクション
  内で書くリクエスト台帳）、`query_before_retry`、`pivot_or_exclude`、`accept_risk`（ADR）。
  `/architect:define-requirements` が Saga 候補ごとに事実を収集し（手順 5a、判定木の基準 2a。`unknown` は
  連携担当者をオーナーとする `OQ-`）、`/architect:design-scalardb` が 6 項目になった Saga チェックリストの第 0 項として
  表を書き（テンプレート: `reference/saga-participant-readiness.md`）、`review-risk` と `review-scalardb` は
  未評価の外部参加者を Critical / blocker として扱い、`verify-implementation` は処置が約束した台帳と照会を検査し、
  `/product:design-architecture` は外部参加者が未評価の間は Adopt ではなく Conditional を返す。グリーンフィールド
  ワークフローのトランザクション設計に手順 5.3.0 とチェック項目 2 つを追加、`docs/ddd-coverage` に評価を記載。

## [0.49.0] - 2026-10-31

### Added
- **Microservice Transaction API の統合テスト。** `samples/scalardb-transaction-tests` を ScalarDB 3.20.0 に
  上げ、`MicroserviceTransactionIT` を追加。注文と在庫を 2 サービスとして `GlobalTransactionManager` /
  `BranchTransaction` で駆動し、API の持つ 2 つのバッキング —— 単一フェーズのマネージャー 1 つ（共有クラスタ）
  と、コーディネーター 1 つ + 参加者 2 つ（分離クラスタ。`TwoPhaseCommitFactory` に参加者 ID を 1 つずつ）——
  に対して**同一のコード**で各シナリオを実行する。1 回の `commit()` で両ブランチの書き込みが永続化される、
  ブランチの終了は何もコミットしない、参加者の `FAILURE` とロールバックで何も残らない、古い読みに基づく書き込みは
  `commit()` で `CommitConflictException` になる、2 回目の `end(SUCCESS)` は非チェックの `IllegalStateException`、
  を証明する。`MicroserviceTransactionCoreProbeIT` はエディションとバージョンの事実を記録する: Core の
  `TransactionFactory.getGlobalTransactionManager()` は `UnsupportedOperationException` を投げる（本番の配線は
  Cluster）、`join()` / `resume()` と `TwoPhaseCommitTransactionManager` インターフェイス全体が Core の jar に
  存在しない。計 34 テスト。

### Changed
- **アプリケーション駆動の 2PC インターフェイスは Core 3.20.0 に存在しない（非推奨どころではない）。**
  `scalardb:3.20.0` に対するサンプルのコンパイルは `TwoPhaseCommitTransactionManager` で失敗し、`TwoPhaseCommitIT`
  はともに削除した。`rules/scalardb-2pc-patterns.md` の方式表、`scalardb-edition-profiles.md` の「New in 3.20」と
  機能表、`interface-matrix.md`、`api-reference.md`、2PC コードパターンのヘッダー、`generate-scalardb-code` は
  「3.20 でもまだ出荷」ではなく「3.19 以前のみ」と述べるようにし、Microservice Transaction API の節は 3.20.0 で
  スイートが検証したことと検証できないこと（Transaction Coordinator ノードと gRPC 経路は Cluster が必要）を引用する。

## [0.48.0] - 2026-10-31

### Added
- **SQL 移行マニフェストに `native_jdbc` 経路を追加。** アプリケーションが ScalarDB Native JDBC を通して
  移行元データベースのネイティブ SQL のまま使い続ける文を、文章の注記ではなく経路として記録できるように
  した。`rules/sql-migration.md` §2〜§3 が定義: 変換器のステータスは問わない、DDL は不可、JPQL は可
  （ドライバーは ORM が話すベンダードライバーをラップする）、`target.native_jdbc` にエンジン・共有テーブルを
  使う全 ScalarDB アプリケーションと揃える分離レベル・対象の単一データベースを記録、`target.storage` は
  `jdbc` 必須、エディションの制約なし。`tools/lib/sql_migration_manifest.py` がこれらを検証し、ドライバーが
  `0AN01` で拒否する文の形（`INSERT ... SELECT`、upsert、他テーブルを読む `UPDATE` / `DELETE`、書き込みの
  `RETURNING`、`SELECT ... INTO`、`CREATE TABLE AS SELECT`、`CALL`、`TRUNCATE`）をマスク済みの棚卸し本文で
  拒否する。動的 SQL は他の自動経路と同じく利用者の確認が要る。
  `/architect:design-sql-migration --native-jdbc=<engine>` が target ブロックを記録し、検査を通る全文の既定
  経路にする。ステージ 5 と auto モードは拒否された形の戻し先を定める。`implement-sql-migration` は
  `native-jdbc.properties`（`jdbc:scalardb-native:<engine>:` のテンプレートと分離レベルの対応）と
  `NATIVE-JDBC.md`（ネイティブのまま残す文、`scalardb-native-tools setup --grant`、エンジン設定）を出力し、
  `scalardb-native-jdbc` とベンダードライバーを `work/version-decisions.json` 経由で固定し、`kept_native` を
  報告する。`verify-sql-migration` は、利用者がドライバーで得た証跡を出さない限り未証明として報告する。
  両スイートが対象（マニフェスト 64 チェック、生成器 19 テスト）。

## [0.47.1] - 2026-10-31

### Changed
- **OKF バンドルが ScalarDB 3.20 と ScalarDB Saga 3.20 GA を収録した。** サブモジュールを
  バンドル v1.3.0（`e374f05`: ScalarDB 3.20 が 206 概念、Saga 3.20 が 15 概念 —— 新しい `guides/` と
  CHANGELOG をリリースノートとして収録 ——、ScalarDL 3.14 が最新。計 2,370 概念 / 24 バージョン）へ
  進めた。0.47.0 で書いた「バンドル未収録」の注記はすべてバンドルの概念の引用に置き換えた:
  `rules/okf-knowledge-bundle.md` §2〜§4（サポート中のライン、Saga 3.20 のエントリポイント、3.20 の
  `two-phase-commit-transactions.md` が載せる 2PC 非推奨の告知）、`scalardb-edition-profiles`、
  `scalardb-saga-patterns`、`scalardb-2pc-patterns`、`scalardb-postgres-frontend-patterns`、
  `configuration-reference.md`、2PC コードパターンのヘッダー、`generate-scalardb-code`、README。
  バンドルの外に残るのは ScalarDB Native JDBC とスタンドアロンの PostgreSQL フロントエンド。Cluster の
  PostgreSQL ワイヤプロトコルと `scalar.db.postgres.*` キーはバンドルでは 3.20 のリリースノートにしか
  無く、ルールはそのように述べる。

## [0.47.0] - 2026-10-31

### Added
- **ScalarDB 3.20 のアクセスパスに対応する 2 つのルールを追加。**
  - `rules/scalardb-native-jdbc-patterns.md` は ScalarDB Native JDBC 3.20.0（Apache-2.0）のダイジェスト。
    既存の SQL アプリケーションが、ScalarDB も管理するテーブルに対してネイティブ SQL を使い続ける
    （接続あたり 1 データベース、ScalarDB への呼び出し無し）—— エンジン別 URL、`scalar.db.native_jdbc.*`
    プロパティ、同じテーブルを使う全 ScalarDB アプリケーションと揃えるべき分離レベル、`40001` の扱い、
    `0AN01` で拒否される文、`scalardb-native-tools` によるセットアップと権限。
  - `rules/scalardb-postgres-frontend-patterns.md` は ScalarDB Cluster 3.20 の PostgreSQL ワイヤプロトコルと
    Apache-2.0 のスタンドアロン版 `scalardb-postgres-frontend` のダイジェスト。2 つの配置形態、受理されるが
    強制されないもの（`UNIQUE`・`CHECK`・`REFERENCES`・`FOR UPDATE`）、拒否されるもの、トランザクションと
    DDL の注意点。
  - いずれも OKF バンドルに 3.20 の内容がまだ無いため、上流リポジトリを根拠にしている。
- **Microservice Transaction API のパターンを追加。** `rules/scalardb-2pc-patterns.md` に
  `GlobalTransactionManager` / `GlobalTransaction` / `BranchTransaction` の手順（begin → ID を渡す →
  `beginBranch` → CRUD → `end(SUCCESS|FAILURE)` → commit）、失敗時のルール、共有クラスタ / 分離クラスタの
  3 種類の properties を追加。新しいコードパターン
  `skills/common/references/code-patterns/cluster-crud-microservice-tx.md` と `api-reference.md` の
  API 節がコード生成へ運ぶ。`interface-matrix.md` に SQL アクセスパス表（ScalarDB SQL / PostgreSQL
  ワイヤプロトコル / Native JDBC）、`configuration-reference.md` に Transaction Coordinator・参加ノード・
  クライアント・`scalar.db.postgres.*` のキーを追加。

### Changed
- **アプリケーション駆動の 2PC インターフェイスは非推奨であり、ツールキットもそう述べる。** ドキュメント
  サイトは ScalarDB 3.19 で非推奨、将来削除と明記し、3.20 は `join()` / `resume()`、SQL の `JOIN` /
  `SUSPEND` / `RESUME` 文、GraphQL の `@twoPhaseCommit` を削除した。`rules/scalardb-2pc-patterns.md` の
  4 方式の順位付け、`design-scalardb`・`review-scalardb`・`design-microservices`・
  `select-scalardb-edition`・`define-requirements`・`generate-scalardb-code`・`scalardb:config`・
  `scalardb:migrate` の判断基準、2PC コードパターン 3 件のヘッダー、`api-error-standard.md`、
  グリーンフィールドのワークフロー、開発ガイドは、サービス跨ぎトランザクションの 1 フェーズ
  インターフェイスとして Microservice Transaction API を名指しし（分離クラスタでは Transaction
  Coordinator が裏で 2PC を駆動し、アプリケーションコードは同一）、2PC インターフェイスは ADR に記録する
  逸脱として扱う。「3.19 では非推奨ではない」という以前の記述（バンドルのスナップショットでは正しかった）は、
  `rules/okf-knowledge-bundle.md` の遅延の注記に置き換えた。
- **ScalarDB Saga は GA になった。** `rules/scalardb-saga-patterns.md` を 3.20.0（2026-10-29）向けに
  書き直した: Consensus Commit が必須（Cluster クライアント側のマネージャーは拒否される）、
  `one_phase_commit.enabled` の性能オプションを 1 フェーズのアプリケーションインターフェイスと区別、
  組み込みエンジンとサーバーイメージは Java 25、3.20 のキー名（`recovery.staleness_threshold_millis`、
  `recovery.escalation_grace_period_seconds`、流入制御、`sync.max_wait_millis`、
  `scalar.db.saga.store.*`）、REST の面、Saga ID の冪等性、`DB-SAGA-` コード、`--validate-config`。
  `rules/okf-knowledge-bundle.md` と product の技術適合ルールの alpha の注意書きは削除。
  `/product:design-architecture` のカタログ行は評価する 5 製品に ScalarDB Saga を含める。
- **エディションプロファイルが 3.20 を知る。** `rules/scalardb-edition-profiles.md` に「New in 3.20」表、
  エディションの外にある Apache-2.0 製品、PostgreSQL ワイヤプロトコルの行（Enterprise。ティアは上流に
  記載無し）、3.20 のバージョン行、3.16 の保守終了 2026-11-26 を追加。選択基準は SQL ツールをワイヤ
  プロトコルへ、既存 SQL アプリケーションを Native JDBC へ導く。`scalardb-config-validation.md` に
  Coordinator のキーの組、PostgreSQL のキー、Saga ストア要件、Native JDBC の分離レベルの一致を追加。

## [0.46.3] - 2026-10-31

### Changed
- **ScalarDB SQL の文法の所有者を 1 つにした。**
  - `skills/common/references/sql-reference.md` が言語の事実を持ち、vendored の
    `skills/common/sql-migration/references/scalardb-grammar.md` は変換ルール —— 自動書き換え、
    ソース型のマッピング、キー分割、変換不能、finding code —— だけを持つ。
  - vendored 側にあった文法の再掲（文法が狭い理由の箇条、11 型のリスト、アクセスパス表）はポインタにした。
    vendored 側だけが述べていた事実 —— select list は列と 5 つの集約のみ、`WHERE` の右辺はリテラル、
    JOIN 時の `WHERE` / `ORDER BY` は FROM 側の列のみ、`GROUP BY` / `HAVING` の規則、
    `UPDATE ... SET` はリテラルのみ、`OFFSET` 無し —— はバンドルの 3.19 文法で確認して
    `sql-reference.md` に移した（SQL Limitations は 15 → 19 項目）。
  - 上流との差分は `PROVENANCE.md` に再インポート時の規則とともに記録した。`architecture.md` と
    `/architect:design-sql-migration` は各ファイルの役割を言い直した。

## [0.46.2] - 2026-10-31

### Changed
- **ScalarDB の各トピックの所有者を 1 つにした。rule が判断を、reference が事実を持つ。**
  - rule と reference の 3 組が同じことを二度述べていた。
  - `rules/scalardb-exception-handling.md` は、トランザクションのコードが守るべきこと（catch の順序、
    結果不明の場合を除く rollback、リトライの分類、JDBC エラーコードの規則、3.19 の recovery と
    pause の規則）を残し、完全な catch ブロックのパターンは
    `skills/common/references/exception-hierarchy.md` に渡した。reference には `SqlSession` のパターンを加えた。
  - `rules/scalardb-config-validation.md` は、properties ファイルが満たすべき検査 —— バックエンドの
    必須キー集合、値の閉集合、cluster モードの prefix と API 別のキー、クロスパーティションスキャン、
    group commit と 2PC の非互換 —— になり、プロパティとその既定値はすべて
    `configuration-reference.md` が持つ。reference には 3.19 のプロパティ、`group_commit`、
    `write_set_logging` を加えた。
  - `rules/scalardb-schema-design.md` は、キー・インデックス・イベントストアの判断を残し、
    データ型、必須フィールド、予約語、coordinator のコマンドは `schema-format.md` に渡した。
    reference にあった設計指針の節（rule と同文）は削除した。
  - どのファイルも冒頭で相手の役割を述べる。`/scalardb:config` と `docs/scalardb-development`（en/ja）は、
    それぞれが何のためのものかを言い直した。

## [0.46.1] - 2026-10-31

### Changed
- **`/architect:design-aggregate` を 500 行の上限内に収め（579 → 318 行）、上限の例外を無くした。**
  - Stage 6 と auto モード step 5 だけが使う 3 つの「形」—— `tools/lib/aggregate_manifest.py` が
    強制するフィールド契約つきの集約 manifest、契約と `.md` 投影の frontmatter つきの Domain Event
    Catalog、集約ごとの文書テンプレート —— を `skills/design-aggregate/reference/` に移し、
    該当ステップがそのファイル名を挙げる。
  - 本文には、reference に隠してはならないものを残した。6 つのステージ、7 つの well-formedness
    チェック、そして validator では判定できない判断ルール（consumer は非同期の購読者である、
    orphan event は落とさず列挙する、idempotency key は event type ごとに一意で、その値はカタログの
    もの、dedup 規則は `design-api` のもの）である。
  - `tools/docs_consistency.test.py` から名前指定の例外を外し、`docs/skill-authoring.md` に
    この分割を従うべきパターンとして記した。

## [0.46.0] - 2026-10-31

### Changed
- **入口文書を `AGENTS.md` の 1 本にした。**
  - Claude Code は v2.1.277 から `AGENTS.md` を自力で読む。手作業で同期していた 3 本の入口文書
    —— `CLAUDE.md`（42 KB）、`AGENTS.md`（18 KB）、`OMNIGENT.md`（21 KB、後 2 者は約 6 割が重複）——
    を、ランタイムに依存しない 1 本の `AGENTS.md`（31 KB）にまとめた。
  - ランタイム固有の記述は § Runtimes に集めた。Claude Code / Codex / Omnigent がこのファイルを
    どう読むか、コマンドからファイルへの解決、そしてスキル本文の語彙（`Read` / `Write` /
    `AskUserQuestion` / `Agent(...)` / `Skill` / `model:` / 報告用 hook）を各ランタイムの手段に
    読み替える表の 3 つである。
  - `CLAUDE.md` は `@AGENTS.md` だけを中身とするスタブにした。これにより Claude Code のどの版でも、
    **Project instructions** のどの設定でも、ファイルは 1 回だけ読まれる。`OMNIGENT.md` は削除し、
    参照していた `tools/omnigent/README.md` と `rules/open-questions.md` §8 は `AGENTS.md` を指す。
- **Codex の指示ファイル上限を契約にした。** Codex は `AGENTS.md` を `project_doc_max_bytes`
  （既定 32 KiB）までしか読まず、超えた部分は警告なしに切り捨てる。統合後のファイルはこれを下回り、
  超えると `tools/docs_consistency.test.py` が失敗する。上限の引き上げ方は `docs/codex-usage`（en/ja）に書いた。
- 全スキルのモデル tier を手書きした表を `AGENTS.md` から外した。tier は 2 つの依存マニフェストと
  各 SKILL.md の `model` が持つデータであり、テストは表の再掲ではなく、入口文書がその出典を
  名指ししていることを確かめる（この表は 0.28.0 でも乖離していた）。
- rule を言い直していた定型文を、rule へのポインタに置き換えた。architect 27 スキルの出力言語の
  一文（`@rules/output-conventions.md`）と、`/scalardb:*` 9 スキルの knowledge grounding の段落
  （`@rules/okf-knowledge-bundle.md`）である。`@` パスを使いながら `Shared files:` のアンカーが
  無かった 12 スキルにアンカーを加えた。`investigate-db-design` は Codex を名指ししなくなった。

### Added
- `docs/skill-authoring.md`（英語のみ）を追加した。`AGENTS.md` が短く述べるスキルの規則の裏にある
  計測値と経緯 —— `allowed-tools`・`model`・`effort` が効く場所、`name` フィールドの別名登録、
  116 スキルで何もしていなかった `user_invocable` キー、`claim.sh` が防ぐ hook の 4 重実行 —— を収める。
- `tools/docs_consistency.test.py` に検査を追加した。`CLAUDE.md` の中身が `@AGENTS.md` の import
  だけであること、`AGENTS.md` が何も import せず 32 KiB に収まり両マニフェストを名指しすること、
  追跡ファイルが廃止した Omnigent の入口文書を指していないこと。

## [0.45.1] - 2026-10-30

### Fixed
- **`/architect:explain` が、パターンを扱っていない文書を典拠に挙げていた。**
  - `OrderService` を解説した際に、`skills/explain/reference/pattern-catalog.md` の典拠のうち 9 件が、
    そのパターンに一度も触れない文書を指していると分かった。ファイル自体は実在したため検出されず、
    一般的な知識をこのツールキットの rule として示すおそれがあった。
  - Layered と DTO の対応づけは `design-implementation`（DTO は `api-contract-fidelity` も）、
    API Gateway は `design-api`、TAM / SAM / SOM は `research-landscape` を典拠にした。
    Repository と God service からは、触れていない文書を外した。
  - Transaction Script と貧血ドメインモデルは、このツールキットに定義する rule が無い。
    典拠を `—` とし、代わりにプロジェクトのどの出力に記録されるかを示す。
  - Strangler Fig は、挙動を固定する典拠と、段階の計画だけを立てる典拠を書き分けた。

### Added
- `skills/explain/pattern-catalog.test.py` を追加した。カタログの各行が挙げる典拠に、そのパターンの語が
  実際に出てくることと、すべての行に期待値があることを確かめる。旧い行に戻すと失敗する。

## [0.45.0] - 2026-10-30

### Added
- **`/architect:explain` を追加した。パイプラインが生成したものを解説し、その下にある考え方を教える。**
  - 対象は architect と product のレポート、生成コード、UI モック、フロントエンド、プロジェクト自身のソース。読み取り専用。
  - まず概要を示す。成果物が何か、product → architect → codegen の流れのどこに位置するか、部品のつながり、
    代表的な処理の流れ、ADR やレポートから引用した設計判断の根拠。設計とコードの食い違いは事実として示し、
    レビューの判定はしない。
  - 求めに応じて深掘りする。用語（プロジェクトでの意味と一般的な意味）、関数のウォークスルー
    （入出力・副作用・例外・トランザクション境界・実現している設計要素）、アーキテクチャパターン・実装パターン・
    product のフレームワーク。
  - すべての記述に「事実」「概念」「推測」のいずれかのラベルを付け、`path:line` で引用する。
    パターンの名前は `skills/explain/reference/pattern-catalog.md` の検出シグナルがあるときだけ出し、
    そのパターンを定めるリポジトリの rule に沿って説明する。
  - `--level` は、依頼文に手がかりがあればそこから判断する（「DDD は初めて」→ `beginner`）。
    `--save` で解説を `reports/explanations/` に保存する。ユーザーに質問できない場面では、明記した既定値で動く。
  - コマンド数は 116 → 117。
- 評価ケース `evals/triggers/explain` を追加した（3/3。`architect-start` も 3/3 のまま）。

### Documentation
- `docs/getting-started`（英語版・日本語版）に、`/architect:start` のセッションがどう進むかを書いた。
  多くのフェーズはバックグラウンドで動き、セッションは自動で再開する。あるフェーズの質問は、
  それに依存するフェーズが始まる前に聞く。`build-report` の警告が何を意味するかも示した。
  `docs/analysis-mechanism_ja.md` は、エグゼクティブサマリーが読む契約として `review-synthesis.json` を挙げる。

### Note
- スキルの description の合計は、一覧の上限 24,000 文字のうち 23,996 文字になった。
  次にスキルを追加するときは、ほかの description を削って余地を作る必要がある。

## [0.44.4] - 2026-10-09

どちらの修正も、`samples/ec-monolith` に対する `/architect:start` の対話実行（Claude Code v2.1.295）で見つかった。
この実行では 23 フェーズが完了し、サブエージェントはすべてマニフェストどおりのモデルで動き、`unasked` の質問は残らなかった。

### Fixed
- **レポートのエグゼクティブサマリーが、壊れたまま終了コード 0 で作られることがあった。**
  - 最初のレポートでは、観点別スコアの欄に Python の辞書が出て、件数の一部が `?` になり、
    記録が 52 件あるのに未決事項が 0 件と表示された。
  - `tools/build-report.py` は `review-synthesis.json` と未決事項ストアを名前で読むが、
    書く側のスキルにその名前が示されていなかった。
  - `review-synthesizer` は、読まれるキーを契約として明記した（`generated_at`、数値の `perspective_scores`、
    `gate_evaluation`、件数の内訳）。`init-output` と `rules/open-questions.md` は、ストアの見出し行をそのまま示す。
  - ビルダーは、見出しが `OQ-###` のストアも読む。スコアがオブジェクトならその数値を表示し、
    誰も付けなかった重大度は 0 と数える。足りないキーは警告として出し、`/architect:report` がそれを伝える。
  - 0.44.0 の全体実行でも同じ不具合の一部が起きていたが、見落とされていた。
- **`/architect:start` と `/product:start --auto` は、対話セッションでは守れない「フォアグラウンドで動かす」を指示していた。**
  v2.1.295 では、対話の主セッションの Agent ツールに `run_in_background` の引数が無く、
  この実行の 21 回のフェーズ呼び出しはすべてバックグラウンドで起動された。
  両スキルは、その場合の手順を示すようになった。ターンを終える、完了通知が届くまでフェーズの結果を語らない、
  通知が届いたら促されずに続ける。
- **`/architect:start` は、依存する質問に答えが出る前に次のフェーズを起動することがあった。**
  この実行では 3 回、依存するフェーズが先に起動され、回答があとからその出力に書き足された。
  順序を明記した。尋ねる、回答を書き込む、そのあとで依存するフェーズを起動する。
  レビューの質問は `review-synthesizer` の前に片づける。回答の反映は Edit ツールで行い、出力フックの検査を通す。

## [0.44.3] - 2026-10-09

### Added
- **入門ガイドに「スクリプトや CI からパイプラインを実行する」を追加した。** 非対話の実行で何が違うかは、
  これまでどこにも書かれていなかった。英語版と日本語版の両方に足している。
  - フェーズは利用者に質問できない。聞けなかった項目は `unasked` として記録され、あとで `/architect:start` が尋ねる。
  - 許可は、実行する側が与える。
  - 費用の上限を付けると、終盤のフェーズが簡略化されることがある。どのフェーズかは、実行結果に示される。
  - 品質ゲートの不合格は、エラーではなく結果である。

### Fixed
- **仕組みの解説が、以前のパイプラインのままになっていた。** `docs/analysis-mechanism_ja.md` を現状に合わせた。
  - レビューの視点を 5 つと書いていたが、実際は 6 つである（表に API セキュリティのレビューがなかった）。
  - フックがすべての書き込みを検証すると書いていたが、フロントマターの検証は、パイプラインのプロジェクトの
    `reports/` だけが対象である。
  - モデル階層の説明に、設計フェーズが入っていなかった。
  - 並列レビューが実際にどう実行されるかを追記した。各フェーズは、マニフェストのモデルを指定した
    サブエージェントとして、3 つずつ、フォアグラウンドで動く。

## [0.44.2] - 2026-10-09

### Changed
- **GitLab CI/CD の設計指針: 信頼ポリシーは、パスだけに頼らない。**
  - 同梱の Kubernetes/Terraform バンドルの `delivery/gitlab-cicd.md` を、GitLab の ID トークンの公式ドキュメントと
    照合し、2 点を追記した。
  - パス系のクレーム（`sub`・`project_path`）には、クラウド側が対応していれば `project_id` と `namespace_id` を
    併用する。ID は、グループやプロジェクトの改名の影響を受けないためである。
  - マージリクエストのパイプラインでは、`project_id`・`project_path`・`ref` はソース側のプロジェクトの値になる。
    ジョブを実行するプロジェクトは、`job_project_id`・`job_project_path`（GitLab 18.4 以降）で識別する。
  - `foundation/helm.md` は、Using Helm の Helm 4.3.0 版と照合し、変更なしとした。再検証待ちの文書は 0 件である。
- **費用が足りなくなったパイプラインは、何を省いたかを報告する。**
  - 費用の上限つきで実行した場合、オーケストレーターは、レポートを書かずに止まるかわりに、安い方法で最後まで
    走ってよい。たとえばレビューのフェーズが、独立したレビュアーを起動せず、観点を自分で採点する。
  - `/architect:pipeline` に、そのときの決まりを明記した。対象のフェーズを `work/pipeline-progress.json` の
    `warnings` と最終報告に書き、本来の方法でやり直すコマンドを添える。
  - フェーズ、宣言された出力、検証スクリプトは、費用を理由に省かない。

### Verified
- **0.44.0 を、最初から最後まで通して実行した。**
  - `samples/ec-monolith` に対する `/architect:pipeline` を、非対話で 1 回実行した。
  - 23 フェーズすべてが、割り当てどおりのモデルで動いた。バックグラウンドに回った呼び出しはなかった。
  - 並列グループは 3 フェーズ以下で、同時実行数の上限による拒否はなかった。
  - `reports/review/quality-review.md` は、それを作るフェーズ自身が書いた。

## [0.44.1] - 2026-10-09

### Fixed
- **Oracle AQ のガイドが、スキルが禁じているトリガーの分割を見本にしていた。**
  - AQ の移行スキルと、それを読み込むプロンプトは、元のトリガー 1 つを、同じイベントの置き換えトリガー 1 つに
    すると定めている。
  - 同じサブエージェントが読む参照ガイドは、`UPDATE OF job_id, department_id` を列ごとの 2 つのトリガーに
    変換し、分割を検討するよう書いていた。
  - 見本を、元と同じイベントのトリガー 1 つに改めた。エンキュー用のプロシージャを 1 回だけ呼び、各列の変更前と
    変更後の値を渡す。
- **0.43.3 で書き足した理由のうち 3 件が、根拠の資料より踏み込んだ内容になっていた。** 指示は変えていない。
  理由を説明する文だけを直した。
  - ScalarDB SQL は複雑な結合を実行できない、と書いていた。実際には、結合はパーティション単位で実行される。
    備えていないのは、サブクエリとウィンドウ関数である。
  - ロールバックした処理不能なメッセージは何度も再配信される、と書いていた。実際には、`max_retries` を
    使い切るまで再配信され、その後は例外キューに移る。
  - AQ のトリガーを分割しない理由として書いた文は推論だったので、削除した。

## [0.44.0] - 2026-10-09

### Added
- **9 つのコマンドが、自分のスクリプトを許可の確認なしで実行する。**
  - 対象は、状態表示（`report-status`・`product:report-status`・`report-backlog-status`・`report-token-cost`）、
    レポート生成（`report`・`product:report`）、`update-knowledge`、`infra:start`、`investigate-db-design` である。
  - それぞれ、そのスキルが実行する同梱スクリプト 1 本だけを `allowed-tools` に宣言した。それより広い指定は
    していない。`investigate-db-design` は調査スクリプトの `design` サブコマンドだけを許可し、`live` は許可しない。
  - Claude Code v2.1.294 で測定した。利用者がコマンドを入力したときには効く。モデルがスキルを呼び出したときには
    確実には効かないため、スクリプトからパイプラインを実行する場合の許可は、これまでどおり実行する側が与える。
  - データベースへの接続、コード生成、ネットワークからの取得を伴うスキルは、これまでどおり確認を求める。

### Changed
- **Oracle AQ の移行スキルが 500 行未満になった。**
  - Java のクラスのひな形 3 つと、レポートに載せる使い方の文章を、参照ファイルに移した。サブエージェント用の
    プロンプトが、読むファイルとしてそれらを挙げる。
  - `ExceptionClassifier` のコードは、本体が例外処理の参照ファイルと同じものを重複して持っていたので、
    参照ファイルだけに残した。例外処理の規則は、すべて本体に残している。
  - 0.43.3 で分割したルーター 3 つとあわせ、上限を超えるスキルは `design-aggregate` だけになった。これは意図して
    1 ファイルのままにしている。

## [0.43.3] - 2026-10-09

### Fixed
- **並列の 6 レビューが、Claude Code の同時実行数を超えるサブエージェントを要求していた。**
  - Claude Code が同時に動かすサブエージェントは 20 個までで、フェーズが起動するものも数に入る。レビュー
    6 フェーズはそれぞれ 3〜4 個のレビュアーを起動するので、合計は 27 個になる。
  - 7 件の起動が拒否され、4 つのレビューが、一部の観点を独立した採点ではなく自分で行っていた。
  - `/architect:pipeline`・`/architect:start`・`/product:start` は、並列グループを 3 フェーズずつ起動する。
    それでも起動を拒否されたフェーズは、その部分を自分で行い、その旨を出力に書く。
  - レビュー群の所要時間は長くなる。
- **レポートの品質レビューを、それを作るフェーズ自身が書けなかった。**
  - Claude Code は、名前が `report`・`summary`・`findings` で始まる Markdown ファイルを、サブエージェントが
    書き込むことを拒否する。パイプラインのフェーズは、すべてサブエージェントである。
  - `review-report` の出力は `reports/review/report-quality-review.md` だったため、毎回オーケストレーターが、
    返ってきた本文から保存していた。

### Changed
- **`review-report` の出力は `reports/review/quality-review.md` になった。** 統合レポートは、旧名
  `report-quality-review.md` のファイルを持つプロジェクトも、これまでどおり描画する。
- **移行スキルの指示は、大文字の強調ではなく理由を述べる。** 「You MUST follow these steps exactly in order.
  Do NOT skip any step.」のような約 70 行を、理由を添えた平叙文に改めた（各ステップは、後のステップが読む
  ものを作る）。指示そのものは 1 つも削っていない。
- **移行ルーター 3 つが 500 行未満になった。** `migrate-oracle`・`migrate-mysql`・`migrate-postgresql` は、
  `databases.env` のひな形と最終サマリーの形式を参照ファイルに移し、それを使うステップが読む。手順・質問・
  停止条件は、すべて本体に残している。

### Verified
- **0.43.2 の修正を、実物のレビュー群で確認した。** フェーズもそのレビュアーも、バックグラウンドに回らなかった。
  出力を書く前に戻ったフェーズはなく、オーケストレーターによる再開もなかった。

## [0.43.2] - 2026-10-09

### Fixed
- **スクリプトや CI からパイプラインを実行すると、フェーズが失われることがあった。** 実物の
  `/architect:pipeline` を `samples/ec-monolith` に対して `claude -p` で最後まで走らせて見つかった。
  0.43.0 以降、各フェーズはサブエージェントとして動く。非対話の実行では、次の 2 つが起きていた。
  - 同時に起動したフェーズがバックグラウンドに回される。発話の終了から 10 分たっても動いている
    バックグラウンドのサブエージェントは止められるため、`design-api` が途中で打ち切られた。
  - 1 段下でも同じことが起きる。レビュー 6 フェーズのうち 4 つが、自分の下位エージェントを
    バックグラウンドで起動し、待たずに終了して、何も書かずに戻った。オーケストレーターが再開させていた。
  - `/architect:pipeline`・`/architect:start`・`/product:start` は、フェーズの呼び出しすべてに
    `run_in_background: false` を付ける。フェーズにも、自分の下位エージェントを同じように扱い、
    戻るまで終了しないよう指示する。
  - 対話セッションには影響がなかった。

### Changed
- **スキルは、サブエージェントのツールを `Agent` と書く。** Claude Code は v2.1.63 で `Task` を `Agent` に
  改名し、旧名は別名として残しているだけである。26 のスキル、共通パターン集、Codex と omnigent の
  入口文書を現在の名前にそろえ、旧名はテストで拒否する。挙動は変わらない。
- **このリポジトリの開発で読み込まれるコンテキストが、3 分の 1 になった。**
  - `CLAUDE.md` は「ルールは必要なときに読む」と書きながら、本文で 8 ファイルを `@` でインポートしていた。
    1 セッションあたり約 120 KB だったものが、約 39 KB になった。
  - インポートはただのパス表記に直し、スイートごとの表は `docs/test-suites.md` に移した。
  - 新しいテストスイートは、その表に行を足す。表に載っていないスイートがあるとテストが落ちる。
  - 影響するのはコントリビューターで、プラグインの利用者ではない。

### Verified
- **0.43.0 のモデル割り当てを、通しの実行で確認した。**
  - 24 フェーズすべてが、マニフェストの割り当てどおりのモデルで動いた（`report` は haiku、判断を伴う
    フェーズは opus、それ以外は sonnet）。セッション自体は sonnet で実行した。
  - レビューフェーズの下位エージェントは、親と同じ階層で動いた。
  - フックは、1 回のツール呼び出しにつき 1 回だけ報告した。

## [0.43.1] - 2026-10-08

### Fixed
- **データベースを ScalarDB に移す依頼が、約半分の確率で `/architect:start` に届いていた。** 挙動の評価で
  見つかった。「Oracle と MySQL のレガシーシステムを ScalarDB に移したい」という依頼に対し、およそ半分の実行で
  汎用のオーケストレーターが選ばれていた。どちらの説明文も「レガシー」に当てはまっていたためである。
  - `start` の説明文に対象を明記し、データベースの移行は `migrate-database` を使うと書いた。
  - `migrate-database` の説明文は、既存データベースの移行であることを先頭に出した。
  - 修正後は 18 回中 18 回、正しいスキルに届く。

### Added
- **全プラグインに評価ケースを用意し、インストール時と同じ形のプラグインに対して実行する。**
  - `claude plugin eval` は、マーケットプレイスの項目だけで定義されたプラグインを読み込めない。このリポジトリを
    指定すると、プレフィックスが違い product と infra のスキルを含まないプラグインが 1 つ読み込まれる。
    インストール済みのプラグインを指定すると、何も読み込まれない。
  - `tools/eval-plugin.sh <architect|scalardb|product|infra>` は、Claude Code がインストール時に組み立てるのと
    同じ形にプラグインを用意し、そのケースを実行する。スキルは `<プラグイン>:<スキル>` の名前で呼ばれる。
  - 既存の 4 ケースに `product-start` と `infra-start` を加えた。
- **README に、スキルを多数インストールしている場合の対処を書いた。**
  - 約 300 のスキルがある環境で `/skill-doctor` を実行したところ、このツールキットの一覧対象 95 スキルのうち
    54 が名前だけの表示になり、説明文が一覧の予算から落とされていた。
  - 0.43.0 の説明文短縮で、ツールキット単体では予算に収まる。他のプラグインと合わせた場合は収まらない。
  - README に、確認方法と予算の引き上げ方を書いた。

## [0.43.0] - 2026-10-08

現行の Claude Code ドキュメント（v2.1.293〜294）に照らしてリポジトリを点検し、見つかった問題を直した。
挙動が変わる項目が複数あるので、更新前に **Changed** を読むこと。

### Fixed
- **フックが、有効なプラグインの数だけ実行されていた。** 4 つのプラグインは同じソースディレクトリを共有しており、
  Claude Code は `hooks/hooks.json` を 4 回登録していた。ファイルを 1 つ書くと検証が 4 回走り、同じエラーが
  4 件モデルに返っていた。
  - ツール呼び出しの id をキーにした目印で、1 つのコピーだけが処理するようにした（`hooks/claim.sh`）。
  - id がない場合や目印を書けない場合は、従来どおりすべてのコピーが動く。
- **スキルに割り当てたモデルで、実際に動くようにした。** 実測したところ、スキルごとの `model` が効くのは
  利用者がそのスキルのコマンドを入力したときだけだった。オーケストレーターが動かすフェーズは
  オーケストレーターの sonnet で、サブエージェントは利用者の既定モデルで動いていた。
  - スキルが明示するサブエージェント呼び出し（15 スキル 54 箇所）すべてに `model` を書いた。
  - `/architect:pipeline` は、全フェーズをマニフェストのモデルを付けたサブエージェントとして実行する。
  - `/architect:start` と `/product:start` は `model: inherit` を宣言する（**Changed** を参照）。
- **スキルの説明文が一覧から落とされていた。** 116 件の説明文は合計 45,384 字で、一覧の予算（コンテキスト
  ウィンドウの 1%）を超えていた。合計 23,573 字（最長 298 字）に縮め、呼び出し書式は `argument-hint` と
  本文の `**Usage:**` 行に移した。
- **`user_invocable: true` は Claude Code が読まないキーだった**（正しいキーは `user-invocable` で、
  無効化にだけ使う）。全スキルから削除した。
- **スキル本文の `@rules/…` はインポートではない。** これを引用するスキルの冒頭に、パスは作業中の
  プロジェクトではなく `${CLAUDE_PLUGIN_ROOT}` からの相対であると明記した。
- **フックのマッチャーが、存在しなくなったツール名を指していた**（`MultiEdit`、`Task`）。`Write`、`Edit`、
  `Agent` に改めた。

### Changed
- **`/architect:pipeline` は利用者に質問しなくなった。** サブエージェント内のフェーズは質問できない。
  尋ねるはずだった内容は、提示するはずだった選択肢とともに `work/context.md` § Open Questions に
  `unasked` として記録される。途中で止まって尋ねる実行には `/architect:start` を使う。
- **`/architect:start` と `/product:start` は、sonnet ではなくセッションのモデルで動く。**
  - 対話するフェーズはインラインで、セッションのモデルで動く。セッションのモデルが opus より小さい場合、
    オーケストレーターは `/model opus` を勧める。
  - `/architect:start` は、それ以外のフェーズをマニフェストのモデルのサブエージェントに出し、そのフェーズが
    尋ねられなかった内容を利用者に尋ねる。`/product:start --auto` は全フェーズを同じように実行する。
  - sonnet や haiku のセッションでも、opus 指定のフェーズは opus で動くようになる。費用はこれまでより上がる。
- **frontmatter の検証は、パイプラインのプロジェクト内でだけ動く。** 書き込まれたファイルから上にたどって
  `work/pipeline-progress.json` があるプロジェクトが対象である。
  - プラグインは利用者単位で有効になるため、`reports/` ディレクトリを持つ無関係なリポジトリでも、そこに
    Markdown を書くたびにエラーが返っていた。
  - Mermaid の検証は、これまでどおりすべての Markdown を対象にする。両スクリプトとも、コマンドラインで
    指定されたファイルは場所を問わず検証する。
- **`investigate-db-design`、`investigate-db-live`、`revise-knowledge` は `/architect:<名前>` でだけ起動する。**
  この 3 つは frontmatter に `name` を持っていた。プラグインのスキルでは、`name` を書くとプレフィックスなしの
  コマンドも登録される。8 つの名前がプラグイン間で重複していて全スキルには付けられないため、どのスキルにも
  付けないことにした。
- **トークン記録フックは、ツール呼び出しの後にバックグラウンドで動く。** frontmatter の検証は、`reports/`
  配下のファイルに対してだけ起動する。

### Added
- **CI が Claude Code 自身で検証する。** バージョンを固定した `claude plugin validate --strict` を、
  マニフェストと `skills/` に対して実行する。
- **挙動の評価**（`evals/`、`claude plugin eval`）。利用者の言葉で書いた依頼が、正しいエントリーポイントに
  届くかを確かめる。認証が必要で実行ごとに費用がかかるため、CI では走らせず、必要なときに実行する。
- **契約テスト 4 件。** `hooks/hooks.test.py`、`skills/common/subagent-model.test.py`、`evals/evals.test.py`、
  および `tools/docs_consistency.test.py` の frontmatter の節（Claude Code が読むキーだけであること、
  説明文の長さと一覧の合計、`name` を書かないこと）。

## [0.42.1] - 2026-09-28

### Fixed
- **応答しなくなった出典ページを見逃さないようにした。** k8s-tf の upstream 収集処理は、取得できないページについて前回の
  記録を保ち続けるだけだった。そのため、削除されたページ（HTTP 404）を引用する文書が、再確認待ちに載らなかった。
  - 今後は state に `failing_since` と `last_error` を記録する。
  - 1 週間以上（週次実行で 2 回続けて）失敗しているページは、それを引用する文書を再確認待ちに載せる。ページが
    再び応答するか、出典を差し替えるまで一覧に残る。
  - 新しく引用したページが一度も応答しない場合も、記録から消さずに残す。
  - レポートには、各ページがいつから失敗しているかを示す。

### Changed
- **週次の k8s-tf 更新で、参考用のリリース情報だけの変化では PR を作らないようにした。**
  - リリース情報 29 件のうち 16 件は、バンドルが記載するバージョンを持たず、レポートのリリース表を埋めるだけの参考情報である。
  - これまでは、ここに新リリースが出るだけで state が「変化」したとみなされ、ほぼ毎週 PR が作られていた（2026-09-28 までの
    1 週間でも 3 件）。レビューする人がやることは何もなかった。
  - 今後はそうした週を変化なしとして扱い、参考用の行は、次に意味のある変化があったときにまとめて更新する。
  - 次の変化は、引き続き変化として扱う。
    - リリース情報の追加や削除
    - 記載バージョンを持つリリース情報の変化
    - ページの取得失敗の始まり
- **`/infra:*` スキルが bundle の鮮度リストを扱うようにした。**
  - 週次の更新は再確認待ちの文書を算出していたが、`/infra:start` は `stale_after` しか確認していなかった。そのため、
    design や review が、再確認待ちの文書をその旨を示さずに引用し得た。
  - `tools/update-okf-bundle.sh status --bundle=k8s-tf` は、鮮度リストを表示する。
    - `stale_after` を過ぎた文書
    - 再確認待ちの文書と理由（いつ時点の一覧かも示す）
  - ルーターは、このリストを `/infra:design`・`/infra:implement`・`/infra:review` に渡す。
  - 各スキルは、リストに載った文書に基づく記述で、再確認待ちであることと理由を示す。
    - design: その判断を確認事項にも挙げる。
    - implement: バージョンを文書から写さず、レジストリで確認する。
    - review: 重大度を決める前に公式情報を確認する。
  - `skills/infra/infra-contract.test.py` が、この動作を検証する（45 チェック）。

## [0.42.0] - 2026-09-28

### Added
- **k8s-tf バンドル（`knowledge/okf-k8s-tf/`）を公開 upstream から最新に保つようにした。** 元リポジトリは
  削除済みのため、各文書が出典に挙げている公式ドキュメントを upstream とした。
  - `tools/refresh-okf-k8s-tf.py` は、出典の公開ページ 49 件と、リリース情報 29 件を収集する。
    - ページ本文は、git 管理外の `knowledge/okf-k8s-tf-upstream/pages/` に保持する。
    - `state.json` と `REPORT.md` には次を記録する。
      - ページごとの内容のハッシュ
      - 技術ごとの最新 stable とバンドル記載バージョンの差
      - 再確認待ちの文書（`pending`）
    - 対象実装の出所である非公開リポジトリ 2 つは取得しない。
  - `.github/workflows/refresh-okf-k8s-tf.yml` は、これを毎週月曜 23:00 JST に実行する。モデルも API キーも
    使わない。
    - 書き換えるのは、同じページの移転によるリダイレクトの出典 URL だけ。
    - 変化があれば PR を 1 件作る。
  - `/architect:revise-knowledge`（opus、手動実行）は、再確認待ちの文書を最新のページと照合し、次を改訂する。
    対象実装は書き換えない。コマンド数は 116 になった。
    - 設計指針
    - バージョンやライフサイクルの記述
    - 確認事項
  - `tools/lib/okf_upstream.test.py` は、収集処理をオフラインで検証する（81 チェック）。
- 文書を再確認待ちにする条件は次のとおり。再確認で `verified.at` が進むと一覧から外れる。
  - 出典ページが `verified.at` より後に変わった
  - 出典ページが別ページへリダイレクトされた
  - 記載バージョンとの差の段階（patch / minor / major）が進んだ
  - 記載バージョンの系統が EOL を迎えた
  - `stale_after` を過ぎた

### Changed
- **k8s-tf バンドルを初めて再確認した。** 対象実装の記述は変えていない。
  - `security/kyverno.md`: 従来型の policy は v1.19（2026年8月）で正式に非推奨になり、v1.20（**2026年11月見込み**）で
    削除される。削除の対象には Policy、CleanupPolicy、従来の PolicyException も含む。`stale_after` は 2026-11-01 にした。
  - `foundation/kubernetes.md`: 削除された security overview ページを、Cloud Native Security and Kubernetes に
    差し替えた。
  - `delivery/docker-cosign.md`、`foundation/terraform.md`、`architecture/technology-stack.md`: 最新 stable との差を
    確認事項に加えた。対象は、Docker 27（EOL 済み）、Cosign 2.6.1（v3 で既定の動作が変わった）、1 major 以上遅れた
    Terraform Provider 6 件など。
- `/architect:update-knowledge --latest --bundle=k8s-tf` は、clone ではなく収集処理を実行するようにした。
- `rules/okf-k8s-tf-bundle.md` に、バンドルを変える経路が週次ワークフローとスキルの 2 つであることを明記した。
- `stale_after` の日付をルールに固定して書くのをやめた。

## [0.41.2] - 2026-09-15

### Fixed
- **golden 検証の差分表示が Oracle を前提にしなくなった。** `GoldenCheck` は、golden データを取った DB に関係なく、
  差分を `oracle=` / `java=` と表示していた。今後は `expected=` / `actual=` と表示する。要約行には `golden.json` に
  記録した移行元を示す（例: `PASS 3 rows (expected from postgres)`）。`golden.py capture` は、マニフェストの移行元方言を
  記録する。元リポジトリの修正（wfukatsu/sql-migration#5）は、nexus 側のパラメータ拡張に合わせて手作業で統合した。
  `GoldenCheck.rowKey` の NUL 区切りをエスケープ表記に直したので、ソースファイルは再びテキストとして扱える。

### Changed
- パラメータを受ける読み取りの golden 検証について、次の文書を更新した。
  - `references/app-side-notes.md`: `run(tables, params)`、移行元ごとの NULL の並び、差分の表示
  - アーキテクト入力要件: 具体化の確認と、ビルド済みモジュール
  - `samples/sql-migration-shop/README.md`: 検証済みの具体化

## [0.41.1] - 2026-09-15

### Fixed
- **JPQL・動的 SQL・バインド変数付きの読み取りを golden で検証できるようにした。**
  `/architect:verify-sql-migration` はインベントリの本文をそのまま実行して golden を取得していた。そのため、次の文は
  移行元 DB で失敗し、サンプルのアプリ側の読み取りを 1 文も証明できなかった。
  - JPQL の文
  - 動的 SQL（`${column}`）
  - バインド変数付きの文

  `golden.py capture` はこうした文を拒否し、代わりに利用者が確認した具体化を受け付ける。具体化は次の 2 つで指定する。
  - `--query`: 移行元の方言で書いた具体的な SELECT 1 文。sqlglot で検査する。
  - `--param NAME=VALUE`: `:name` マーカーに渡す値。

  クエリが実際に使うマーカーだけを、ドライバのプレースホルダ形式でバインドする。`golden.json` には具体化とパラメータを
  記録する。verified になっても、証明されるのはその 1 通りだけである。
- **アプリ側のクエリにパラメータを渡せるようにした。** `AppSideQuery` に `run(tables, params)` を加えた。これは
  `run(tables)` に委譲する default メソッドで、`GoldenCheck` が golden.json の `params` を渡す。複製したランタイムを
  nexus 側で拡張したもので、`PROVENANCE.md` に記録した。`/architect:implement-sql-migration` は、バインド変数か
  `${...}` を含む読み取りに 2 引数の雛形を生成する。
- `skills/common/sql-migration/references/operations.md` が、`golden.py` に存在しない引数（`--setup`、`--tables`、
  `--golden`、`--impl`）を案内していた。実際の取得と検査のコマンドに直した。

### Verified
- 使い捨ての PostgreSQL 18.6 コンテナで、サンプルの次の 3 文が golden 検証で verified になった。
  - SQM-010: JPQL を SQL に具体化
  - SQM-012: `${column}` に NULL を含む列を指定。順序付きで比較
  - SQM-015: 動的な分岐を両方通し、値をバインド

  NULL を先頭に並べる誤った実装では、検査が失敗した。

## [0.41.0] - 2026-09-15

### Added
- **`/architect:design-sql-migration` — 分析結果から、SQL 文ごとに移行経路を 1 つ決める。**
  既存 SQL の ScalarDB への移行は、これまで散文の影響評価で止まっていた。新しいスキルは、次の出どころから全文の
  インベントリを作る。
  - DDL とビュー・ルーチン本体: 明示して選んだ調査 run の証拠行から、元のソースを読み直す。
  - アプリの SQL: MyBatis XML、JDBC の文字列、Spring と JPA の `@Query`、SQL リソース。
  - 利用者が渡す SQL ファイル。

  複製した変換器をインベントリにかけ、文ごとの経路を移行マニフェスト（`SQM-###`）に記録する。経路は `schema`・
  `scalardb_sql`・`core_api`・`plan`・`app_side`・`redesign`・`retire` のいずれかで、変換器の判定に縛られ、
  エディションで制限される（ScalarDB SQL は Enterprise Premium）。動的 SQL は印を付け、利用者の確認なしに自動の
  経路へは回さない。静的に読めない呼び出しは件数を数える。レポートではリテラルを伏せ、全文はソースから取り直す。
  ソースが変わっていれば `StaleEvidence` になる。
- **`/architect:implement-sql-migration` — マニフェストだけから移行モジュールを生成する。**
  `generated/sql-migration/<namespace>/` に Gradle モジュールを出力する。中身は次のとおり。
  - ScalarDB SQL、`schema.json`、Core API の文
  - 実行計画（ScalarDB からの取得と H2 の残差クエリ）
  - アプリ側のクエリと、無効化した golden テスト
  - 書き込みの雛形。`LongSupplier` と `Clock` を注入し、`UnknownTransactionStatusException` 以外ではロールバックする

  オフラインゲートは、変換器の結果のずれ、古いソース、不正なマニフェスト、版の欠落、namespace の無い計画、
  別の出力先を拒否する。すべての計画は `residual-runner validate` を通らなければならない。
- **`/architect:verify-sql-migration` — 経路をデータで確かめる。** 明示的に呼んだときだけ動く。
  - golden 検証: アプリ側のコードを、移行元 DB から一度だけ取った結果と比べる。
  - 差分テスト（任意）: 使い捨てコンテナで、移行元 DB と ScalarDB の結果を比べる。

  本番や環境の明示が無い接続先は拒否し、認証情報は環境変数の参照からだけ取る。証拠には行の値を残さない。
  `verified` は実際に比べた文にだけ書き戻し、それ以外は理由付きの `skipped` を記録する。
- **複製した変換器とランタイム**（`skills/common/sql-migration/`）: [wfukatsu/sql-migration](https://github.com/wfukatsu/sql-migration)
  を英語に訳して複製した。元のコミット、外した部分と変えた部分、取り込み直す手順は `PROVENANCE.md` に記録した。
  変換器は sqlglot 30.18.0（`requirements.txt` に固定）で、Java ランタイムは ScalarDB 3.19.1、H2 2.5.250、
  Gson 2.14.0、slf4j-simple 2.0.18 で動く。
- **`rules/sql-migration.md` とバリデータ。** `tools/lib/sql_migration_manifest.py` が次の契約を検査する。
  - 全文がちょうど 1 回決定されている。
  - 経路が変換器の判定、DDL、JPQL、エディションと矛盾しない。
  - 経路ごとの必須項目、`schema.json` に対するキー、今も存在する証拠行、方法と証拠を伴う検証状態。
- **`samples/sql-migration-shop/`** — PostgreSQL の DDL、MyBatis、JDBC、JPA、バッチ SQL にまたがる 16 文と、
  その答え表。

### Changed
- `/architect:migrate-database` は、アプリの SQL について新しい 3 スキルを案内する。
- カタログ、件数（115 コマンド、拡張ティア 24）、AGENTS.md、OMNIGENT.md、入力要件、CLAUDE.md に 3 スキルを載せた。

### Verified
- 契約スイート 35/35、複製したランタイムの Java テスト 37 件。
- サンプルを Auto Mode で最後まで通した。バリデータ、生成モジュールの `gradle build`、全計画の
  `residual-runner validate` が成功し、全経路が答え表と一致した。
- 使い捨ての PostgreSQL 18.6 コンテナで、Core API 経由の差分テストを実行した。計画 1 文が verified、10 文が理由付きで
  skipped。実際の移行元 DB からの golden 取得と、ScalarDB SQL（JDBC）経路（ScalarDB Cluster とライセンスが必要）は
  未検証。
- 複製したコードの問題 4 件を元リポジトリに報告し（wfukatsu/sql-migration#1–#4）、そこで修正されたものを、
  該当する範囲で取り込んだ。

## [0.40.0] - 2026-09-15

### Added
- **`/architect:investigate-db-design` — 既存データベースの宣言された設計を DDL だけから読む。**
  これまでスキーマを読むのは ScalarDB 移行の最初の一歩としてだけだった。新しい単独スキルは DB に接続せず、
  入力を決して実行しない有界のオフライン読み取りで DDL とテキストのスキーマ出力を読む。Oracle・PostgreSQL・
  MySQL の方言差（引用識別子、ドル引用、`DELIMITER`、PL/SQL ブロック、実行可能コメント）に加え、ダンプツールの
  出力形式を扱う。pg_dump の `ALTER TABLE ONLY ... ADD CONSTRAINT`・`CREATE INDEX ... USING`・セッション文、
  mysqldump の表内 `KEY` / `UNIQUE KEY`、DBMS_METADATA の `EDITIONABLE` ブロックである。全オブジェクトが
  ファイルのハッシュと行範囲を引用する。リテラル、コメント、既定式と check 式、定義本文は保存しない。
  スキルは、生成されるインベントリ・レポート・ER 図の上に、根拠付きの `design-review.md` を加える。
- **`/architect:investigate-db-live` — 許可された接続でカタログと既存統計を読む。** 明示的に呼んだときだけ
  動く（`disable-model-invocation`）。問い合わせはリポジトリのレジストリにある固定・バインド済み・スキーマ
  限定の単一 SELECT で、読み取り専用セッション上で行数上限、問い合わせごとの期限、取得予算の範囲で実行する。
  認証情報は環境変数参照か Wallet からだけ取り、TLS は既定で検証する。取得前に製品・版・カタログの probe が
  一致しなければならない。互換製品（Aurora、YugabyteDB、MariaDB、TiDB）は致命的エラーとし、別アダプタには
  切り替えない。統計は単位、意味（estimate / measured / cumulative）、粒度（PostgreSQL のパーティションは
  表ではなく `partition`）、更新・リセット時刻を保持し、null を 0 に変えない。
- **両モードに共通の契約**（`skills/common/database-investigation/`）: `contract.md`、`inventory.schema.json`、
  明示的なアダプタレジストリ、共通コア。
  - 8 つの取得状態で empty・permission denied・disabled・unsupported・timeout・error を区別し、文や
    問い合わせごとに最も重い結果を記録する。
  - 方針による非収集は `withheld` に記録し、取得漏れとは数えない。
  - 終了コードは 0 が自動取得範囲の完了、2 が部分取得、1 が致命的エラー。
  - Oracle・PostgreSQL・MySQL のアダプタは `adapter.json` とモジュール 1 つで構成する。第 4 のアダプタは
    コアを変更せずに読み込める。
  - `rules/database-investigation.md` が根拠、範囲、認証情報の規則を定める。
- **4 つのオフラインスイートと実エンジン用ハーネス。** `skills/common/database-investigation/tests/` が
  DDL 読み取り、フェイクポート経由の live 取得、レジストリと probe の契約、CLI を検査する。`tests/integration.py`
  は使い捨てコンテナに対して明示的に実行するもので、テストランナーには含めない。PostgreSQL 18.6、
  MySQL 8.4.11、Oracle Free 23.26.3 で成功した。

### Changed
- `/architect:analyze-data-model` は、明示的に選んだ DB 調査の実行結果を任意入力として受け取る。設計上の宣言と
  live の観測を区別し、最新の実行を黙って選ばない。
- カタログ、件数（112 コマンド）、AGENTS.md、OMNIGENT.md、入力要件、CLAUDE.md に 2 スキルを追加した。
  パイプラインの工程ではなく、単独のユーティリティである。

## [0.39.0] - 2026-09-11

### Added
- **`/architect:analyze-ui` — 既存 UI を証拠として扱う。** これまでのレガシー経路はバックエンドしか読まず、
  画面を棚卸しするスキルがなかったため、数百の JSP を持つシステムでも画面、その入出力、UI だけのロール
  チェック、スクリプトレットや jQuery に埋もれた業務ルールが見えないまま再設計に進んでいた。新しい任意工程は
  `investigate` の後・`analyze` の前に走り、テンプレートより先にルートマップを読み、画面を並列バッチで抽出して
  正本のインベントリ（`ui-inventory.json`）を書く。内容は、全画面の INPUT（項目、コントロール、検証とそれが
  クライアント・サーバー・両方のどこで効くか）、OUTPUT、操作（遷移先と送信する入力）、画面単位と項目単位の
  ロールガード、画面層のロジック、言語、画像、色の組。全部品のバリアント・状態・使用箇所・手作りの重複。
  同じコマンドを持つ操作の集まりとしての全機能。そして効率を測る単位となる、ユーザーが歩く**タスク**。
  as-is の W3C DTCG トークンファイルは近い値を統合せず断片化を見せ、`/product:design-system --import` が
  そのまま取り込める。4 つのビュー（遷移図と画面 → コード対応を含む画面カタログ、機能とタスク、部品、
  デザインシステム抽出）は `tools/lib/ui_views.py` が描画し、手で書き直さない。`UIS-`/`UIC-`/`UIF-` を
  接頭辞として登録し、`rules/ui-analysis.md` が数え方、UI 技術別の検出、形と 10 の整形式ルールを定め、
  `tools/lib/ui_inventory.py` がそれを強制する（引用したソース行が解析対象のコードに実在することも含む）。
- **`/architect:evaluate-ux` — 判断に柵を設けた UX 指数。** 5 軸（Nielsen ヒューリスティック 30%、WCAG 2.2
  アクセシビリティ 25%、タスク効率 20%、一貫性 15%、ナビゲーション 10%）を半開区間の帯を持つ UXI にまとめる。
  件数・比率・コントラスト値はすべて `tools/lib/ui_metrics.py` が算出する。所見は固定の欠陥語彙から 1 つを
  名指しし、それが軸・基準・既定の重大度を決めるため、1 つの欠陥は 1 回しか起票されない。各軸のスコアは
  計量値による上限（3 未満には下げない）と自軸の所見の重大度（critical があれば 2 以下）の両方で縛られる。
  5 つのサブエージェントが結果をファイルに書き、親が統合して指数を計算する。`tools/lib/ux_evaluation.py` は、
  計量値が再計算と異なる、スコアがどちらかの柵を越える、所在が食い違う、実画面の証拠がその所見の画面の
  キャプチャでない、のいずれかで評価を不合格にする。計量値が測った欠陥は必ず、それもその場所にだけ起票し、
  親は採点前に各所見を出典と照合する。security の事実と画面層のロジックは採点せず、回付一覧
  （`ux_evaluation.py --routed`）に集める。既定は静的な専門家レビューでその旨を明記し、
  `--base-url` で画面ごとのスクリーンショット、アクセシビリティ検査、ターゲットサイズ、送信後のエラー状態を
  加える。ロール別のセッションは実行後に削除する。
- **接続。** `investigate` は UI 工程を走らせるかを決める Presentation Layer 節を出す。`analyze` はロール
  ガード・ラベル・画面をアクター表、ユビキタス言語、ドメイン-コード対応の画面列の証拠にする。
  `integrate-evaluations` は UX の系統を加え、`define-requirements` はレガシーの `FR-` の上流に `UIF-` を
  記録する。`start` は `investigate` の後で 2 工程を提案し、`pipeline` は `--auto` で静的に走らせるか、UI が
  無ければ skipped を記録する。`samples/legacy-ui-shop/` は UI 欠陥 21 件、その答え合わせ表、
  そして参照セット（`expected-reports/`）を持つ起動できる JSP + jQuery のショップ。参照セットのテストは、
  仕込んだ欠陥がすべて見つかることと、ビューが `ui_views.py` の描画結果と一致することを要求する。

## [0.38.2] - 2026-09-10

### Fixed
- **`/product:report` が Mermaid 図をすべて構文エラーにしたレポートを出さなくなった。** スキルは
  HTML の「何を」だけを述べてツールを名指ししていなかったため、実走行では pandoc で Markdown を変換し、
  Mermaid フェンスが `<pre class="mermaid"><code>…</code></pre>` になっていた。Mermaid の
  `startOnLoad` は `innerHTML` を読むため `<code>` タグが図テキストに混入し、実プロジェクトの図 10 個が
  すべて「No diagram type detected」で失敗していた。`/architect:report` の生成器
  `tools/build-report.py`（エスケープ済みソースだけを `<pre class="mermaid">` に入れる）が product
  ツリーも描画するようになった: 両スキルは `--layout` を明示して渡し、省略時はツリーから自動判定する —
  architect のディレクトリが 1 つでもあれば architect（product から architect へ引き継いだプロジェクトは
  両ツリーを持ち、その統合レポートは architect のもの）、`reports/00_core` / `01_ux` / `02_spec` /
  `03_domain` だけなら product（`--lang` でプロジェクト言語を上書き）。product の出力は
  `reports/report/full-report.html`、セクションは `core` / `ux` / `spec` / `domain` / `quality` /
  `adaptation` / `other` / `review` で文書順は `skills/product/common/skill-dependencies.yaml` の
  パイプライン順、HTML モックや図版は埋め込まずファイル名のみ列挙、冒頭は「Key Assumptions &
  Validation Status」（`pipeline-progress.json` のゲート判定、`assumptions.md` / `validation-plan.md`
  の未検証 `ASM-` 行の再掲（カテゴリごとに表を分けた文書も全表を読む）、文書別の `TBD` /
  `TBD-assumption` と参照 `OQ-`（本文のみ — コードフェンスやインラインコード中に引用された `TBD` は
  数えない）、状態別・担当付きの Open Questions。ストアはヘッダ駆動で解析するため 8 列形式から担当が
  取れ、4 列形式も従来どおり集計でき、`**deferred**` のように装飾された状態セルも状態語として読む）。
  セクションのアンカーを予約し、`summary.md` / `review.md` という文書がセクション id と
  衝突しなくなった。スキルは「ツールが作る、手書きしない」に書き換え、`tools/build_report.test.py`
  に product の契約と両レイアウト共通の「Mermaid ブロック内に `<code>` を含まない」検査を追加、
  `/architect:review-report` は実在しなかった `<div class="mermaid">` ではなくツールが実際に出す
  `<pre class="mermaid">` を走査し、`<code>` ラッパーを重大エラーとして扱う。
- **外向きアダプタを `generate-api-code` の契約に含めた。** order-service の API 層を最初に生成した
  実行は外向きポート 3 つのアダプタを 1 つも出さずに全受入基準を満たしており、その結果
  `PlaceOrderUseCase` Bean のないサービスが起動していた（VER-117）。すべてのポートメソッドが
  契約マップの新しい `outbound` 台帳（`rules/api-contract-fidelity.md` §4 — `calls` / `unbound` /
  `unmapped`）に載ること、仕様欠落ルールの逆（呼び出し先が `required` とする値をポートが供給
  できなければ `unbound` とし、Open Question を名指しして throw、値の捏造は禁止）、呼び出し先の
  `security` スキームは `security-design.md` から（なければ質問を起こす）、`operation-contracts.md`
  の再試行予算をそのまま適用、各アダプタを `MockRestServiceServer` でテスト、を要求する。

## [0.38.1] - 2026-08-30

### Fixed
- **`--layering=clean` の `ec-monolith`（order-service）での初回実走行を反映。** 仕様・API 層・
  Interactor・契約テスト・適合性検査まで一通り生成でき（unit 140 / integration 28 / acceptance 30 /
  contract 42、赤は実走行が炙り出した設計上の矛盾のみ）、スキルが生成側の判断に委ねていた 27 箇所を
  明文化: 境界メソッド `execute(<Op>InputData)`、`void present(<Op>OutputData)` と request スコープの
  Presenter、ドメイン型を持たないデータレコードとドメイン → `OutputData` の変換の Interactor 側への
  移動（mapper は 2 つの半分・2 つの所有者）、`operationId` を持たないユースケース（saga / リカバリ /
  ワーカー）は出力境界なし、`usecase/` 内の共有コラボレータの許容とトランザクション開始ルールの
  クラス接尾辞ではなくパッケージによる定義、参加者側は開始せず join、ハンドラが分岐する例外型は
  `usecase/` に、コンポーネントスキャンが `api/` を含むこと、ビジネス判断を持たない Presenter に
  よる挙動の変化、そして最大の穴 — 生成済みサービスのスタイル切替をマイグレーションとして記述し
  `generate-scalardb-code` が JaCoCo・ArchUnit・スキャンを修復する。`generate-api-code` はコンパイル
  後にコンテキスト起動を確認（Boot 4 / Jackson 3 のプロパティキーでコンパイルは通るが起動しない
  事故）、`required` スカラをボックス型に、衝突時もスキーマキー名を維持。`generate-contract-tests`
  は境界 1:Interactor 1 と Presenter 単一実装の ArchUnit ルール追加、`api-contract-map.json` の
  テストツリーへの固定、JUnit プラットフォーム衝突時の別 `contractTest` ソースセット許容、重複
  ステップ番号の修正、赤いスイートを原因付きの完了として報告。`verify-implementation` はクリーン
  依存ルールとコンポーネントスキャンを自ら検査し、引き継いだ契約マップとコードの不一致を記録し、
  委譲先の欠落入力を明記。

## [0.38.0] - 2026-08-29

### Added
- **`/architect:design-implementation --layering=ddd|clean`。** `clean` を選ぶとアプリケーション層を
  クリーンアーキテクチャの語彙で記述する — `operationId` ごとに Use Case（入力境界）＋ Interactor、
  `InputData` / `OutputData` レコード、出力境界と `api/presenter/` 配下の Presenter、`application/` の
  代わりに `usecase/` パッケージ。選択は `api-layer-spec.md` の frontmatter `layering_style` に一度だけ
  記録され（`options.layering_style` が既定値を与える）、`generate-api-code`・`generate-graphql-code`・
  `generate-scalardb-code`・`generate-contract-tests`（ArchUnit: Controller は境界にのみ依存、Interactor は
  `api/`・`infrastructure/` を import しない、Presenter はドメイン型を import しない）・
  `generate-acceptance-tests`・`verify-implementation` がそこから読む — 生成側に個別フラグは増やさない。
  リポジトリのポートは両スタイルとも DDD の名前とドメイン所有のまま（集約マニフェスト・Fake・
  カバレッジ/ミューテーション閾値がその名前に紐づくため）。`docs/ddd-coverage.md` に行を追加。

### Changed
- **AI コード品質ゲート: 2 回目の `order-service` ゲート実行から学んだこと。** 担当者と判断が記録されて
  いない `major` は CONDITIONAL ではなく FAIL のまま。SAST の証跡はファイル数とルール数の両方で、
  0 ファイルは `not-configured`（典型原因は git-ignore されたツリーを `--no-git-ignore` なしで走査）。
  ミューテーションレポートのタイムスタンプが再実行の証明で、等価ミュータントは毎回今回の
  レポートから読み直し、その受理は記録された決定とする。複数テストタスクを集約したカバレッジは
  レイヤーごとに §6 の予算と照合。依存スキャナの罠を 2 つ明記 — Trivy が classifier 付き jar の
  バージョンを接尾辞なしで比較する件と、推移的依存の指摘は参照済みの `constraints` ピンで解消し
  アドバイザリの抑止では解消しない件。

## [0.37.2] - 2026-08-29

### Changed
- **ドキュメントを TDD ワークフローとテストスキルに合わせて最新化。** `docs/getting-started`（en/ja）に
  レガシーパスの特性テスト手順、ゲートのステージ 2・4 が足場に要求する内容、テスト駆動としての配送パス
  （walking-skeleton Issue、`test:` → `feat:` → `refactor:` の系列、Fake と注入される `Clock`、再現テスト
  先行の修正）を追加。README の配送段落も同様。`docs/architect-input-requirements`（en/ja）に特性テストの
  入力として実行可能なレガシーシステム — またはテスト専用のデータソース置換 — を追加。
  `docs/scalardb-development`（en/ja）にスキャフォールドのテストツリーを記載。OMNIGENT の品質ゲート節に
  ステージ 2/4 のタスクとクリーンビルドの規則。skill-reference の `export-backlog` / `implement-backlog` /
  `review-issue` 行を現行の挙動に更新。

## [0.37.1] - 2026-08-29

v0.37.0 のテストスキルを `ec-monolith` サンプルで初めて実走して分かったこと。実走自体は成立した —
`order-service` を生成してユニット 99/99、インプロセス ScalarDB 上の `integrationTest` 21/21、PIT 96 %、
レガシー order モジュールのエントリポイント 6/6 を固定する特性フィクスチャ 32 件、Gherkin シナリオ 30/30 を
束縛 — し、ゲートは正しい理由で FAIL を返した: 1 つの拒否スラグについて 3 つの設計成果物が食い違うため
受入シナリオ 2 件が赤、加えて推移依存の CRITICAL CVE。以下の修正はサンプルではなくスキルに対するもの。

### Fixed
- **`generate-characterization-tests`。** テスト専用の環境置換（`docker-compose` の DB がない場合の H2
  プロファイル）はシステムの改変ではない — 許可し、境界を報告する。記録の仕組みを規定（`-Precord` モード、
  2 回実行、マスク導出スクリプト）。文字列内の非決定性は名前付きルールで観測時に正規化。壊れた外側シームは
  内側のシームと併せて固定。`DEBT-` 番号のない欠陥は `@ObservedDefect("CHAR-…")` と follow-up。standalone
  出力根を定義。
- **`generate-scalardb-code`。** blind write シナリオは `Put` / `Insert` — 3.19 では未読レコードへの
  `Update` は暗黙読取を行いコミットする。複数サービスにまたがる `TX-` はこのサービスの担当分を Fake 参加者で
  束縛を検証してテストする。Cluster のトランザクション伝播は SQLite バックエンドでは未証明と明記。
  run summary の出力先を規定。outbound ポートと Fake はこのスキル、HTTP クライアントアダプタは
  `generate-api-code`（同スキルに Outbound Clients 節を新設）。
- **`generate-acceptance-tests`。** エンジンが警告する classpath-resource セレクタではなく `@SelectPackages`。
  `@wip` は pinned コピーのみ。赤の 3 分類を区別 — 未実装（`@wip`）、選択ドライバで観測不能
  （`@wip` + `PendingException`）、コードと矛盾（finding、決して `@wip` にしない）。`RULE-` / `EX-` 基準は
  example map がある場合のみ。ドライバ既定は contract map に従う。fixture は固定ビルダー＋arbitrary による
  既定値。カバレッジレポートはサービス別。他サービス所有の feature は out of scope として報告。
- **品質ゲート / `verify-implementation`。** ゲートコマンドはすべてクリーンなビルド状態から実行 —
  UP-TO-DATE の Gradle タスクは 0 件実行で exit 0 だった。fat jar への `trivy fs` は 0 パッケージしか
  見ないため、OSV-Scanner がない場合は展開した lib に対する Trivy `rootfs`。等価ミュータントは証拠がある
  場合のみそう記録。設計の自己矛盾に起因するステージ 4 の赤は FAIL のまま設計判断へ。ステージ 5–6 は
  ツール識別子（CVE id）を `blocking` に。API 層未生成時は contract map の unmapped を critical ではなく
  `info`。プロジェクトのパッケージ単位カバレッジ規則が判定し、ファイル別は報告。作業アイテムがなければ
  test-first record は `not-applicable`。
- `.gitignore` に `graphify-out/`。

## [0.37.0] - 2026-08-29

テスト駆動開発を前提にツールキットを再検証し、v0.36.0 のルールが宣言したまま接続されていなかった
箇所と、ルールが届いていなかった領域を埋める。

### Added
- **トランザクションシナリオの統合スイート。** `generate-scalardb-code` が `TX-` ごとに `*IT` を
  生成する — happy path、OCC 競合、blind write、設計が使う場合の 2PC 失敗と Saga 補償、不確定
  コミット — SQLite バックエンドのインプロセス ScalarDB 上で、`integrationTest` タスク
  （`failOnNoMatchingTests`）付き。品質ゲートのステージ 4 が恒久的な `not-configured` ではなく
  実体のあるスイートを持つ。`samples/scalardb-transaction-tests/` が参照形。
- **`/architect:generate-acceptance-tests`。** `reports/07_test-specs/bdd-scenarios/` の Gherkin
  シナリオに対する Cucumber-JVM ステップ定義（`RULE-` / `EX-` タグで束縛）、固定 `Clock` と Fake 上の
  `api` / `application` ドライバ、未着地アイテムのシナリオは `@wip`（合否から除外し計数）、
  `acceptanceTest` タスク、`reports/07_test-specs/acceptance-test-coverage.md` —
  `rules/tdd-workflow.md` §3 の ATDD 外側ループを実行可能にする。拡張ティア 21 番目のスキル
  （108 コマンド）。
- **スイートのポリシー。** `rules/tdd-workflow.md` §6: 層別の実行時間予算（unit ≤ 60 秒、契約 ≤ 3 分、
  統合 / 受入 / 特性 ≤ 10 分 — 超過は最遅 10 件を名指しで `major`）、層別テスト数の報告、
  フレーキーテストの隔離（`@Tag("flaky")`、計数と経過日数、14 日で `major`、ゲートタスクでの
  自動再試行は禁止）、ユビキタス言語によるテスト命名。ゲートがすべて記録し、`review-consistency` の
  用語ディメンションがテスト名・シナリオ名を用語集と照合する。
- **`/scalardb:*` と `/product:generate-frontend` のテスト。** `scaffold` が `src/test/`
  （リポジトリポート + `InMemory*Repository` Fake、ユニットテスト、`ScalarDbTestBackend`、`*IT`）と
  `integrationTest` タスクを配置。`build-app` は各操作のテストをサービスコードより先に書く。
  `review-code` にテスト項目（実エンジン、OCC / blind write、DB なしでテスト可能か、弱められたテスト）。
  `generate-frontend` は composed stories 上の Vitest + Testing Library テスト、ページのルーティング
  テスト、Playwright のストーリーフロー smoke、`vitest.config.ts` の閾値を生成する。

### Changed
- **`review-issue` は修正の前に再現する。** 振る舞いのあるブロッカーはすべて `fix:` の前に失敗を
  示した `test: reproduce <blocker>` コミットを持つ。振る舞いのないブロッカーは理由を記す。
- **`export-backlog` が walking skeleton を出す。** 新サービスごとに `walking-skeleton` Issue を 1 件、
  Sub-Epic の先頭に置き、兄弟がすべて前提として引用する。
- **特性テストのゲート接続。** `implement-backlog` は移行ステップのアイテム着手前に
  `characterizationTest` のベースラインを記録する（赤なら停止して安全網を生成）。ゲートのステージ 4 と
  `verify-implementation` が事後に実行し、間に編集されたフィクスチャは Issue 上の決定になる。
- **`docs/ddd-coverage(.ja).md`。** 残っていた △/× の TDD 3 行を ◎ に。統合スイート、再現テスト先行の
  修正、フロントエンドテストの行を追加。

## [0.36.0] - 2026-08-29

DDD × TDD の観点でツールキットを評価して見つかったギャップを埋める。生成されるテストは網羅的だったが、
テストがコードを「駆動する」仕組みも、コードが誤っていればテストが落ちることを測る仕組みも、
移行ステップがレガシーモジュールに触れる前にその挙動を固定する仕組みもなかった。

### Added
- **`rules/tdd-workflow.md`。** マージ対象のコードはユニットごとに Red → Green → Refactor の
  コミット列（失敗したテスト名を記した `test:`、`feat:`、テストを編集しない `refactor:`）として
  テストファーストで書き、ブランチ履歴から検証できる。ATDD の外側ループ（Gherkin シナリオ、なければ
  契約テスト、なければ不変条件の具体例）と walking skeleton、テストファーストを可能にする構造 —
  リポジトリポートごとの in-memory Fake、注入される `Clock` / ID 生成器、アプリケーションサービスが
  開くトランザクション — と免除規定、ゲートが記録する内容。`implement-backlog` の Step 4/5/7 と
  受入基準がこれに従い、`design-implementation` がテスト容易性の制約を仕様化し、
  `generate-scalardb-code` が `**/fakes/` に Fake を生成し、`generate-contract-tests` が
  ArchUnit ルール（ドメイン内で `now()` / `randomUUID()` を禁止）を追加する。
- **品質ゲートのテスト品質。** `rules/ai-code-quality-gate.md` のステージ 2 が、変更ファイルの
  行/分岐カバレッジ（JaCoCo、`domain/` + `application/` は 90/80、他は 70）、触れたドメイン
  パッケージのミューテーションスコア（PIT、80 % — 不変条件やガードの行で生存したミュータントは
  1 件で名指しの fail）、ユニットごとのテストファースト記録（報告のみ、閾値なし）を計測する。
  ゲート JSON に `coverage` / `mutation` / `test_first` を追加、`options.quality_gate` で
  プロジェクト閾値を上書き、`verify-implementation`・`generate-infra-code` の CI ワークフロー・
  `generate-scalardb-code` のビルドファイルを新タスクに接続。
- **`/architect:generate-characterization-tests`。** *稼働中の* レガシーシステムから記録する
  ゴールデンマスターテスト — モジュールごとのシーム目録、すべての値をコードが生成したフィクスチャ
  （2 回目の実行で非決定性を検出してマスク）、バグを是認せず固定する `@KnownDefect(DEBT-xx)`
  マーカー、エントリポイント単位の `reports/07_test-specs/characterization-test-coverage.md`。
  `design-microservices` は移行計画の各ステップに characterization gate の明記を要求する。
  拡張ティア 20 番目のスキルとして登録（107 コマンド）。
- **`docs/ddd-coverage.md` § テスト駆動開発。** TDD プラクティスとその状況、残るギャップを行として
  可視化: スイート実行時間予算、フレーキーテストのポリシー、ユビキタス言語に基づくテスト命名。

## [0.35.1] - 2026-08-29

### Fixed
- **CI。** contracts ワークフローがスイート実行前に `requirements.txt` をインストールする。
  `tools/build_report.test.py` は `markdown` と `pyyaml` を必要とし、ローカルでは通るがランナーでは
  落ちていたため、v0.35.0 は CI が赤のままタグ付けされていた。

## [0.35.0] - 2026-08-29

v0.34 以降にサンプルプロジェクトを通しで実行して（`design-implementation`・`generate-test-specs`・
`review-consistency` 再実行・`review-synthesizer`・`report`・`review-report`）見つかったことと、それに伴う
ツールキット側の変更。

### Added
- **`tools/build-report.py`。** `/architect:report` は実行のたびに `full-report.html` を手書きし直さなくなった。
  統合 HTML レポートはツールが生成する — 元文書 1 件 = 1 article（安定した id）、`before/`・`01`〜`04`・
  `06_implementation`・`07_test-specs`（Gherkin `.feature` はコードとして）・`review/` のフェーズ節、
  `review-synthesis.json` と Open Questions ストアからのエグゼクティブサマリー（レビュー未実行なら
  その旨を表示）、docs-site の `node_modules` から同梱する Mermaid（キャッシュ → CDN の順にフォールバック）、
  `options.output_language` による二言語の UI 文言、ページ h1 は 1 つ・文書は h3・本文は h4 から。
  `tools/build_report.test.py` が描画契約を守る（35 検査）。report スキルの入力表に新設 2 ディレクトリを追加。

### Fixed
- **生成文書の本文 H1。** `design-aggregate`・`design-state-machine` のテンプレートと `api-style-decisions.md`
  の投影が、フロントマターの title を本文の `#` として繰り返していた（`rules/output-conventions.md` 違反。
  プロジェクトあたり 9 文書 — review-consistency CON-110）。テンプレートと `tools/lib/api_style_decisions.py`
  から除去し、コミット済みの参照セットを再生成、`reference-set.test.py` が「本文は `##` から」を検査する。
- **ドキュメントサイト。** `reports/07_test-specs/bdd-scenarios/` の Gherkin `.feature` を、`public/` への
  静的コピーではなくコードページとして表示する。

## [0.34.1] - 2026-08-29

レポート一式に対する `tools/docs-site.sh` の初回実行で `blume validate` が出した 2 件の指摘。

### Fixed
- **ドキュメントサイト。** レポート内リンクの節番号アンカー（`scalardb-schema.md#9.5` —
  `rules/architecture-decision-records.md` が `upstream` に許す書き方）は Blume の見出しスラッグではなく、
  ADR の出典行すべてで壊れたリンクになっていた。数字のみのアンカーはページ先頭に解決する。ネストした
  レポートディレクトリ（`adr/`、`aggregates/`、`state-machines/` …）はサイドバー順が一意になり
  （従来は全件が同順でアルファベット順に退避）、index ページを持つディレクトリはそのページの見出しを
  グループ名にしてサイドバーとページが一致する。

## [0.34.0] - 2026-08-29

### Added
- **レポートのドキュメントサイト。** `tools/docs-site.sh` が、プロジェクトの `reports/` ツリーを
  [Blume](https://useblume.dev)（Astro、Node 22.12 以上）によるローカルの検索可能なドキュメントサイトとして
  配信します。レポート 1 件 = 1 ページで Mermaid を描画、OpenAPI / AsyncAPI 仕様は Blume の API リファレンス
  （`/api/<service>`、`/events/<name>`）としてマウント、統合 `full-report.html` はそのまま配信、
  `work/pipeline-progress.json` からランディングページ（オプション、全フェーズのステータスと出力へのリンク）を
  生成します。コマンドは `sync`・`dev`（`reports/` の変更を再同期）・`build`・`preview`・`validate`
  （内部リンク検証）・`clean`。`reports/` は変更せず、サイトは実行のたびに作り直されるステージで、
  `tools/docs-site/` 配下の生成物はすべて git-ignore 済みです。
- `tools/docs-site/sync_reports.py` — 変換本体。レポートは MDX になり（Blume が Mermaid を描画するのは
  `.mdx` のみ）、コード外の `{…}` と裸の `<` をエスケープ、ルートから数字のフェーズ接頭辞を除去
  （`01_analysis/x.md` → `/analysis/x`）してレポート間リンクを書き換え、サイトが配信できないプロジェクト内
  ファイル（`samples/…`、`work/context.md`）へのリンクはプレーンテキストに、各レポート自身のフロントマターは
  宣言済みの `nexus` キーの下に保持（Blume は未知のキーを拒否し、組み込みの `id` / `status` は ADR の形と
  衝突する）、トップレベルディレクトリはパイプライン順のサイドバーグループ、ページはマニフェストの出力宣言順。
- `docs/docs-site.md`（＋ `_ja`）。README・`docs/getting-started`・CLAUDE.md からポインタ。

## [0.33.4] - 2026-08-29

`/architect:design-state-machine --auto`（STM-002 / STM-003 と `STM-` 書き戻し）と `/architect:design-scalardb`
（ADR、CQRS / ES 節）の初回 end-to-end 実行で見つかったギャップ。

### Fixed
- **状態遷移モデリング。** ビジネスキーを識別子とする集約は生成列の判定を明示する（`ignore` か `reject`）。生成して後で
  確定するファクトリは 2 イベント。他集約の状態を読むガードはその集約を名指しする。プロトコル誤用のセルは 409 の
  problem type ではなく 500 + アラート。集約 manifest の `consistency` とトランザクション設計が食い違えば後者が勝ち、
  食い違いはレビュー指摘。auto モードの `OQ-` は既定セルのある集約にのみ発行。機械ごとに `mode` を持つ。`STM-` ノードは
  `AGG-` ノードを引用。集約文書への書き戻し範囲を明記。
- **ScalarDB 設計。** バックエンド「製品」はこのスキルの ADR、バージョン / HA は `design-infrastructure`。レガシー経路の
  `--auto` では CQRS 行をアクセスパスから決めて assumed とし `unasked` の `OQ-` を持つ。相互参照 lint はこの実行が書いた
  ファイルのみ修正。CQRS 節は採番を変えずに追記。履歴ストアとして宣言された outbox は削除せず保持。
- **並列スキル下の Open Questions。** ID は書く直前に再読して採番し、実行の最後の書き込み後に再確認 — 後に書いた側が
  採番し直す。帯域の回答は数値を未決のまま残し、回答済み項目を引用する新規項目にする。
- **`proposed` の ADR** を定義: `OQ-` が未決のまま記録すべき決定で、何が昇格させるかを名指しする。

## [0.33.3] - 2026-08-29

### Fixed
- **新バリデータ込みで初めて実行した後の `review-consistency`。** ファイル一覧に機械可読成果物（`.json`、`asyncapi/*.yaml`）と
  `work/traceability.json` を含める。3 つの Task プロンプトに `<VALIDATOR_OUTPUT>` ブロック、結果に `validators` オブジェクトを
  追加。ADR チェックを分割 — 記録の形は Task A、グラフ側（`upstream` id の解決、ノードの `sources`、散文の決定に記録があるか）は
  Task B。「Open Items で追跡済み」は一律 minor に格下げ。`orphan_events` の項目は AsyncAPI チェックで掲載済み扱い。Canvas の
  9 要素を明記。指摘文は `output_language` に従う。レジストリ記録を明記し、再実行時は前回の `completed_at` を消す。

## [0.33.2] - 2026-08-29

`/architect:design-api`（カタログからの AsyncAPI）と `/architect:redesign`（ADR ログをゼロから開く）の初回 end-to-end
実行で見つかったギャップ。

### Fixed
- **`design-api` とカタログ。** 既にチャネルを持つ孤児イベントは削除せず維持して報告（削除は §8 の破壊的変更）。制約は
  契約自身のもので、カタログはフィールド名を与える。カタログに無いフィールドは `deprecated` のまま残し contract-fidelity §8
  に従って削除する。冪等キーの所有は一方向 — 値はカタログ、重複排除ルールは契約。他スキルのファイルにある相互参照の指摘は
  報告のみでブロックしない。`grpc/` は採用時のみ生成。正規のバリデータを明記。
- **ADR ルール、再び。** `decided_at` は決定した日。回答済み `OQ-` は根拠として有効。アンカーは自由文で解決されない。
  index は標準フロントマターを持ち `skill` は最後に再生成したスキル。記録のフロントマターはルールの形であり、
  `rules/output-conventions.md` に唯一の例外として明記。番号は再採番しない。追記する 4 スキルは `upstream` の指示を
  誤って言い換えず、ルールに委ねる。
- **`redesign`。** Canvas の `Name` はレガシー経路で `BC-n` にフォールバック。集約境界は `design-aggregate` の決定であり
  `redesign` は ADR を書かない。

## [0.33.1] - 2026-08-29

ドメインイベントカタログ付きの `/architect:design-aggregate --auto` を `ec-monolith` サンプルで初めて end-to-end
実行して見つかった、スキル自身のギャップ。

### Fixed
- **カタログが自分の関係パターンを名乗れるようになった。** 消費者の `relationship` 語彙に `published-language` を追加 —
  カタログは「コンテキストマップの Published Language」と定義されているのに、マップの「OHS/PL」辺を `open-host-service`
  としてしか記録できなかった。
- **同期応答は消費者ではない。** スコープ規則で消費者を非同期の購読者と定義。自分のコマンドの応答としてイベントを読む
  コンテキストは消費者ではなくイベントは `internal` のまま。設計文書の散文と `api-style-decisions.json` / `asyncapi/` が
  食い違えば後者が勝つ。候補コンテキスト（`CTX-` に未解決 `OQ-`）は `candidate: true` を付けて消費者になれる。
- **孤児イベントは捨てずに列挙する。** モデル化された集約が宣言しないイベントは `orphan_events`（名前 + 言及元文書）に
  入れる。集約が宣言しているものを孤児にするとバリデータが拒否する。
- **auto モードは `scalardb-transaction.md` があればそこから一貫性クラスを取る。** 全コマンドを `local` に倒して集約ごとに
  `OQ-` を開く指示と矛盾していた。
- **`design-microservices` 初回実行で見つかった ADR のギャップ。** レガシー経路で根拠がすべてレポートの記録は、グラフ
  ノードに `sources` として持つ（`upstream` は空。物理専用ノードと同じ形）。`upstream` のパスはレビュー `.json` でもよく、
  日本語見出しへの `#anchor` も可。「典型的な記録」表は例示であり、先に決めたスキルが記録を書く。他スキルの設計文書との
  矛盾は Consequences と `review-consistency` の指摘であって編集ではない。`asyncapi/` が既に固定した衝突する冪等キーは
  維持して Open Item に記録。カタログ `.md` は完成させたスキルを `completed_by` に持つ。`design-microservices` に ADR の
  出力行と完了基準を追加。
- `also_writes` は `local` ケース専用と明記。再実行時は既存 `AGG-` ノードを更新。冪等キーはイベント種別ごとに一意
  （`review-risk` の指摘をスキルがそのまま写していた）。カタログ `.md` のフロントマター雛形を追加。完了基準の採番を修正。

## [0.33.0] - 2026-08-29

2026-08-29 の DDD ドキュメント一式チェック（Issue #32〜#35）で見つかった、「全 DDD 手法をカバーしている」と
「読者が完全なドキュメント一式を見られる」の間の 4 つのギャップ。

### Added
- **アーキテクチャ決定記録（ADR）**（#32）。`reports/03_design/adr/adr-NNN-<slug>.md` + `index.md`、
  機械可読なフロントマター付きの MADR 形式。`redesign` がログを開き `ADR-` プレフィックスを登録し、
  `design-microservices`・`design-scalardb` / `design-data-layer`・`design-api` が `NFR-` と同じ追記型契約で
  追記する — グラフ全体の `max + 1` で採番、他スキルの記録は書き換えず supersede する。すべての記録は
  空でない `upstream` を引用する（何も引用しない決定は好みであって記録ではない）。契約は
  `rules/architecture-decision-records.md`、バリデータは `tools/lib/adr_records.py`（24 チェックのスイート）、
  `review-consistency` が実行する。`ADR-` ノードは `work/traceability.json` に `type: decision` で追加される。
  レガシー経路でまだノードが無い場合、`upstream` は所見を述べたレポートを `reports/` パスで引用する。
- **architect manifest の `shared_outputs`。** あるフェーズが書き、後続フェーズが追記する成果物（ADR ログ、
  ドメインイベントカタログ）は、書き手すべてに `shared_outputs` として宣言する: ドキュメントとダッシュボードは
  書き手を知るが、フェーズの進捗バーには数えず `last_write` にも読まない — 後からの追記が最初の書き手の依存先を
  stale にすることはなく、成果物が存在する前に完了したプロジェクトが未完了に落ちることもない。
- **ドメインイベントカタログ — コンテキストマップの Published Language**（#33）。
  `reports/03_design/domain-event-catalog.json` + `.md`: 集約が宣言する全イベント、その発行者、どのコンテキストマップ関係で
  どのコンテキストが消費するか、消費側が依拠できる配信契約（保証・冪等キー・バージョン・進化ルール）。
  集約 manifest と `context-map.md` から導出し、新たな対話は不要。`design-aggregate` が書き、サービス分割が
  決まった時点で `design-microservices` が消費側を完成させる（`STM-` リンクと同じく後に走った方が完成させる）。
  `design-api` の `asyncapi/` は再導出ではなくこのカタログから生成する。`tools/lib/domain_event_catalog.py` が
  検証する（35 チェックのスイート）: イベントごとに宣言している発行者が 1 つ、宣言済みイベントは全て掲載、
  消費者は発行者以外の宣言済みコンテキスト、published イベントには配信契約。`review-consistency` が実行する。
- **`define-features` のユーザーストーリーマップ**（#34）。`feature-list.md` にマップを持つ — ジャーニー段階を
  バックボーン、`FEAT-` をストーリー、MoSCoW 帯をリリーススライス、Must を walking skeleton とする、統合済み
  フィーチャーの第 2 のビューであり、新たな決定はしない。

- **コミット済みの参照 DDD ドキュメント一式**（#35）。`samples/ec-monolith/expected-reports/` に、DDD 関連スキルが
  サンプルに対して生成する成果物 — ユビキタス言語、Bounded Context Canvas、コンテキストマップ、ADR 4 件、
  manifest 付きの集約 4 件、ドメインイベントカタログ、全行列付きの Order 状態遷移、ScalarDB トランザクション設計、
  ドメインストーリー、Example Map — を git-ignore 対象の `reports/` の外に置き、ドキュメント一式を推測ではなく
  目で確認できるようにした。`samples/ec-monolith/reference-set.test.py` がプロジェクトとしてステージし、
  4 つの manifest バリデータと 2 つの出力フックを実行し、`docs/ddd-coverage.md` との双方向の整合を保つ。

### Changed
- **`docs/ddd-coverage.md` が △ の 3 行に態度を決めた**（#34）。ユーザーストーリーマッピングは ○（上記）。
  Event Modeling とインパクトマッピングは理由付きで「意図的に実装しないもの」へ移動: 内容はすでに manifest・
  カタログ・traceability グラフにあり、時系列や影響の描画は固有のバリデータを持たない別ビューにすぎない。
  表から △ は消えた。

## [0.32.2] - 2026-08-28

`/architect:design-aggregate --auto` を初めて通しで走らせて（`ec-monolith` サンプル — `Order` /
`StockItem` / `Reservation` / `Payment`、不変条件 15 件）見つかった、スキル側の 3 つの穴。

### Fixed
- **同一サービス内の 2 集約書き込みは `local` であり、そう宣言する。** `rules/aggregate-design.md`
  §4 は 2 集約を書くコマンドをすべて `distributed` か `saga` に分類していましたが、カウンタとそれが
  集計する明細行（`StockItem` + `Reservation`）は同一ストア上の 1 ACID トランザクションです。§4 は
  3 つのケースを定め、コマンドは `also_writes` に 2 つ目の集約を宣言し、validator はそれが manifest
  内の別集約であること（自分自身ではない）を検査、文書テンプレートは所有者と再照合を持ちます。
- **1 イベント 1 発行集約。** 2 つの集約が同名イベントを宣言すると違反 — 非所有者のコマンドは
  `none` を発行します。サンプルでは `InventoryReserved` が Inventory の両集約にありました。
- **`STM-` リンクは後に走ったスキルが記録する。** ルートの状態機械が既に存在するとき、
  `design-aggregate --auto` は `state_machine` を自分で埋め、`design-state-machine` が後続する
  場合にしか走らない書き戻しに任せません。

## [0.32.1] - 2026-08-28

0.32.0 のレビューで見つかった 6 件 — いずれも契約の片側にだけ書かれた約束でした。

### Fixed
- `review-data-integrity` が Read Model / CQRS / Event Sourcing 表を読み、表にない集約を「未決」
  として指摘するように（`design-data-layer` が既にそう主張していた）。
- `map-domains` が `Core` の全 `CTX-` の `upstream` に Domain Vision Statement の `VIS-` を書き、
  `adapt-change` と `/product:review` が頼る辺がグラフに実在するように。`/product:review` は
  `VIS-` upstream のない `Core` を指摘。
- `/product:review` が Bounded Context Canvas を検査（9 部すべて、再実行で描き直した `CTX-` は
  記録された決定であること）— Canvas 節が主張していたとおりに。
- `design-scalardb` / `design-data-layer` が `reports/04_quality/nfr.md` を任意の前提として列挙し、
  純 architect 経路のフォールバックを明記（本文だけで名指ししていた）。
- DDD カバレッジの成果物チェックは SKILL.md・manifest・出力ツリーのみを宣言と数える — rule が
  パスに言及しているだけでは「宣言済み」にならない。
- `generate-test-specs` の Related Skills から `generate-scalardb-code` の重複行を削除。

## [0.32.0] - 2026-08-28

### Added
- **集約ごとの Read Model / CQRS / Event Sourcing 採否**（#27）。`design-scalardb` と
  `design-data-layer` が集約ごとに 1 行 — リードモデル、CQRS、イベントソーシング、理由、コスト — を
  記録し、既定は「どちらも採用しない」。`review-scalardb` は行が無い集約を「未決」と読みます。
  `rules/scalardb-schema-design.md` に Event Store パターン（集約 id + sequence を OCC スコープとする
  イベント表、N 件ごとのスナップショット、冪等なプロジェクション）を追加。
- **Bounded Context Canvas**（#28）。product の `bounded-contexts.md` と architect の
  `bounded-contexts-redesign.md` の全コンテキストを同じ 9 部構成の Canvas で記述し、`CTX-` を
  handoff をまたいで部位ごとに比較可能に。`review-consistency` が完全性と id の継続を検査。
- **Domain Vision Statement**（#30）。`define-vision` がコアドメインを名指しする 1 段落を独自の
  `VIS-` 付きで書き、`map-domains` は全 `Core` 分類の upstream としてそれを引用、名指しされていない
  Core は指摘として挙げます。
- **`docs/ddd-coverage.md`**（+ `_ja`）（#31）。DDD 手法カバレッジ表をリポジトリで保守。
  `tools/docs_consistency.test.py` が、登録済みコマンドと宣言済み成果物パスのみを挙げていること、
  両言語のコマンド集合と行数が一致することを検証。
- **集約の不変条件からのプロパティベーステスト**（#29）。`generate-test-specs` は
  `aggregate-manifest.json` の不変条件ごとに、positive / negative の具体例テストと 1 つのプロパティ
  テスト — 値オブジェクトごとに検証規則を守る arbitrary、それらから合成した集約ジェネレータ、
  `violated_by` の各コマンドの適用、「不変条件が成り立つか、コマンドが拒否されるか」の 2 択のみ —
  を `reports/07_test-specs/property-test-specs.md` に仕様化します。`generate-scalardb-code` はこれを
  jqwik のプロパティとして `src/test/java/**/domain/` にルート駆動で出力し、jqwik は他の依存と同じく
  lookup で pin します。品質ゲートの stage 2 は宣言された全不変条件にプロパティテストがあることを
  要求し、covered / declared とプロパティごとの試行数を記録。`verify-implementation --gate` は両者を
  突合し、未カバーの不変条件で stage を失敗させます。

## [0.31.0] - 2026-08-28

DDD 手法カバレッジのレビューで見つかった、パイプライン*前半*の 3 つの穴を埋めました。境界づけられた
コンテキストとスキーマの間にある戦術モデル、フィーチャーとテストの間にある具体例、そして成果物が
信頼できないときに境界を見つける協調的な探索です。

### Added
- **`/architect:design-aggregate`**（#24）。`redesign` と `design-state-machine` の間の新しい任意
  設計フェーズ。集約ごとに、ルート・内部エンティティ・値オブジェクト・両分岐の具体例を伴う不変条件・
  アクター/整合性クラス/発行イベントを持つコマンド・ファクトリ・仕様・ルートごとのリポジトリを、
  `reports/03_design/aggregates/aggregate-manifest.json`（`AGG-` ID）として出力します。
  `rules/aggregate-design.md` が「何が集約に値するか」「7 つの整形規則」「1 コマンド = 1 集約 = 1
  トランザクション」を定め、`tools/lib/aggregate_manifest.py` が規則を機械検証し、
  `aggregate_manifest.test.py`（32 checks）が検証器を守ります。`design-state-machine` は Stage 1 の
  候補をこの集約一覧から取り、`design-scalardb` / `design-data-layer`・`design-api`・
  `design-implementation`・`generate-test-specs`・`review-consistency`・`report` がマニフェストを
  読みます。
- **`/product:example-map`**（#25）。`define-features` と Gherkin の間で行うフィーチャーごとの
  Example Mapping。業務ルール（`RULE-`）、境界の両側を示す具体例（`EX-`）、セッションで決められ
  なかった問いを共有ストアの `OQ-` として記録します。`rules/product/example-mapping.md` が 4 種の
  カード・収集元・セッションの規律を定めます。`generate-test-specs` は `RULE-`/`EX-` を
  `Rule:`/`Scenario:` に、`export-backlog` は受入基準に、`design-aggregate` は不変条件の候補に、
  `define-requirements` は FR の受入基準に変換します。`ux-to-spec` と `full` プロファイルに含まれます。
- **`--mode=event-storming`**（#26）を `/product:map-domains`（Big Picture: イベント時系列、
  境界候補としての pivotal event、`OQ-` としての hotspot、`event-timeline.md` へのセッション記録）と
  両 `create-domain-story`（Process Modeling: ステップごとの event / command / actor / read model /
  policy を Process Model 節として記述）に追加。モードが変えるのはモデルの見つけ方であって書かれる
  ものではありません — 同じ成果物、同じ `CTX-`/`STORY-` ID、二重の台帳なし。
  `rules/product/event-storming.md`。`--auto` では拒否されます。

### Changed
- 登録コマンド 106（従来 104）。architect コアパイプライン 27 フェーズ、product 28 スキル。
- **実行されなかった任意の依存はブロックしない。** `design-state-machine` は `design-aggregate` に
  依存する（順序と無効化のため）ようになりましたが、`tools/lib/pipeline_status_data.py` は
  `pending` のままの任意上流を「待機中」と報告しません — 実行中または失敗時のみブロックし、再実行
  時は下流を stale にします。`/architect:pipeline` にも同じ規則を明記。
- 2 つの設計マニフェスト検証器は `tools/lib/manifest_common.py`（文書検査・サイズ上限・整合性語彙・
  読み込み/報告の枠）を共有し、コピーを持ちません。

## [0.30.2] - 2026-08-28

`/architect:design-state-machine` を初めて実案件相当（`ec-monolith` サンプルの `Order` 集約、
7 ステージ通し）で走らせて見つかった、スキル側の 2 つの穴を埋めました。

### Added
- **生成イベントをモデル化。** 集約を生み出すコマンド（`place` / `open` / `register`）は、ガードと
  アクターを持つが `from` 状態を持たないイベントです。ガードが偽なら「集約が生まれない」のであって
  「取消済みになる」のではなく、既存の集約に届く唯一の経路は同一リクエストの再配信です。したがって
  行列のその列は API の冪等性契約だけで決まります（操作が再送を返すなら `ignore`、`allow` は
  あり得ない）。`rules/state-modeling.md` §2 に明記し、Stage 3 は質問の前に契約を引き、
  文書テンプレートに `[*]` 行を置きました。
- **競合表。** Stage 5 は、異なるアクターが同一集約に対して発火し得る遷移の組ごとに 1 行 —
  オーケストレータ対回復ワーカー、リクエスト経路対掃除ワーカー、同一キーの 2 クライアント — を作り、
  勝者と敗者の振る舞いを記します。トランザクション設計から先に解決し、そこが沈黙している組だけを
  質問します。テンプレートに表を置き、規則（§5）は「行のない組は誰も設計していない競合」と述べます。

## [0.30.1] - 2026-08-27

0.30.0 を公開当日にレビューして見つかった4件の修正です。1件は実行時に必ず失敗するもので、
残り3件は散文の主張とバリデータの実装との矛盾でした。

### Fixed
- **状態機械バリデータをプラグインルートから解決。** `design-state-machine` と `review-consistency`
  が `python3 tools/lib/state_machine_manifest.py` と呼んでいましたが、このパスは本リポジトリに
  しか存在せず、利用者がスキルを動かす場所にはありません。他のツール呼び出しスキルと同様に
  `${CLAUDE_PLUGIN_ROOT}/tools/lib/…` を使うようにしました。契約テストはリポジトリ相対で
  走るため、これを捕捉できませんでした。
- **規則5の「ガードの else 分岐は行列のセル」という主張を撤回。** 行列は `(state, event)`
  につき1セルで、そのセルは `allow` です — そこではイベント自体は合法で、ガードは合法/違法
  ではなく結果を選ぶものだからです。else 分岐は遷移側の `else` に置きます。バリデータは
  もともとそう実装されていました。
- **遷移の `idempotency` を `ignore` | `reject` に限定し、意味を一つに。** `allow` は受理されて
  いましたが意味がありませんでした。コミット済み遷移の再発火は `(to, event)` 行列セルの決定で
  あり、遷移の決定ではないからです。このフィールドは**同一リクエストの再配信**（同じキー、
  再送メッセージ）への判定です — 元の結果を返すか、キー再利用を報告するか。
  `rules/state-modeling.md` §4 に区別を明記し、バリデータは `allow` を拒否します。
- **`/architect:pipeline` が `analyze-data-model` を対話駆動と呼ばなくなりました。** 対話モードも
  `--auto` もありません。optional は「失敗にせず省略可能」の意味で、`--auto` を取るのは
  `create-domain-story` と `design-state-machine` だけです。

### Changed
- manifest のフィールド契約に、バリデータとテンプレートが既に使っていた `states[].kind` と
  `matrix[].response` を記載。

## [0.30.0] - 2026-08-27

スキル1本と、それを意味あるものにする配線です。設計パイプラインがこれまで暗黙に決めていた
ライフサイクルを、状態遷移モデリングとして明示的に扱えるようにしました。
**103 スラッシュコマンド → 104。**

### Added
- **`/architect:design-state-machine`（opus）— 状態遷移モデリング。** 散文の設計書が決して精密には
  述べない事柄を、対話で構築する任意の設計フェーズです。ライフサイクルを持つアグリゲートごとに、
  状態とその不変条件、状態間のイベントとガード付き遷移、そして**空欄のない状態×イベント行列**を
  作ります。残りの組み合わせは実行時に決まるのに任せず、`reject` / `ignore` / `defer` のいずれかを
  設計時に決めます。各遷移はアクター・整合性クラス（`local` / `distributed` / `saga`）・冪等性の
  判定を必ず持ちます。遷移はトランザクションであり、その外側で評価したガードはコメント付きの
  競合状態でしかないからです。`--auto` は既存レポートから非対話でモデルを導出し、仮定した
  セルを明示します。manifest には `redesign` の後の任意フェーズとして登録し、`STM-`
  トレーサビリティノードを発行します。
- **`rules/state-modeling.md`** — スキルが進行させる作法です。何が状態機械に値し何が値しないか、
  5つの要素型、7つの整合性規則、4種類の行列判定、楽観的並行性制御下での並行性契約、巻き戻し
  ではなく実在の状態としての補償、スイーパが駆動する時間遷移、状態カラムと遷移履歴、そして
  下流の各スキルがモデルから何を受け取るか。
- **`tools/lib/state_machine_manifest.py` と契約テスト（29チェック）。**
  `reports/03_design/state-machines/state-machine-manifest.json` が正であり Markdown はその射影
  なので、7つの規則は散文任せにせず機械検査します。初期状態はちょうど1つ、全状態が到達可能、
  宣言なきデッドエンドの禁止、`(state, event)` を共有する遷移は明示された相異なるガードを必須、
  ガード付き遷移は else 分岐を宣言、全遷移にアクターと整合性クラス、行列に未決セルなし・遷移と
  矛盾するセルなし。各テストケースは「読む分には筋が通っているが誤っている」モデルです。

### Changed
- **これまで暗黙に決めていたフェーズへモデルを供給。** `design-scalardb` と `design-data-layer` は
  状態カラム・その OCC 範囲・履歴の保存先・遷移ごとの整合性クラスを受け取り、`design-api` は
  遷移を操作に、`reject` セルを登録済み problem type に、`ignore` セルを冪等性契約に変換します。
  `generate-test-specs` には State Transition Coverage 節が加わり、網羅を測定可能にします
  （全 `allow` の発火、全ガードの両分岐、全 `reject` が契約どおりのエラー、全 `ignore` の再送）。
  `review-consistency` はバリデータを実行し、設計文書がモデルと今も一致しているか、状態名・
  イベント名がユビキタス言語にあるかを検査します。
- **`/architect:start` が `redesign` 後に状態遷移モデリングを提案**します（ドメインストーリーの
  質問と同時）。ライフサイクルの根拠を持つアグリゲートが1つもない場合は、黙って省略せず理由を
  述べて省きます。`/architect:pipeline` には `optional: true` フェーズの扱いを初めて明記しました。
  非対話モードで実行するか、根拠がなければ理由を `summary` に入れて `skipped` と記録し、
  何もないところから文書を作らない。

## [0.29.0] - 2026-08-19

4つ目のプラグイン **infra** を追加しました。独立していた `infra-design` プラグインから
マルチクラウド インフラエージェントとその知識バンドルを本リポジトリへ取り込み、
本リポジトリの規約に合わせて英語化し、契約テストに接続しています。
コーパスは 99 スラッシュコマンドから 103 になりました。

### Added
- **`infra` プラグイン（4コマンド）。** `/infra:start`（sonnet）はトリアージです。知識バンドルを
  解決し、文書の鮮度を確認し、対象環境と対象クラウドを確定したうえで、`/infra:design`（opus）、
  `/infra:implement`（sonnet）、`/infra:review`（opus）へ委譲します。委譲時にこの4点は確定済み
  なので、モード側が同じことを再確認することはありません。スキルは product と同様に
  `skills/infra/` 配下へ入れ子で配置しています。
- **`okf-k8s-tf` 知識バンドルを `knowledge/okf-k8s-tf/` に同梱。** Terraform / Kubernetes / Helm /
  Kustomize / Argo CD / GitLab CI/CD / Docker+Cosign / Vault / External Secrets /
  Prometheus・Grafana / Kyverno を扱う OKF v0.2 文書23本です。submodule ではなく実体を同梱して
  いるのは、取得元リポジトリが**削除された**ためです。リモートは存在せず、ここにあるコピーが
  正本です。取り込み経路と、バンドルの「対象実装」区分が対象としている2コミットは
  `knowledge/OKF-K8S-TF-PROVENANCE.md` に記録しています。
- **`rules/okf-k8s-tf-bundle.md`** — 利用手順です。解決順、話題→文書の対応表、出力で混ぜては
  ならない3区分（対象実装=事実、設計指針=出典付きの推奨、確認事項=未解決）、引用記法、
  `stale_after` による鮮度、情報源の優先順位。`security/kyverno.md` の期限が他より短いのは、
  Kyverno v1.20 が `kyverno.io/v1 ClusterPolicy` の削除を計画しているためです。
- **`rules/infra/environments.md` と `rules/infra/multi-cloud.md`** — スキルが助言ではなく
  強制する2つの前提です。環境ルールが持つ被覆の非対称性がこのプラグインの誠実さの核心で、
  `local` はバンドルに一切記載がなく、`production` には**実装事実がありません**。この2つを
  `test` / `staging` と同じ確信度で語らず、そう明記します。マルチクラウドルールは L1〜L4 の
  移植性境界、クラウド対応表、非対称性（Karpenter は AWS 専用、auto-unseal KMS は3クラウドで
  権限モデルが異なる）を持ちます。
- **`templates/infra/{design-doc,env-matrix,adr,review-report}.md`** — 成果物の型です。
  `reports/` 配下に書かれるものにフックが要求する `schema_version` フロントマターの
  ブロックを、それぞれが提供します。
- **`skills/infra/infra-contract.test.py`** — 新しい散文が述べるだけで他に担保のなかった契約を
  35 チェックで検証します。ルールの解決順が `update-okf-bundle.sh` の実装と一致すること、
  対応表が挙げる文書がすべて実在し**かつ**バンドルの全文書が対応表から到達可能であること、
  23本すべてで `stale_after` がパースでき Kyverno が最短のままであること、4スキルのモデルが
  ルーターのモデル方針表と一致すること、名前を挙げたテンプレートがフロントマターを持つこと。
- **`docs/infrastructure.md`**（+ `_ja`）— 使い方ガイド。セットアップ、強制される4つの前提、
  実行の流れ、architect のインフラスキルとの境界。

### Changed
- **`tools/update-okf-bundle.sh` が `--bundle=scalardb|k8s-tf` を受け取ります。** 既定は
  `scalardb` で挙動は変わりません。`k8s-tf` は同梱バンドルを解決し、`update` は失敗でも
  無言の no-op でもなく「リモートがない」ことを報告します。更新できないバンドルは、
  更新を求められたその場でそう言うべきです。
- **`/architect:update-knowledge` に `--bundle=<name>`** を追加し、どちらのバンドルにも
  到達できるようにしました。あわせて、`knowledge/` 配下はいずれも編集禁止であることを
  明記しています。特に同梱側は、上流のない情報源を編集すると、引用可能な文書が
  検証不能なローカルの散文に変わってしまいます。
- **`/infra:*` の出力先は `reports/08_infrastructure/`**（`work/pipeline-progress.json` が
  ある場合。ない場合は対象リポジトリの `docs/infra/`）。`reports/` 配下に置くことで、
  フロントマターと Mermaid の検証フックの対象に入ります。`templates/output-structure.md` に
  このディレクトリを追記しました（既に書き込んでいた architect スキルの分を含みます）。
- **`tools/docs_consistency.test.py` の分割は8グループから9グループへ。** プラグイン1つが
  1グループです。行を足さなければ、分割は4コマンドを黙って取りこぼしていました。
  `OTHER_TOOLS` にもスキル本文に登場するインフラ CLI を追加しています。
- **`tools/omnigent/load-skill.sh` が `infra:<name>` を解決**し、名前空間を独立して一覧します。
  `infra` は `design` / `implement` / `review` / `start` という一般語と同形の名前を使うため、
  プレフィックスなしの `<name>` が `skills/infra/` に解決されることはありません。
- CLAUDE.md、README.md、AGENTS.md、OMNIGENT.md、両言語のスキルカタログを4プラグイン・
  103コマンドに更新し、新プラグインが重複する architect 側3スキルとの境界を明記しました。
  `design-infrastructure`（論理と具体）、`generate-infra-code`（`generated/` と実在の
  インフラリポジトリ）、`review-operations`（設計書とコード）。

### Notes
- infra スキルはパイプライン**ではありません**。マニフェストを持たず、`/architect:pipeline` から
  実行されず、ステータスダッシュボードにも現れません。`work/pipeline-progress.json` に
  フェーズエントリを書きません。
- 取り込み元はすべて日本語でした。SKILL.md・ルール・テンプレートはリポジトリの規約に従い
  英語へ翻訳しています。バンドル自体は**翻訳していません**。外部から取り込んだ情報源であり、
  書き換えれば、それが引用している当の情報源ではなくなるためです。

## [0.28.1] - 2026-08-18

主題が 1 つの正確性リリースです。本ツールキットは「ScalarDB のアプリケーション主導 2PC API は 3.19
で非推奨である」と全プロジェクトに伝えていましたが、これは事実ではありませんでした。この誤りは、
`samples/ec-monolith` の設計に対してツールキット自身のレビュースキルを走らせた際に検出されたもので、
その時点で既に設計判断を 1 つ動かしていました。

### Fixed
- **ScalarDB 3.19 の 2PC 非推奨という主張を、伝播していた 5 箇所すべてから撤回。**
  `rules/scalardb-2pc-patterns.md` は `TwoPhaseCommitTransactionManager`・
  `TwoPhaseCommitTransaction`・`getTwoPhaseCommitTransactionManager()` が 3.19 以降 `@Deprecated`
  であると記載していました。ピン留めした OKF バンドルの記述は逆で、
  `products/scalardb/3.19/two-phase-commit-transactions.md` は Community / Enterprise Standard /
  Enterprise Premium の全エディションで `status: stable`、v3.19.0 のリリースノートに非推奨の記載は
  なく、`scalardb-samples/microservice-transaction-sample` は現在もこの API を使用しています。
  `rules/okf-knowledge-bundle.md` §5 の優先順位ではバージョン固定バンドルがローカル要約に優先する
  ため、誤っていたのは要約の側です。「アプリケーション主導 2PC はもはや *推奨既定ではない*（共有
  クラスタと Global Transaction API が先に来る）」という正しい記述は維持しています。
- **2PC コードに対する `@SuppressWarnings("deprecation")` の要求を撤廃。**
  `skills/generate-scalardb-code/SKILL.md` と 2 つの 2PC テンプレート
  （`skills/common/references/code-patterns/{core,cluster}-crud-2pc.md`）は、2PC API を使う際に
  逸脱記録と抑制アノテーションを必須としていました。この義務は偽の前提の上にのみ成立していたため、
  生成されたプロジェクトは存在しない非推奨に対する抑制を抱え込む状態でした。**非推奨チェック自体は
  必須のまま**残し（解決済み jar への `javap`、または実際に対象とするリリースのピン留めドキュメント
  で検証する）、決め打ちの答えだけを削除しています。
- **`rules/api-error-standard.md` がアクセサ選択の根拠に偽の主張を使わないよう修正。**
  推奨は `TransactionException#getTransactionId()` のまま変更ありません（3.19 バンドルの
  `scalardb-sql/sql-api-guide.md` が記載しているため）。撤回したのは「`getUnknownTransactionId()`
  は 2PC 面の非推奨に伴い `@Deprecated`」という根拠部分です。このアクセサの状態はバンドルからは
  **どちらとも判定できない**ため（javadoc はバンドルに含まれず、識別子が 3.19 の文書に一度も登場
  しない）、本ファイルは状態について何も主張せず、リリースごとの javadoc 検証を求める形に改めました。
  「非推奨ではない」と断定することは、符号を反転させて元の誤りを繰り返すことに等しいためです。

### Notes
- 下方の v0.27.0 エントリは当時出荷した内容の記録として残しており、書き換えていません。履歴は改変
  しない方針です。
- 検出元は `/architect:review-scalardb`（指摘 SDB-101）。`okf-knowledge-bundle` の優先順位規則が
  設計どおり機能した事例で、ピン留めバンドルに接地したスキルがローカル要約と矛盾し、バンドルが
  優先されました。

## [0.28.0] - 2026-08-17

ドキュメント整合性のリリースです。`CLAUDE.md` のレビューで v0.26.0 の GraphQL 対応が反映しきれて
いないことが判明し、それを手で直す過程で本質的な問題が露呈しました — コマンド一覧が 3 箇所に存在し
ながら整合を検査するものが何も無く、リポジトリの 10 本の契約スイートはどこでも自動実行されず、誰かが
思い出したときだけ走っていました。両方を塞ぎます。

### Added
- **ようやく CI — `.github/workflows/contracts.yml`。** すべての契約スイートが push と pull request
  で実行されます。`rules/ai-code-quality-gate.md` は以前から「強制されるのは CI 側であり、チェック
  リストとしてしか存在しないゲートこそこの文書が排除しようとしている弱点だ」と述べており、リポジトリ
  は自身のルールに違反していました。初回実行がいきなり実在の欠陥を検出しています（修正の項を参照）。
- **`tools/run-tests.sh` — 全スイートを 1 コマンドで。** スイートを**探索**します（ツリー内の
  `*.test.py` / `*.test.sh`）。新しいスイートが CI からもローカル実行からも黙って漏れることがありま
  せん。`-v` で各スイートの出力をそのまま流し、部分一致の引数で 1 本だけ実行できます。macOS の
  システムシェルには `mapfile` が無いため bash 3.2 と 5.x の双方で動作します。
- **`tools/docs_consistency.test.py` — ドキュメント分割を守る 30 チェック。** 両カタログが登録済み
  99 コマンドすべてを記述していること、署名ブロックが各 `SKILL.md` と一致すること（散文が捏造した
  フラグ・欠落・表記揺れを拒否 — `--skip-{phase}` は `--skip-<phase>` ではない）、スキルが自身に
  ついて文書化したフラグがすべて提示されていること、シェルツールをラップするスキルではそのツールが
  拒否するフラグを載せていないこと、どこにも帰属不明のフラグ言及が無いこと、`CLAUDE.md` と
  `README.md` のグループ表がグループ単位でレジストリと一致すること、拡張ティアと codegen の記述が
  `EXTENSION_PHASES` / `CODEGEN_PHASES` と等しいこと、`AGENTS.md` が全スキルを把握していること、
  カタログへのポインタが `@` インポートされないこと、日本語カタログが行順と各行のモデル階層・
  フラグ・ツール参照を保っていること。各チェックは狙ったドリフトを注入して失敗することを確認済みで、
  失敗しなかった 2 件は「緑のゴム印」にせずチェック側を修正しました。
- **`docs/skill-reference.md` / `_ja` に「呼び出しシグネチャ」節**を追加し、99 コマンド全部を収録。
  各 `SKILL.md` から抽出し、ラップ先ツールの引数パーサと突き合わせています。

### Changed
- **`CLAUDE.md` はカタログではなく地図に。** 2,634 語の Command Reference（`README.md` と
  `docs/skill-reference.md` が既に持っていた一覧の 3 つ目の写し）を、99 コマンドを分割する 8 行の
  グループ表とカタログへのポインタに置換。テストスイートを説明していた 651 語の 1 文はテーブルに。
  ファイルは 5,324 語から 3,559 語に、`@` インポートを含む常時ロード量は 15,561 語から
  12,276 語に減少しました。ポインタに `@` を付けていないのは意図的です — `@` パスは毎セッション
  に取り込まれるため、付ければこの変更は差し引きマイナスになります。
- **`README.md` の Commands** も同じグループ表とリンクに。カタログは 1 ファイル＋その翻訳 1 本に
  一本化され、重複した 3 つの一覧はなくなりました。

### Fixed
- **ナレッジバンドルの欠如を設計判断の誤りとして報告しなくなりました。**
  `tools/validate-api-style-decisions.py` は OKF 参照を `if okf_root:` で守っていましたが、これは
  submodule が取得済みかどうかに関係なくパス文字列が存在すれば真になります。`--recurse-submodules`
  なしでクローンした環境では、妥当な判断に対して `native.pinned_release: ScalarDB GraphQL is not
  resolved in pinned OKF line` を報告していました。バンドルが実在するときだけ検査し、無い場合は
  不在のパスと取得方法を注記します — スキップしたことは必ず報告し、黙って飛ばしません。
- **自身のフラグを申告しきれていなかった frontmatter。** `/architect:pipeline` は `--analyze-only`
  を本文に定義しながらどのサマリーにも載せておらず `--no-scalardb` も欠落、
  `/product:generate-frontend` は動作を説明済みの `--confirm-versions` / `--no-confirm-versions` /
  `--refresh-versions` を欠落、`/architect:report-status` は `--view` と `--exec` を、
  `/product:report-status` は `--exec` を欠落していました（いずれも `tools/nexus-status.sh` は受理）。
- **`AGENTS.md` に `generate-api-code`・`generate-contract-tests`・`verify-implementation`・
  `review-api-security`・`estimate-token-cost` が未記載**でした。`CLAUDE.md` がコマンド列挙を
  やめた結果、Codex 経路ではこの 5 つがどこにも記載されない状態になっていました。
- **v0.26.0 以前からの `CLAUDE.md` のドリフト**: Code Generation ビューが `CODEGEN_PHASES` の 7
  フェーズ中 3 つしか挙げていない、「残りの architect スキル」がマニフェスト外 36 個のうち 19 個
  しか列挙せずバックログ・移行・状態系までパイプラインが実行するかのように読める、依存グラフに
  必須フェーズ `map-domains` が無い、ルール索引に GraphQL 系 3 本と product ルール群が無い、
  スキル数（~90）と product のモデル内訳（`report-status` が未計上）が古い、「フラット な
  `skills/` ツリー」の記述が意図的に未登録の移行サブスキル 10 個を無視している。
- **`README.md` の見出し数値**（95 スキル / architect 57 → 99 / 61）と、4 つあるダッシュボード
  ビューを 2 つと説明していた記述。日本語カタログの `report-status` 行にも同じ 2 ビューの記述が
  残っていました。

## [0.27.1] - 2026-08-12

### Fixed
- **GraphQL 設計の完了判定が、選択された全 surface を検証するようになりました。** 検証済みの設計
  manifest を唯一の完了証跡とし、GraphQL/hybrid の canonical surface との完全一致、surface ごとの
  一意で空でない SDL と必須設計成果物への参照、孤立スキーマがないことを要求します。複数サービスの
  うち 1 サービスだけを設計しても、GraphQL フェーズは完了になりません。
- **ScalarDB ネイティブ GraphQL の例外公開に、解決可能な証跡を必須化しました。** 人による承認は
  承認者と日時を持つ承認記録へ解決され、製品・リリース・エディションは検証済みプロジェクト決定と
  ピン留め OKF リリース系列に一致し、認証・認可・監査・クエリ制限・ネットワーク分離の証跡は
  プロジェクト内のファイルと任意 anchor へ解決されなければなりません。進捗再計算にも同じ検証を
  適用し、架空の識別子による設計完了の迂回を防ぎます。
- **API スタイルレポートの生成を有界かつ atomic にしました。** 入力バイト数、ネスト深度、surface
  数、collection サイズ、出力バイト数に上限を設けました。隣接一時ファイルへの生成完了後に atomic
  置換するため、検証・生成・書き込みの失敗時にも以前の有効なレポートを保持します。

## [0.27.0] - 2026-08-12

初のフルパイプライン参照実行（EC 注文システムで CRUD / アプリ駆動 2PC / Saga / TCC / GraphQL を
ScalarDB 3.19 上で一気通貫）から抽出したガードレールです。以下の各項目は、その実行で実際に発生した
欠陥クラス — critical レビュー指摘 4 件・サービスごとのコード生成の場当たり対応・契約ギャップ 3 件 —
を符号化したもので、次のプロジェクトではレビュー段階ではなく**設計段階で**止まります。

### Added
- **`tools/validate-cross-references.py` — 成果物横断の機械リント**を新設し、`design-api` と
  `design-scalardb` の完了条件に組み込みました。検査は 5 種: スキーマ文書のテーブル数宣言 vs 実際の
  定義数 / 手書きの操作総数 vs OpenAPI 実測 / OpenAPI で使用されているのにレジストリにない
  problem-type slug（および example の status 不整合）/ 同一ファイル内に見出しが存在しない裸の
  §参照 / namespace 名の単複ゆれ（"order" vs "orders"）。参照プロジェクトで実証済み — 実残存 19 件を
  検出後クリーン、バグ再注入の回帰テストも実施。
- **`design-scalardb` に Saga / TCC 設計チェックリスト**（該当プロセスがある場合は必須）。Saga は
  「起点トランザクションと同一 Tx での永続的起動 / 非終了 Saga の列挙インデックス / リース付き回復
  ワーカー / ピボット定義 / EXECUTED のみ抑止するべき等ガード」の 5 点、TCC・期限つき状態は
  「スイーパーのリース排他 / チェックポイント追いつき / クロックスキュー猶予 / Tx 内期限競合」の
  4 点。いずれも暗黙のままにした一度目に blocker〜major 指摘になった項目です。
- **`design-api` の Contract Verifiability チェックリストにリプレイ認可項目を追加。** クライアント
  指定のべき等/リプレイキーを持つ全操作は、リプレイ分岐の所有権述語（他者キー → 404）と
  プリンシパルスコープの記録テーブル（スキーマ相互参照付き）を宣言し、ScalarDB へ書き込む全サービスの
  OpenAPI は `transaction-status-unknown` を宣言します。
- **`design-implementation` に「Repository Exception Strategy」節を新設** — 非チェックラッパ +
  リトライテンプレートでの一点分類というプロジェクト全体の伝播戦略を設計側で規定し、コード生成器ごとの
  個別発明を終わらせます。
- **`generate-scalardb-code` に必須の deprecation チェック** — 設計がコミットする全 ScalarDB API を
  解決済みアーティファクト（javap）またはピン留めリリースノートで照合。意図的な非推奨 API 使用には
  逸脱記録・最小スコープの `@SuppressWarnings`・移行注記を義務化。
- **`review-synthesizer` に Step 5「改訂伝播チェック」** — 文書改訂で解消された指摘は、撤回された
  主張を全成果物（OpenAPI YAML・`.graphqls` 含む）で grep して残骸ゼロを確認してはじめて解消扱い。

### Fixed
- **`rules/scalardb-2pc-patterns.md` が 3.19 に対して陳腐化しており、実際に誤設計を一度生みました
  （SDB-101）。**「Validate Is Conditional」を「Validate Is Version-Dependent」に書き換え: 3.19+ では
  `serializable_strategy` キーが存在せず、SERIALIZABLE なら `validate()` が必須。省略にはバージョン
  ピン付き OKF 引用を要求します。方式 3 の行には、3.19+ でアプリ駆動 2PC API 一式が `@Deprecated` で
  ある事実と、意図的採用時に必要な記録も明記しました。
- **`rules/api-error-standard.md` §3.1** が `getUnknownTransactionId()` を無条件に指示しなくなりました
  — 3.19 では @Deprecated であり、継承された `getTransactionId()` が正。ピン留めリリースに応じて
  選択する規則に変更。
- **`code-patterns/{core,cluster}-crud-2pc.md`** に deprecation チェック必須の警告を追加し、core
  テンプレートの「validate() は SERIALIZABLE + EXTRA_READ のみ」をバージョン依存の記述に修正。

## [0.26.0] - 2026-08-11

### Added
- **Spring for GraphQL を第一級の API スタイルとして追加 — `/architect:design-graphql` と
  `/architect:generate-graphql-code`。** これまでパイプラインは仕様書に GraphQL と書くことはできても、
  それを**検証可能な契約**にする仕組みを持っていませんでした。REST には `operationId` の束縛・契約マップ・
  実行可能テスト・適合性検査があるのに、GraphQL 面は散文に落ちていたということです。GraphQL も同じ機構に
  乗り、結合キーだけが固有になります — フィールド座標 `<parentType>.<fieldName>` が resolver に 1:1 で
  束縛され、`api-contract-map.json` は REST エントリと並べて `protocol: graphql` を持ち、
  `verify-implementation` はマップの主張を信用せず**ソースから** resolver インベントリを導出します。
- **API スタイルは「ラベル」ではなく「根拠を伴う決定」になりました。** `design-api` が
  `reports/03_design/api-style-decisions.json` を書きます — 利用者に面する surface ごとに 1 エントリで、
  選択したスタイル、却下した代替案、辿れる要件 ID、セキュリティ／トランザクション／実行モデルを
  **個別のフィールド**として記録します。`api-style-decisions.md` は生成される投影であり、生成元 JSON の
  `source_sha256` を持ちます。手で書くことも、決定の情報源として読むこともありません。
  `tools/validate-api-style-decisions.py` が検証とレンダリングを担い、検証エラーはフェーズを止めます。
- **データベースが API スタイルを決めることはなくなりました。** `rules/api-style-selection.md` により、
  選択は利用者側の多様性・操作の性質・キャッシュ・ガバナンス・運用準備で決まり、`access_surface`・
  `application_framework`・`data_access`・`transaction` を**別々に**記録することが必須になります。
  「ScalarDB を使っているから」は GraphQL を公開する理由にならず、この 2 つの判断が 1 つに潰れていたためです。
- **ScalarDB ネイティブ GraphQL と Spring for GraphQL アプリケーション API を、脅威面の異なる別製品として
  扱います。** ネイティブインタフェースの公開には `approved:<decision-id>`、OKF バンドルで確認した
  製品／リリース／エディションのピン留め、そして 5 つの統制（認証・認可・監査・クエリ制限・ネットワーク分離）
  すべての参照エビデンスが必要です。**散文による承認は承認ではありません** — 構造化フィールドを欠いた
  外部公開に対し、`review-api-security` は **critical** を上げます。
- `rules/graphql-contract-fidelity.md` と `rules/graphql-security-checks.md` を追加 — SDL の nullability と
  スキーマ進化のルール、`errors[].extensions.type` によるエラー伝達、および GraphQL 固有のセキュリティ検査
  （ネストフィールドの認可、テナント単位の DataLoader キャッシュ分離、depth／complexity／alias／batch の予算、
  Subscription の origin とライフサイクル統制）を既定 severity 付きで規定します。
- `rules/api-error-standard.md` §3.2 — `UnknownTransactionStatusException` の GraphQL 実行契約。これは
  トランスポートエラーではなく**フィールド実行エラー**です。HTTP 200 に登録済み problem type URI を載せ、
  extensions は相互排他の 2 パターン — 冪等キーで保護された mutation は同一キーでのリトライ、保護されて
  いない mutation は「リトライせず突合」。ScalarDB の生トランザクション ID は extensions に出しません。

### Fixed
- **Code Generation ビューが、プロジェクトが選んでいない API スタイルの生成器を提示していました。**
  REST-only プロジェクトで `design-graphql` は正しくスキップされますが、**スキップされた依存は充足扱い**の
  ため `generate-graphql-code` が実行可能になり、次コマンドとして提示されていました。GraphQL-only
  プロジェクトにおける `generate-api-code` も同様です。両者を canonical 決定に条件付けし、読めない決定は
  REST 既定に倒れるのではなく**両方を fail-closed** にしました。
- **拡張ティアはそもそも条件を表現できませんでした。** `EXTENSION_PHASES` を manifest に畳み込む際に
  `conditions=[]` がハードコードされており、フェーズが宣言した条件を黙って捨てていました — ローダーを
  直すまで上記の修正は効きませんでした。現在はすべての拡張フェーズが条件付き可能です。
- canonical 決定から導出した条件が、ダッシュボードが「プロジェクト自身の設定」として表示する `options` に
  混入しなくなりました。また、非 dict の不正な `options` は `dict()` に渡して例外を投げるのではなく
  正規化されます。
- 生成される `api-style-decisions.md` のフロントマターが `rules/output-conventions.md` に準拠しました
  （`schema_version: 1`・`phase`・`input_files`）。`generated_at` は意図的に入れていません — この投影は
  バイト単位で安定であることを assert しており、`source_sha256` がタイムスタンプの近似する対象を
  厳密に同定しているためです。
- バックログダッシュボードが、manifest の初期 `labels` ではなく**トラッカー**から納品ステータスを読むように
  なりました。GitLab / GitHub 側で状態が動いた項目が、エクスポート時のステータスのまま表示されることは
  なくなります。

### Changed
- `design-implementation`・`generate-test-specs`・`generate-contract-tests`・`generate-docs`・
  `review-api-security`・`verify-implementation`・`implement-backlog` が、REST の `operationId` と
  GraphQL のフィールド座標を並列のケースとして記述するようになり、品質ゲートの契約ステージと
  API セキュリティステージも両方を対象にします。契約テストは OpenAPI バリデータではなく、承認された
  トランスポート設計から `GraphQlTester` の種別を選択します。
- `tools/graphql_skills.test.py` が新しい契約を 68 チェックで検証します — 決定スキーマとその fail-closed
  検証、Markdown 投影の決定性とメタ文字エスケープ、外部プロジェクトから実行したときのバリデータの終了コード、
  そして各 canonical 決定がどの生成器を提示／撤回するか。
- セッション作業成果物（`todos/`・`*.local.md`）を追跡対象から外しました。

## [0.25.0] - 2026-08-09

### Added
- **`samples/scalardb-transaction-tests/` — ScalarDB トランザクションのルールを「実行できるテスト」として同梱。**
  本リポジトリのルール 4 件は、0.24.1〜0.24.3 にかけて**テストが落ちたから**書かれた／修正されたものです。
  そのテストはセッションと共に消える一時ディレクトリに置かれていました。ルールが ScalarDB の実挙動を
  正しく記述していることの**唯一の実行可能な証拠**なので、同梱します。`./gradlew integrationTest` で、
  実 ScalarDB **3.19.0** に対する 25 テストが約 10 秒で走ります。SQLite ストレージがインプロセスで動くため、
  起動するコンテナも外部サービスも後片付けもありません。fresh clone からの実行を確認済みです。
- README は各テストクラスを、それが裏付けるルールに対応付けています — `BlindWriteProbeIT` は
  `scalardb-crud-patterns.md` の blind `Put` 挙動に、`TwoPhaseCommitIT` は `scalardb-2pc-patterns.md` の
  「参加者ごとに manager」と「プロトコル違反は unchecked」に、`SagaCompensationIT` は複合クラスタリング
  キーのルールに、`OrderTransactionIT` は `api-error-standard.md` の冪等リプライ認可ルールに。将来の
  ScalarDB アップグレードで前提が崩れた場合、ルールが静かに陳腐化するのではなく**テストが落ちます**。
- 実装を 2 つ、意図的に同梱しています。`ConformingOrderService` は TX-001〜004 を設計どおりに実装し、
  `NonConformingOrderService` はレビューが捕捉すべき違反を含みます。欠陥が検出可能であることをテストが
  assert できるようにするためです。README では後者を**テンプレートではない**と明記し、その存在理由も
  記録しました — 独立レビュアーがこれを読み、認可欠陥とトランザクション欠陥を正しく報告し、
  **書き込みがそもそもコミットできないことには気づかなかった**、という経緯です。

### Changed
- 元になった一時プロジェクトより意図的にスコープを絞りました。Spring・HTTP レイヤー・OpenAPI 契約は
  外してあります。いずれもトランザクションの検証には不要であり、**その不在自体が論点**です — 契約テスト層は
  レスポンスの「形」を検証するもので、構造上ここの挙動には一切到達できません。品質ゲートの stage 3 は
  stage 4 の代わりになりません。
- `CLAUDE.md` に、本スイートが CLI テストセットの外にある理由（依存解決にネットワークが必要）と、
  実行すべきタイミング（ScalarDB のバージョン更新後）を明記しました。

## [0.24.3] - 2026-08-09

### Fixed
- **ScalarDB の API の罠 4 件 — 読むのではなく「実行して」見つけたもの。** 品質ゲートは stage 4 として
  統合テストを挙げ、「設計が要求するトランザクションシナリオ（OCC 競合、2PC 障害、Saga 補償）を含む」と
  規定しています。本リポジトリはこれまで一度もそれを実行していませんでした。今回実行しました — 実 ScalarDB
  **3.19.0** に対する 25 テスト（SQLite ストレージ、インプロセス、コンテナ不要）で、参照トランザクション設計の
  TX-001〜TX-004 を実行しています。以下の欠陥はいずれも契約テストからも独立した静的レビューからも見えず、
  **コードを実行した瞬間に現れました**。
- **先行 `Get` の無い `Put` は INSERT です。** Consensus Commit は「そのトランザクションがレコードを
  読んだか」で insert/update を判別し、読んでいなければ暗黙の `PutIfNotExists` を付けます。したがって
  既存レコードへの blind `Put` は `put()` ではなく **`commit()`** で
  `DB-CORE-20013: The record being prepared already exists` として失敗します。これは**競合エラー**として
  出るため輻輳のように読め、しかもリトライでは決して解消しません。既存の「Put は非推奨」節は代替手段を
  書いていましたが、**何が壊れるか**を書いていませんでした。`scalardb-crud-patterns.md` に挙動表と
  read-before-write ルールを追加し、`verify-implementation` 軸 2 が検査するようにしました。
- **`join(txId)` は呼び出した manager 内で解決されます。** トランザクションを開始した manager 自身に
  対して呼ぶと**同じトランザクション**が返るため、2 回目の `prepare()` が
  `The transaction is not active. Status: PREPARED` で失敗します。本番では各サービスが自前の manager を
  持つため見えません。刺さるのはテストと単一プロセスのプロトタイプで、manager 1 つに変数 2 つ、が自然な
  書き方だからです。その書き方の 2PC テストは **2PC を全く検証していません**。
- **2PC のプロトコル違反は unchecked です。** `prepare()` 前の `commit()` は `IllegalStateException` で
  あって `TransactionException` ではありません。`catch (TransactionException e)` と書いたハンドラは
  これを一切見ないため、未処理の 500 とフレームワークのエラーページとして漏れます — マッピングの穴で
  あると同時に §4 の detail 漏洩問題でもあります。トランザクションの結果ではなくサーバ側の欠陥なので、
  `transaction-failed` ではなく汎用の内部エラーに割り当てます。
- **`clusteringKey(...)` は追加ではなく上書きです。** カラムごとに連鎖させると最後の呼び出しだけが残り、
  実行時に `DB-CORE-10021: The clustering key is not properly specified` で失敗します。複合クラスタリング
  キーは、宣言順に全カラムを載せた**1 つの `Key`** です。

### Changed
- `rules/ai-code-quality-gate.md` に、**stage 4 は stage 3 と 8 では代替できない**理由を明記しました。
  契約テストはレスポンスの「形」を証明し、適合レビューは「コードが設計どおりを述べているか」を証明します。
  どちらも実エンジンに対してトランザクションを実行しません。blind `Put` の欠陥がその実例です — 合法な
  Java で、レビューは通り、コミットできません。
- `generate-test-specs` は、トランザクションシナリオを契約仕様ではなく**統合仕様**に配置するようになり、
  参加者ごとに manager が必要である旨も明記しました。生成される 2PC シナリオが空振りしないためです。

### Verified
通過したシナリオは、主張ではなく**実証**になりました。先に読んで後にコミットしたトランザクションが敗北し
勝者の書き込みが残ること。並行 confirm がシリアライズされ、ちょうど 1 つだけ成功し、敗者は静かに二重適用
せず綺麗に失敗すること。サービス側リトライが解消可能な競合を吸収すること。参加者の `prepare()` が競合すると
全参加者がロールバックし、在庫未確保のまま注文が commit されないこと。部分 prepare が何も残さないこと。
後続ステップ失敗時に Saga が逆順で補償すること。再配送された補償が在庫を水増ししないこと。そして補償を
持たないステップが効果を残すこと — 設計レビューが捕捉すべき欠陥そのものです。

Saga のテストは ScalarDB のローカルトランザクション上で Saga の**パターン**を実行しています。
ScalarDB Saga（製品、3.19.0-alpha.1）そのものではありません。本プロジェクトの依存には含まれていません。

## [0.24.2] - 2026-08-09

### Fixed
- **独立レビュアーが検証層に見つけた 4 件の欠陥。** 0.24.1 の e2e 実行には構造的な弱点が 1 つありました。
  コードを生成したのと同じエージェントがそれを検証していたため、**判断を要する検査**（BOLA 検出、
  トランザクション適合）は実際には一度も試されていませんでした。実 Java 17 / Spring Boot サービスに対する
  2 回の Codex 実行でこれを埋めました。1 回目は `rules/api-security-checks.md` に基づく API セキュリティ
  レビュー、2 回目は 2 つの候補実装（設計どおりのものと、違反を仕込んだもの）に対する**盲検**の
  トランザクション適合レビューです。盲検では仕込んだ違反をすべて検出し、設計に近い方の候補を正しく選び、
  7 つの検査項目のうち「判定不能」は 0 件でした — これが不足していた証拠です。同時に、**設計どおりに
  書いた方**の候補にも 4 件の欠陥を見つけ、うち 2 件はコーディングミスではなく**ルールの穴**でした。
- **冪等リプライ経路は認可経路であり、それをどこにも書いていませんでした。**
  @rules/api-error-standard.md §5 は記録を「どこに書くか」だけを規定し、「誰が読み返せるか」を規定して
  いませんでした。素直に実装すると、まず保存済み記録を確認して早期 return するため、リプライが所有権読み取り
  より**前**に来ます。結果、その早期 return だけが認可のない経路になります。記録が `(tenant_id, key)` キーだと
  さらに悪化し、テナント内の全呼び出し元が読めるため、他人の key と order ID を持つ呼び出し元がその注文の
  結果を読み出せます。本リポジトリ自身の参照実装がまさにこれで、隣には正しい非リプライ経路がありました。
  §5 に明記し、`api-security-checks.md` で **critical** な API1 findings として検査します。あわせて
  「非リプライ経路が正しいことは、リプライ経路について何も証明しない」と警告を追加しました。
- **`verify-implementation` は「分割されたトランザクション」を見て「欠落したトランザクション」を
  見ていませんでした。** 設計は TX-003 が order + inventory + payment に跨ると述べ、実装は order しか
  書いていませんでした。そのコードは綺麗に見えます（1 トランザクション、正しいリトライ、正しい catch 順）。
  そして欠落は、それを起こしたコード自身に何の痕跡も残しません。軸 2 は設計のトランザクションごとの参加者
  リストを読み、各参加者が実際に書かれているかを検査するようになりました。critical 扱いです — システムの
  他の部分と矛盾する状態をコミットするため（在庫を確保しないまま確定した注文）。
- **生成されるインベントリ検証が数え落としていました。** 独立実行は未宣言 operation を 10 件と数え、
  検証は 6 件と報告しました。原因は 2 つで、いずれも `generate-contract-tests` に明記しました。パス変数は
  **位置ベース**で正規化すること（`{id}` と `{orderId}` は同じ「形」であって同じ「パス」ではない）、および
  比較キーは `(method, path)` であること（パスのみで重複排除すると、同一ルートの `GET` と `POST` が 1 件に
  畳まれます）。
- **`UnknownTransactionStatusException` には専用のアクセサがあります。** この例外が定義しているのは
  `getUnknownTransactionId()` です。ScalarDB 3.19 では継承した `getTransactionId()` も同じ値を返すため、
  誤った方でもコンパイルが通りテストも通ります。習慣で使い回さず、pin したリリースに対して解決するようにしました。

### Verified
独立実行は、0.24.1 で修正済みの 2 件（実ルートが到達可能なのに unmapped を空と主張する契約マップ、
メソッドセキュリティ未有効化で無効化された `@PreAuthorize`）を**再発見**しました。あれらがエージェントの
自己採点による産物ではなかったことの裏付けです。違反を仕込んだ候補についても、仕込んだ内容を項目単位で
言い当てました。もっとも重要なのは居心地の悪い方の結果です — **設計と一致していると作者が信じていた実装に
critical 3 件が残っていました。** それこそが `verify-implementation` の存在理由です。

## [0.24.1] - 2026-08-09

### Fixed
- **0.24.0 のパイプラインを初めて実際に通した結果、判明した 6 件の欠陥。** 0.24.0 は契約整合性チェーンを
  一度も実行しないまま出荷していました。Java 17 / Spring Boot 3.2.5 の実サービスに対し
  `design-api` → `design-implementation` → `generate-api-code` → `generate-contract-tests` →
  `verify-implementation --gate` を実行し、ScalarDB 3.19.0 と実際の validator ライブラリでコンパイル・
  テストしたところ、4 箇所が即座に破綻しました。
- **契約マップに scope の概念が無く、自分自身のチェックを通しながらエンドポイントを隠せてしまいました。**
  brownfield ツリー（本ツールキットが対象とするレガシー刷新のケース）では Controller が契約より先に存在し、
  生成パッケージだけを走査した生成器は実ルートが未宣言のまま `handlers_without_spec_operation: []` を
  出力します。実行結果はまさにそれで、**`/api/admin/users` を含む 6 本の到達可能なルート**が契約にも
  マップにも現れませんでした。マップは `scope` と、ツリーから導出した `out_of_scope_handlers` を宣言する
  ようになり、到達可能な全ルートがいずれかのリストで説明されることを必須とします。スコープ外エントリも
  finding として報告されます — この欄は「見落としが許容された」ではなく「見落としが名指しされた」ことの記録です。
- **生成されたインベントリ検証がコードではなく契約マップを読んでいました。** マップが誤っているときにこそ
  通ってしまう — 落ちるべきまさにその場面で。現在はソースツリーから導出して仕様と突き合わせます。
  ルール側にも「マップ単体からカバレッジを結論してはならない」と明記しました。
- **既定の契約テスト座標が存在しませんでした。** Atlassian は同ライブラリを
  `com.atlassian.oai:swagger-request-validator-*` と `com.atlassian.oai:openapi-request-validator-*` の
  両系統で公開しており、MockMvc 連携は `-mockmvc` モジュールです。どちらの系統にも `-spring-mvc` という
  artifact は存在せず、記載どおりに pin すると解決不能な依存になります。
- **同ライブラリの現行 major は Java 21 ビルドで、Java 17 サービスにコンパイルできません**
  （`bad class file … version 65.0 … should be 61.0`）。`2.x` 系が Java 8 baseline で正しい pin です。
  座標解決時にグループディレクトリを列挙し、artifact の JDK baseline をプロジェクトのターゲットリリースと
  照合することを必須にしました — @rules/dependency-versions.md §2 の文字どおりの適用です。
- **契約テストが git-ignore 配下の `reports/` から仕様を読んでいました。** 作者の手元では緑、fresh checkout
  の CI では赤になり、契約ステージが作者以外の全員で失敗します。仕様は
  `src/test/resources/contract/openapi/` に固定してクラスパスから読み込むようになり、
  `verify-implementation` がそのコピーと設計側の原本を比較するため、コピーの陳腐化が不可視のドリフトに
  なりません。
- **`gitleaks detect` が非 git ツリーで「0 commits scanned … no leaks found」と報告し exit 0 を返しました** —
  何も検査していないクリーンスキャンで、ゲートはこれを証跡として記録してしまいます。同じツリーを dir モードで
  走査すると 239 KB を検査して leak を 1 件検出しました。ゲートはステージごとに**カバレッジ**の証跡を要求し、
  カバレッジ 0 は `passed` ではなく `not-configured` として扱います。1 クラスもマッチしないテストフィルタ
  （緑のタスクでありゲートされていないビルド）にも同じ規則が適用されます。
- **`generate-api-code` がコンパイルできないコードを「完了」と報告していました。**
  `@AuthenticationPrincipal Jwt` を使う Controller を出力しながら
  `spring-boot-starter-oauth2-resource-server` を追加していませんでした。現在は自身の出力が要求する依存を
  追加し、コンパイルを実行してからコマンドと exit code を実行サマリに記載します。
- **`verify-implementation` が、宣言された認可制御が「存在する」だけでなく「実際に効いている」かを
  検査するようになりました。** `@PreAuthorize` はコンパイルが通り、制御のように読め、メソッドセキュリティが
  有効化されるまで何もしません。アノテーションとしてしか存在しない認可は finding として報告されます。

### Verified
同じ実行が、正しかった部分も裏づけています。RFC 9457 ハンドラは実 ScalarDB 3.19.0 に対してコンパイルが通り、
`UnknownTransactionStatusException` 分岐は冪等キー保護 operation で 503 + `Retry-After` + `transaction_id`
+ `retry_after_ms` を返します（契約テストで assert・PASS）。非所有オーダーの 404（403 ではない）、レスポンス
からの機密フィールド非露出、スキーマ由来バリデーションの Problem Details + `errors[]` も同様に PASS。
ゲートは stage 1 でコンパイル失敗を、stage 3 でインベントリ欠落を捕捉しており、設計どおりに機能しています。

## [0.24.0] - 2026-08-09

### Added
- **OpenAPI ドキュメントが「レポート」から「強制力のある契約」になりました。** 本ツールキットは API 設計は
  十分に行える一方、そのコードが設計どおりかを判定する手段を持っていませんでした。`design-api` が OpenAPI を
  出力し、`generate-scalardb-code` が Entity・Repository・ドメインサービスを出力する — その間のレイヤーを
  生成するものも検査するものも存在せず、Controller も DTO もバリデーションもエラーハンドラも生成されず、
  コードと設計を突き合わせる工程もありませんでした。AI が書いたコードではここが決定的です。モデルは
  「正しいコード」よりはるかに高い確率で「もっともらしいコード」を生成し、もっともらしいコードは
  レビューを通過してしまうからです。新規ルール 4 本と新規スキル 4 本でこれを塞ぎます。
- `rules/api-contract-fidelity.md` — 仕様ファイルが契約そのもの。コードは契約を超えてはならず、矛盾しても
  ならず、振る舞いを変えるときはまず仕様を変更します。`operationId` が結合キーとしてハンドラと 1:1 で束縛され、
  `reports/06_implementation/api-contract-map.json` に記録されます（`unmapped` 配列は決して省略しません）。
  コードと契約が食い違ったときは**報告し、勝手に整合させません** — `generate-docs` が既に守っている原則と同じです。
- `rules/api-error-standard.md` — RFC 9457 Problem Details を唯一のエラー表現とし、プロジェクトごとの
  problem type レジストリをトレーサビリティグラフや Open Questions ストアと同じ規律で割り当てます。ScalarDB
  例外のマッピングもここに含み、特に影響が大きいのが `UnknownTransactionStatusException` の扱いです。単純な
  500 でも一律の 503 でもありません。commit は成功しているかもしれないため、冪等キーで保護された operation の
  場合**のみ** 503 + `Retry-After`、そうでなければ retry ヒントなしの 500 と「retry せず突合せよ」を明示した
  `detail` を返します。
- `rules/api-security-checks.md` — OWASP API Security Top 10 (2023) を具体的なチェックに落とし、各項目を
  「設計の問い」と「コードの問い」に分割しました（両者は独立に失敗するため）。加えて、汎用スキャナには
  見えないマルチテナントおよびトランザクション境界のケースを含みます。
- `rules/ai-code-quality-gate.md` — 人間にレビューを依頼する前の 8 段ゲート。チェックリストではなくゲートたら
  しめているのは、**各段が必ず証跡を残す**点です（exit code 付きのコマンド、または findings を返した Skill）。
  未実行の段は理由付きで記録します。省略された段は「合格した段」に読めてしまい、ゲートが無いより悪いためです。
  FAIL は PR 上の注記ではなく、レビュー引き渡しそのものをブロックします。
- `/architect:verify-implementation` — 設計 ↕ コードの差分検出エンジン。4 軸で検査します。契約（ハンドラ束縛、
  DTO の形、ステータスコード、エラー表現、不定コミット分岐）、トランザクション（設計が 1 トランザクションと
  した処理が実際に 1 つか。retry、catch 順序、Saga 補償、2PC の完全性）、セキュリティ
  （`review-api-security --mode=code` に委譲）、要件（`FR-` → コード、受入基準 → テスト）。本スキルは何も
  編集しません。食い違いは双方を提示するだけで、どちらが誤りかの判断はユーザーのものだからです。`--gate` で
  8 段ゲートを実行します。
- `/architect:review-api-security` — OWASP API Top 10 の 3 次元レビュー。並列設計レビューの **6 本目**として、
  また `--mode=code` でゲートのセキュリティ段として動作します。2 つのモードは冗長ではありません。正しい
  ゼロトラスト設計を持ちながら、パスパラメータを信用する Controller を出荷することはあり得るからです。
- `/architect:generate-api-code` — 契約から API レイヤーを生成。`operationId` ごとに Controller メソッドを 1 本、
  DTO 名は `components/schemas` のキーから、Bean Validation はスキーマ制約から**導出**（選択ではなく）、
  DTO↔ドメインのマッパーは明示的に生成します（リクエストボディを Entity に直接バインドするのが mass assignment
  欠陥そのもののため）。RFC 9457 ハンドラは不定コミット分岐を含みます。仕様が宣言していないものは生成せず、
  契約に不足があれば「もっともらしい推測」で埋めずに停止して確認します。ScalarDB 非依存です。
- `/architect:generate-contract-tests` — 契約を実行可能なアサーションに変換。インプロセス OpenAPI 検証
  （既定は `swagger-request-validator` + `@WebMvcTest`、Schemathesis / Pact / ArchUnit は記録されたオプトイン）、
  Problem Details 適合、認可、冪等性、不定コミット契約、そして unmapped が 1 件でもあれば落ちるインベントリ
  アサーション。期待値は必ず仕様から取り、実装からは決して取りません。実装に合わせて書いたテストは実装が
  何をしても通ってしまうためです。

### Changed
- `design-api` を Contract Verifiability チェックリスト中心に全面改稿 — 名前付きスキーマ、全ステータスコードの
  宣言、制約はスキーマに記述、operation ごとの認可 / 冪等性 / タイムアウト。各項目は「それが無いと特定の下流
  チェックが不可能になる」から存在します。新規出力は `problem-types.md` と `operation-contracts.md`。
- `design-implementation` に `api-layer-spec.md` を追加 — `operationId` ごとのハンドラ、DTO、バリデーション、
  マッパー、トランザクション境界、認可の実施点。
- `generate-test-specs` は契約テストを独立カテゴリ化して `contract-test-specs.md` を出力し、選択したテスト
  スタックを記録します（`generate-contract-tests` が記録どおりに生成するため）。
- `design-security` にオブジェクトレベル認可、テナント分離モデル、OWASP API Security Top 10 マッピングを追加。
  コード時レビューが白紙ではなくベースラインを持って始められます。
- `generate-scalardb-code` にパッケージ境界を明記 — 本スキルは `domain/` と `infrastructure/`、`api/` は
  `generate-api-code`。ドメイン生成器から Controller を出すと、束縛されない 2 つ目の API 面が生まれます。
- `generate-infra-code` が品質ゲートの CI ワークフローを出力。セッション内ゲートは高速フィードバック、CI は
  実際に強制される側なので、生成ジョブに `continue-on-error` や `|| true` を付けることを禁止しています。
- `implement-backlog` に Step 5c、`review-issue` に Step 2b を追加。人間に見てもらう前にゲートを実行し、
  ブロッキングな `VER-` / `ASEC-` findings を `[B]` として既存の自動 fix ループに流します。
- コード生成の後続順序が **生成 → テスト → ドキュメント → 検証**に、並列設計レビューが 5 視点から 6 視点に
  なりました。README、`CLAUDE.md`、`AGENTS.md`、`OMNIGENT.md`、両言語のスキルリファレンスと
  getting-started ガイドを更新しています。

## [0.23.3] - 2026-08-09

### Changed
- **ユーザー向けドキュメントが、コードが強制している内容のハンドオフを記述するようになった。**
  0.23.0〜0.23.2 で product→architect 境界は実際の不変条件を持つ契約になったが、`README.md` と
  getting-started は依然としてそれを 1 本の矢印としてしか示しておらず、読み手には `NFR-` ID が
  そのまま再利用されること、`FEAT-`→`FR-` のリンクが記録されること、3 つの項目が**意図的に**
  引き継がれないこと、以降両パイプラインが `work/` 配下の 3 ファイルを共有することを知る手段が
  無かった。README に「引き継がれるもの / 意図的に引き継がれないもの」の表を、getting-started
  （英日）に「ハンドオフで実際に起きること」の節を、architect インプット要件ガイド（英日）に
  見落としやすい 3 点 — 部分実行でもハンドオフは成立する、Open Questions のストアは 1 つ、
  新しい ID はグラフから採番する — を追加した。契約そのものは `docs/design.md` のままで、
  これらはそこへの入口。

## [0.23.2] - 2026-08-09

### Fixed
- **`NFR-` ID が 2 つのスキルによって別々の要件に二重採番され得た。** `docs/design.md` §1.5 は
  architect 由来の `NFR-` ノードを作れと言うだけで採番元を書いておらず、product が既に `define-nfr` を
  実行済みであることを暗黙に前提していた。しかし常にそうとは限らない — `--profile=mvp` で止まった
  product 実行が `define-requirements` にハンドオフすると、`NFR-` が 1 つも無いので `NFR-001` を採番し、
  その後 product パイプラインを再開すると `define-nfr` も `NFR-001` を採番する。full プロファイルの
  end-to-end 実行でまさにこれが発生した — 両プラグインが共有する単一グラフの中に、1 つの ID が 2 つの
  意味を持つものが 6 件。§1.5 に rule 4 を追加した: 新しい ID は接頭辞ごとにグラフ全体の `max + 1` から
  採番する（`OQ-` と同じ規則）。§1.5 の検証項目にも「同一 ID が 2 回現れないこと」を追加したので、
  再発は `review-consistency` と `/product:review` が検出する。

## [0.23.1] - 2026-08-09

### Changed
- **Open Questions ストアを 1 ファイルに統一し、architect の成果物はそのビューになった。** プロトコルは
  `work/context.md` § Open Questions と `reports/00_requirements/open-questions.md` の 2 つを
  ストアとして挙げていたが、どちらが正典かも、ID をどこから採番するかも書いていなかった。通常の
  ハンドオフ実行で到達し得る帰結が 2 つある — 次の ID をどこから採るかの規則が無いため product と
  architect が別々の質問に同じ `OQ-004` を割り当て得ること、そして片方で記録した回答がもう片方に
  届かず、architect が解決した質問が後の product 再実行では `unasked` のまま残ること。
  `work/context.md` をプロジェクト全体の**唯一の**ストアとし、
  `reports/00_requirements/open-questions.md` は 2 つ目の情報源ではなくそこから描画される成果物に、
  新しい ID はストア全体の `max(OQ-###) + 1` とした。`work/traceability.json` が既に従っていた
  「2 つ目のファイルを作らない」という規則を、境界を双方向に越える質問にも適用した形。

## [0.23.0] - 2026-08-09

### Added
- **ID 接頭辞の名前空間が「記述」ではなく「宣言」になった。** 2 つの `skill-dependencies.yaml` の各
  phase に `id_prefix` を追加し、manifest を「どのスキルがどの接頭辞を発行するか」の正典にした。
  従来は各 SKILL.md の散文にしか存在せず、衝突も宣言漏れも検出できない状態で、実際に 3 つのスキルが
  接頭辞を一切宣言していなかった。`tools/lib/pipeline_status_data.test.py` が、
  `work/traceability.json` に追記する全スキルが接頭辞を宣言していること、その接頭辞を自身の SKILL.md
  で実際に使っていること、同一 manifest 内で重複がないことを assert する（`NFR-` だけが manifest を
  またぐ意図的な主張 — §1.5 のキャリーオーバー — であることも明示的に検査する）。
- **レジストリの phase エントリが自分のパイプラインを名乗るようになった。** `work/pipeline-progress.json`
  の各エントリが `"plugin": "product" | "architect"` を持つ。`init-output` と各オーケストレーターの
  `in_progress` スタンプ時に書き込まれる。1 つのレジストリを両パイプラインが共有し、phase を bare 名で
  キーにしているため、両 manifest が定義する 4 つの名前については、このフィールドだけが「誰のエントリか」
  を示す。`tools/nexus-status.sh` はこれを読んで一意に解決し（もう一方のパイプラインのラベルが付いた
  エントリは、何と書いてあってもこの phase の状態ではない）、フィールドが無い場合のみ output の裏付けに
  フォールバックする。

### Fixed
- **ScalarDB を使わないプロジェクトが 3/4 出力のまま止まらなくなった。** architect manifest は
  `scalardb-applicability.md` を `define-requirements` の無条件 output に並べていたが、スキルは
  ScalarDB が関係する場合にのみこれを書く。そのため ScalarDB 不使用のプロジェクトでは出力バーが
  永久に埋まらず、「書くものが無かったフェーズ」ではなく「未完了のフェーズ」に見えていた。manifest に
  `conditional_outputs`（`"<条件>:<パス>"`）を追加し、ダッシュボードはプロジェクトのオプションが条件を
  満たす場合にのみカウントする。
- **バリデーションゲートが「誰のものか」を示すようになった。** ゲートは **product** パイプラインのもので、
  architect タブにも意図的に表示している（要件が未検証の前提の上にあることは architect が知るべき情報
  だから）。しかしラベルの無い `gate: no-go` が architect のツリー上に出ると、architect 自身の判定と
  読めてしまう。product ビュー以外では `Product gate: no-go` と表示するようにした。
- **ハンドオフ検知がディレクトリではなくファイルを見るようになった。** `/product:init-output` は
  `reports/01_ux/domain-stories/` と `reports/02_spec/ui-mocks/` を空で作るため、ディレクトリ存在
  テストは、フェーズが 1 つも実行されていない初期化済み product プロジェクトでもハンドオフを報告して
  いた。`/architect:start`・`/architect:pipeline`・`define-requirements`・`AGENTS.md`・`OMNIGENT.md`
  を修正。`define-requirements` はさらに、どの product 成果物が見つかり、どれが無かったかを出力に明記する
  （部分的な product 実行はキャリーオーバーできる内容を変えるため）。
- **`AGENTS.md` と `OMNIGENT.md` が、自分が駆動しているハンドオフを記述するようになった。** 本リポジトリは
  同じスキル群を 3 つのオーケストレーターで動かし、各エントリドキュメントの同期を要求しているが、
  product→architect ハンドオフに言及していたのは `CLAUDE.md` だけだった。Codex と omnigent ローダーには
  検知規則も成果物マッピングも与えられておらず、決定的に、`pipeline-progress.json` /
  `traceability.json` / `context.md` が両パイプラインの共有物であり加算的に書かねばならないことが
  書かれていなかった。両者に検知グロブ、`docs/design.md` §1 契約への参照、`plugin` スタンプと曖昧な
  4 つの phase 名を含むファイル別の加算規則、`adapt-change` の「報告して止まる」境界を追加した。
  `CLAUDE.md` にも同じ共有状態の段落を追加。
- **3 つのスキルが、下流から参照できないノードを書いていた。** `research-landscape` /
  `generate-ui-mock` / `generate-frontend` は、どの ID 接頭辞で書くかを述べないままトレースグラフに
  追記していた。これは 2 つの連鎖を実際に切っていた — `/product:adapt-change --type=market` は
  market-landscape ノードから影響範囲をシードするが、そのノードに ID が無くシードできない。
  journey → story → **画面** → feature の連鎖も、画面の ID が無いため画面のところで切れていた。
  それぞれ `MKT-` / `SCR-` / `PG-` を発行するようにし、`define-features` は各 `FEAT-` の由来である
  `SCR-` を引くようにした。これで下流で導出される `FR-` が最後まで遡れる。生成された React
  コンポーネントは独自のノードを作らない — それは design-system の `CMP-` の実装なので、2 つ目の ID で
  重複させず当該 `CMP-` ノードに記録する。
- **トークンコストがパイプライン境界を越えて合算されなくなった。** `work/token-usage.json` もレジストリと
  同様に bare 名キーだったため、`map-domains`（および `design-api` / `create-domain-story` / `report`）の
  product と architect の費用が、どちらのビューも主張できない 1 つのバケットに蓄積されていた。
  `hooks/record_token_usage.py` はこの 4 つをレジストリエントリの `plugin` フィールドから取って
  `<plugin>:<phase>` で記録するようになった。ダッシュボードはバケットを自分のパイプラインにのみ計上し、
  もう一方のものはそのタブに任せ、名前空間化されていない旧バケットは「開いているタブ」に付け替えるのでは
  なく未割当として報告する。その他の phase 名は従来どおり bare で記録される。
- **`/product:adapt-change` が architect 境界で「未定義」ではなく「停止」するようになった。**
  ハンドオフ後はトレースグラフに architect のノードが含まれるため、影響範囲の閉包は設計上そこに到達するが、
  スキルはその扱いを何も述べていなかった。確定した影響集合をノードの所有者で分割し、product 側のみを
  再実行し、影響を受ける `FR-` / `NFR-`・所有スキル・対処コマンドを列挙した `## Architect-Side Impact`
  セクションを書くようになった。architect 成果物は書き換えない — product 側の変更は product 仕様を
  改訂する根拠ではあっても、バックログ項目や出荷済みコードが依存する要件文書を書き換える権限ではない。
  `docs/design.md` §7.5 が新しい契約で、§7.2 は再実行が越境するかのような記述をやめた。
- **`/architect:pipeline` のハンドオフ検知が `define-requirements` の読む範囲と一致した** —
  `/architect:start` で既に修正したのと同じグロブ不一致。
- **`init-output` がもう一方のパイプラインの状態を破棄しなくなった。** `/architect:init-output`
  と `/product:init-output` の双方を明示的に加算的（additive）な動作に変更した。既存の
  `work/pipeline-progress.json` は全 phase を `pending` で再登録するのではなくマージし、設定済みの
  `options`（特に user が選んだ `output_language`）を保持し、`work/context.md` と
  `work/traceability.json` は存在しない場合にのみ作成する。product→architect のハンドオフでは
  `/architect:start` が `/architect:define-requirements` の直前に `init-output` を実行するが、
  従来の `init-output` は `work/context.md` を「空ファイルとして作成」していたため、直後の
  `define-requirements` が読む product 側の Open Questions 表を消去していた。
  `/product:init-output` も同様に `work/traceability.json` を切り詰めなくなった。これは architect が
  `FR-` / `NFR-` ノードを追記する唯一のプラグイン横断トレースグラフである（`docs/design.md` §1.5）。
- **両パイプラインが定義する phase 名を、片方の記録だけで「完了」と読まなくなった。**
  `map-domains`・`design-api`・`create-domain-story`・`report` は両方の manifest が定義しており、
  進捗レジストリは phase を bare 名でキーにしているため、**product** 側の `completed` が
  **architect** 側の完了として表示され、`/architect:pipeline --resume-from` ではスキップされる
  状態だった。`tools/nexus-status.sh` は、当該 phase 自身の宣言 output が実在して裏付けが取れる
  場合にのみそのエントリを信頼し、そうでなければ実ファイルから状態を導出して `shared-name`
  ドリフトとして報告するようになった（実行中の `in_progress`、およびプロジェクトが実際に指定した
  skip は対象外）。`skills/common/progress-registry.md` にオーケストレーター向けの同じ規則
  — 曖昧なエントリは満たされたと見なす前に実ファイルで確認する — と、共有レジストリが要求する
  加算的書き込み規則を明記した。`init-output` は該当エントリを `warnings[]` にも記録する。
- **`/architect:start` のハンドオフ検知が `define-requirements` の読む範囲と一致した。**
  検知は `reports/02_spec|03_domain|04_quality` しか見ていなかったため、早期に停止した product
  実行（`--profile=mvp` は `reports/00_core/` のみ出力）が、まさにそれを消費するスキルによって
  「product 成果物なし」と宣言され得た。両者の集合を一致させた。

### Changed
- **Open Question は「記録」ではなく「質問」するようになった。** `TBD` を書き得るすべての
  スキルが、新しい `rules/open-questions.md` の手順に従う。自身の入力で解決できない不明点は
  `AskUserQuestion` で利用者に問う — 文脈から導出した 2〜4 個の候補回答を、それぞれ「選ぶと
  下流が何が変わるか」とともに提示する — そのうえで、利用者が保留したもの・その場では答え
  られないもの・`--auto` で質問しなかったものだけが `TBD` になる。従来は不明点がそのまま
  「`TBD` として Open Questions に記録」へ直行しており、一度クリックすれば答えられた質問まで、
  誰も開き直さないレポートの中へ先送りされていた。
- **選択肢に収まらない部分はフリーテキストで答えられる。** スキルは「Other」選択肢を自作せず
  （ハーネスが必ず付与し、それが自由入力の経路）、自由入力の回答を近い選択肢へ丸めない —
  原文のまま、フリーテキストである旨を明示して記録し、単位や ID の正規化のみ行って、その
  正規化を利用者に確認する。本質的に自由記述となる回答は代表的なレンジ（`p95 < 100 ms` /
  `< 500 ms` / `< 1 s`）を選択肢にして正確な値を「Other」から受け取るか、レンジが無意味な
  場合は文章で質問する。「選択肢にできないから」という理由で `TBD` に飛ばすことはない。
- **未解決のまま残るものは、その理由を明示する。** Open Questions の各エントリは `OQ-` ID・
  状態（`answered` / `deferred` / `unasked` / `external`）・回答・提示した選択肢・担当者・
  下流への影響を持ち、成果物中の `TBD` は対応する ID を伴う（`TBD (OQ-012)`）。
  `/product:report` はヘッダを状態別にグループ化するため、「誰にも聞かれていない質問」と
  「利用者が意識的に保留した質問」が区別できる。`/product:review` は未質問の `TBD` を指摘
  として報告する。`--auto` 実行では、質問文に加えて*提示したはずの選択肢*も記録するので、
  後から導出し直さずに回答できる。
- **質問はフェーズをまたいで引き継がれる。** 各スキルはコンテキスト読み込み時に自ドメインの
  `deferred` / `unasked` エントリを拾い、自分の最初の質問バッチで再質問し、同じ `OQ-` ID の
  まま更新する — 重複は作らず、回答済みは再質問しない。`/product:init-output` は
  `work/context.md` に `## Open Questions` テーブルを作成し、product→architect のハンドオフは
  その ID を `reports/00_requirements/open-questions.md` へ引き継ぐ。
- `CLAUDE.md`・`AGENTS.md`・`OMNIGENT.md` にも反映した。Codex と omnigent ローダーには
  ハーネス付与の「Other」が無いため、番号付き選択肢の下に「番号以外を入力しても構わない」旨を
  明示し、番号に一致しない回答をフリーテキストとして記録する。
- **トークンコストダッシュボードの内訳列を金額表示にした。** ライブ表示
  （`/architect:report-token-cost`）のモデル別 `入力` / `出力` / `キャッシュ読取` /
  `キャッシュ書込` の各列が、トークン数ではなくコスト（`$`）を表示するようになった。
  ダッシュボードは「いくらかかったか」を見るためのものであり、トークン合計は既に別列に
  あるためである。`b` でトークン数表示に戻せ、現在の単位は最下行に常時表示される。
  静的レポートと `--md` 出力は従来どおりトークン数（そこでは同じ表のトークン合計の内訳
  として意味を持つ）。`--breakdown=` を明示すればどちらの既定も上書きできる。
- **0 ではない金額が `$0.0000` と表示されなくなった。** 1/100 セント未満の金額は
  `<$0.0001`（`--currency=jpy` では `<¥1`）と表示する。実際には課金されている額を
  「無料」に見える表示へ丸めないためで、内訳列の金額表示によって安価なモデルがこの
  範囲に入るようになったことで顕在化していた。

## [0.22.1] - 2026-08-08

### Fixed
- **ステータスダッシュボードの `c` キーがコピーではなくブラウザを開いていた。** `c` は
  「選択行の既定コマンドをコピー」と説明されているが、完了行の既定アクションは open 系
  （マージ済み Issue なら `open URL`、完了フェーズなら `open output`）であり、シェルは
  ラベルだけで分岐していた。その結果 `c` はブラウザのタブやエディタを起動したうえで
  `command <url>` と表示し、実際には何もコピーしていなかった。`c` は open 系の既定値でも
  パス／URL を必ずコピーするようにした。開くのは従来どおり `o`、アクションメニューで
  `open output` を選んだ場合も従来どおり開く。
- **フィルタで空になったツリーが「パイプラインは未実行」と表示していた。** `f` を一致しない
  ステータスまで回した場合や、`--group`／`--epic` で絞り込んだ結果が空の場合に、直前に
  集計したフェーズ数・Issue 数を表示しているヘッダの真下で「このプロジェクトでは product
  パイプラインは実行されていません」「バックログマニフェストがありません」と表示していた。
  空になった原因のフィルタを明示し、`f` で解除できる場合にのみ `f` を案内するようにした。
- **`Esc` が不正なエスケープシーケンスでダッシュボードを終了させていた。** ncurses が解釈
  できないシーケンス（アプリケーションカーソルモード無効、マウスレポート、ブラケットペースト
  やフォーカス変化のマーカー、未知の `$TERM`）を送る端末では先頭の `27` が単独のキー入力
  として届き、それが終了に割り当てられていた。`Esc` はメニューとヘルプパネルを閉じるだけと
  し、終了は `q` のみとした。あわせて `? ヘルプ | q 終了` をボトムバーに固定し、キー凡例が
  端末幅に収まらない場合でも消えないようにした（日本語の凡例は 120 桁でも溢れる）。
- **`--exec` なしのときアクションメニューに閉じ方が表示されなかった。** 凡例を最初の区切り
  文字で切り出してヒントを組み立てていたため、実行キーと一緒に `Esc 閉じる` まで落ちていた。
  あわせて、`--exec` 有効時に `open output` 項目で `e` を押すと「`--exec` 付きで起動すると
  claude を実行できます」と表示していた点を修正し（その項目を開くようにした）、`--exec`
  なしで `e` を押してもメニューを閉じないようにした（選択位置が失われないため）。
- **ヘルプパネルが記号凡例をタブの数だけ重複表示し、画面下端からはみ出していた。** 3 つの
  パイプラインタブは同一クラスで同一の凡例を返すため 2〜3 回表示され、さらに高さの上限が
  なかったため 30 行未満の端末では下辺の枠線と「閉じ方」のヒントが切れ、スクロールする手段
  もなかった。凡例を重複排除し、収まらない場合はスクロール（`^v`／PgUp／PgDn／`g`／`G`）
  できるようにした（80x24 で確認）。
- **`failed` のフェーズが画面上どこにも出ないことがあった。** 進捗率は必須経路のみを対象に
  集計するため、手動拡張ティアで失敗したフェーズやマニフェスト外に記録されたフェーズは
  ヘッダのステータス集計に現れず、該当行も折り返しの下に隠れていた（一方 `--once` は
  `failed:` のフッタを明示していた）。ダッシュボードのヘッダでも失敗フェーズ名を表示する
  ようにした。
- **ライブダッシュボードが誤記の `--phase` / `--epic` を受け付けていた。** `--once` 系は
  不正な名前に対して exit 2 を返すが、ライブモードは `--phase` を完全に無視し、不正な
  `--epic` では空のバックログを描画していたため、タイプミスが「回答」に見えていた。curses
  が画面を取る前に、全モードで検証するようにした。
- **10 秒ごとのポーリングがパイプラインタブの数だけ出力ツリーを走査していた。** プロダクト／
  アーキテクト／コード生成は同じプロジェクトディレクトリを見ているのに、それぞれ独立に走査
  していた。同一の `stamp_key` を宣言するビューについては、1 ポーリングにつき 1 回だけ
  走査するようにした。

## [0.22.0] - 2026-08-07

### Changed
- **ステータスダッシュボードのビューを 2 つから 4 つに分割した (プロダクト / アーキテクト /
  コード生成 / バックログ)。** 従来の「パイプライン」タブは product と architect のどちらを
  実行中かを*推測*し、その一方だけを表示していた。そのため両方を実行したプロジェクトでは
  片方に到達できず、もう一方のマニフェストが持つフェーズは「マニフェスト外の記録」グループに
  異常であるかのように放り込まれていた。product と architect はマニフェストの異なる別々の
  パイプラインなので、それぞれ独立したタブになり、どちらを表示しているかを推測ではなく明示
  するようになった。`Tab` / `Shift-Tab` で 4 つを巡回し、そのプロジェクトに実体の無いタブは
  淡色表示のうえスキップされる。もう一方のプラグインのマニフェストが定義しているレジストリ
  エントリは、マニフェスト外としてではなく「隣のタブのもの」として扱われる。
- **コード生成を独立したビューにした。** `generate-scalardb-code`・`generate-infra-code`・
  `generate-docs`・`/product:generate-frontend` は、設計パイプラインの完了後に手動で実行し、
  `reports/` 配下のレポートではなく対象プロジェクトへコードを出力するものなので、本来ステップ
  ではないパイプラインツリーの中には置かれなくなった。コード生成ビューは**両プラグイン**の
  該当フェーズをプラグイン単位でグループ化して集約し、各行はビューではなくそのフェーズ自身の
  プラグインのスラッシュコマンド (`/product:generate-frontend`、
  `/architect:generate-infra-code`) を提示する。`generate-test-specs` は仕様書を書くもので
  コードではないため、architect パイプライン側に残る。ビューをまたぐ依存関係と stale 判定は
  従来どおり — `generate-scalardb-code` は引き続き `design-implementation` にブロックされ、
  その再実行で stale になる。ビューごとに分かれるのはグループ化と進捗率だけである。
- **`--view=` が新しい名前を受け付ける**: `product`・`architect`・`codegen`・`backlog` に加え、
  `pipeline` (そのプロジェクトが実行しているパイプライン。`--plugin=` または自動判定で決定) と
  `auto` (従来どおり、判定されたパイプライン、無ければバックログ)。`--group=core|extension` は
  従来どおり architect のパイプラインビュー専用で、グループがプラグインであるコード生成ビュー
  には適用されない。コード生成ビューの `--md` の既定は `reports/codegen-status.md`。`--json` に
  `view`・`section` と、フェーズごとの `plugin`・`section` が加わり、各フェーズの `group` は
  実際に描画されるグループヘッダーを指すようになった。

## [0.21.2] - 2026-08-07

### Fixed
- **完了済みプロジェクトがパイプラインダッシュボード上で全て `pending` と表示されていた。**
  フェーズのステータスは進捗レジストリが無条件に優先していたが、そのレジストリは各 SKILL.md
  末尾の「`pipeline-progress.json` を更新する」という緩い手順で書かれるもので、実際には
  頻繁に飛ばされ、オーケストレータ経由でない単独実行では最初から実行されない。そのため未更新
  のフェーズは初期値の `pending` に留まり、23 フェーズ全ての成果物がディスク上に存在する
  プロジェクトが `2/23 完了` と表示され、各行が `[====] 4/4 ○ pending` と自己矛盾していた。
  `pending` は「何も主張していない初期値」として扱うようになり、実在する宣言済み出力に負ける。
  `in_progress` / `completed` / `failed` / `skipped` はスキルが実際に行った主張なので従来通り
  優先される。食い違い自体はドリフトとして引き続き表示するため、未更新のレジストリが黙って
  隠蔽されることはない。これにより該当フェーズの stale 判定も復活した (`pending` のフェーズは
  stale になり得ないため、レジストリ未更新の箇所では、編集された成果物の下流を un-complete
  する無効化の連鎖が働いていなかった)。
- **ステータスダッシュボードの 2 つのタブが矛盾しなくなった。** バックログビューのパイプライン
  行は進捗レジストリを直接数えていたため、合計が「レジストリに記載されたフェーズ数」になり
  stale も無視していた。結果として同じ画面で片方が `pipeline 2/5`、Tab 1 回で切り替わる
  もう片方が `フェーズ 2/24 完了` と表示されていた。この行はパイプラインビューと同じ状態
  レイヤーで導出するようになり、合計はマニフェスト由来、レジストリに記録の無いフェーズは
  ファイルシステムから補完、無効化されたフェーズは完了数から外れ、その件数も表示する (`↺ 2`)。
- **バックログビューのキー凡例と日本語ラベルが統合ダッシュボードに追いついた。** `Tab`
  (ビュー切替)・`a` (Claude に質問)・`?` (ヘルプ) は動作していたのに下部バーに無く、ヘッダの
  4 ラベルが `--lang=ja` でも英語のままだった (パイプラインタブが `フェーズ 1/24 完了` と
  表示する隣で `Issues 1/2 done`)。
- **`/architect:investigate-security` が書くべきでない出力ファイル名を宣言していた。**
  `reports/before/{project}/architect:investigate-security.md` — ファイル名にコロンを含み、
  kebab-case 規約から外れ、実際には照合できない。スキルとダッシュボードの出力表の両方で
  `security-assessment.md` に修正。
- **`--phase` / `--epic` のタイプミスは空のツリーではなく使用法エラー (終了コード 2) になった。**
  従来は中身の無いヘッダを表示して 0 で終了しており、「このフェーズは空」と読めてしまった。
  今は実在するフェーズ名 / Epic ID を標準エラーに提示する。正当に 0 件になるフィルタ
  (product プロジェクトへの `--group=extension`) は理由付きで「表示するものがありません」と
  表示し、終了コードは 0 のまま。

### Changed
- **`--group` / `--phase` / `--epic` が `--json` にもツリーと同じように適用される。** 従来は
  黙って無視されていた。JSON には適用済みフィルタを記録する `filters` オブジェクトが付く
  (`summary` は従来どおりプロジェクト全体)。フィルタ適用時のテキスト出力の脚注 (stale・
  ドリフト・失敗) も、意図的に絞り込んで除外したフェーズではなく画面上の行を対象にする。
- **ライブダッシュボードがファイルの上書きを検知するようになった。** 更新ポーリングは
  `reports/` を 2 階層までディレクトリの mtime で比較していたが、既存ファイルの上書きでは
  どのディレクトリの mtime も変わらない。これは stale 検知が対象とするケースそのもので、
  architect が書く場所 (`reports/before/{project}/*.md`・`reports/review/individual/*.json`)
  がまさにそこだった。件数上限付きで 3 階層までファイル自体を stat するようにした。
- **手動拡張ティアの宣言出力をコアパイプラインと同水準にした。** スキルが 3〜4 ファイルを書く
  のに 1 つしか宣言していなかったため (`estimate-cost`・`design-implementation`・
  `generate-test-specs`・`generate-scalardb-code`・`generate-infra-code`)、出力バーが 0/1 か
  1/1 しか取り得なかった。各 SKILL.md が約束する内容を宣言するようにし、`report-token-cost`
  を 15 番目のメンバーとしてティアに加えた。

### Added
- **`tools/nexus-status.test.sh`** — 2 つのデータモジュールの上位にあたる CLI 契約の実行可能な
  検証: プロジェクト解決と終了コード 0/1/2、ビュー選択、全出力モード (`--md` の frontmatter と
  `--ascii` の純度を含む)、フィルタが `--json` に適用されること、不正なフィルタが使用法エラーに
  なること、2 つのビューの一致、上書きされた 3 階層目のレポートをポーリングが検知すること。
  導出テストも拡張ティアをドキュメントと各スキルの Output 表に対して検証するようになったので、
  ティアにスキルを追加してダッシュボードに反映し忘れることがなくなる。
- 存在するが未記載だったダッシュボードのオプションをスキルのドキュメントに追記:
  `--watch[=SEC]` / `--live`・`--glyphs`・`--color` / `--no-color`・`--plugin`。

## [0.21.1] - 2026-08-07

### Fixed
- **`completed` は永続しない: `/architect:report-status` / `/product:report-status` が上流の変更で
  下流フェーズを無効化するようになった。** 従来は進捗レジストリの状態を最終的な答えとして読んでいた
  ため、前の工程を修正しても（再実行しても、出力レポートを手で直しても）下流のフェーズは `completed`
  のまま残り、すでに存在しない入力から作られた成果物でパイプラインが「完了」と表示され続けていた。
  依存先が自分の完了**後**に出力を書いているフェーズは、`completed` に代えて **`stale`**（`↺`、ASCII
  では `@`）と表示し、どの依存がいつ変わったかを併記する。無効化は依存グラフを 1 回のトポロジカル
  走査で伝播するので、パイプライン上流の 1 箇所の修正が、その下の連鎖全体を un-complete する — 対象
  フェーズは `n/m 完了` の分子とグループ集計から外れ、再び実行可能になり、既定アクションが再実行に
  変わり、`f` の状態フィルタで絞り込め、`次:` の推奨はその中で最も上流のものになる（上流から再実行
  すれば残りは自然に解消する）。書き戻しは一切しない — レジストリは無変更で、`--json` は記録上の
  `status` と表示用の `display_status` を両方返す。フラグの信頼性を保つための制限も明確にした:
  同一実行内の書き込み順のズレは 5 秒の猶予で吸収し、未実行の依存は何も無効化せず、出力を宣言して
  いるのに 1 つも書いていないフェーズは従来どおりドリフト扱い（実ファイルに否定されている記録は、
  何より古いかを判断する根拠にならない）。契約は `tools/lib/pipeline_status_data.test.py` で検証。

## [0.21.0] - 2026-08-06

### Added
- **`/architect:report-status` / `/product:report-status`（新規スキル、haiku）: パイプライン進捗を
  バックログと同じダッシュボードでライブ表示。** バックログデリバリーにはライブ表示があったが、その
  手前の product / architect パイプラインには手段がなく、`work/pipeline-progress.json` を生の JSON で
  読むしかない上に、多くのスキルはフェーズ完了時にしか書き込まないため「今どこを走っているか」が
  分からなかった。ダッシュボードを `tools/nexus-status.sh` 1 本に統合し、`Tab` で **pipeline**（新規）と
  **backlog**（従来。`tools/backlog-status.sh` は薄い別名として存続、`/architect:report-backlog-status`
  も従来どおり）を切り替える。pipeline ビューはフェーズツリーをカテゴリ単位で表示し（architect の手動
  拡張ティアは折りたたみ可能な独立グループ）、各フェーズの状態、宣言された `outputs:` のうち実在する数
  （`[==..] 2/4`）、直近 5 分にファイル書き込みやトークン消費があったか、未充足の依存、モデルティア、
  記録済みコストを並べる。product ビューはヘッダに `validate-assumptions` のゲート判定と未検証前提の
  件数を追加する。状態は進捗レジストリ優先・実ファイル補完で、レジストリに記載のないフェーズは出力から
  導出し、食い違い（`completed` なのに出力なし／`pending` なのに全出力あり）はドリフトとして明示する。
  両ビューは次コマンド生成のアクションメニュー（クリップボード、または `--exec` で `claude` 実行）、
  選択行の文脈を添えて Claude に質問する新しい `a` キー、`?` のヘルプパネルを共有する。`--once` /
  `--json` / `--md` は非対話レンダリング。契約テスト `tools/lib/pipeline_status_data.test.py` を追加。
- **進捗レジストリの `in_progress` 契約（@skills/common/progress-registry.md）。** オーケストレータ
  （`/architect:pipeline`、`/architect:start`、`/product:start`）は各フェーズを 2 回書くようになった —
  スキル起動**前**に `in_progress` + `started_at`、復帰後に `completed`/`failed` と `completed_at` /
  `outputs` / `summary`。長いフェーズは任意で `note` / `updated_at` を更新する。これが実行中フェーズを
  実行中のまま可視化する唯一の手段であり、トークン使用量フックのコスト按分もこれに依存する（無いと
  トークンは pending バケットに溜まる）。
- **`/architect:capture-followup`（新規スキル、sonnet）: バックログデリバリー向けフォローアップ捕捉。**
  デリバリー中に発見される作業 — 先送りタスク、スコープ外の指摘、ドキュメントドリフト、Issue 分割で
  切り出したスコープ、マージ時に waive された受入条件 — は従来コメントやレビュー文中で行き止まりに
  なっていた。本スキルはそれらをレビュー可能なキュー（`reports/backlog/followup-queue.md`）に、
  半自律の実装ランを中断せずに捕捉し、明示的な承認ゲートを経てトラッカー Issue として起票する:
  `status::todo` ラベル付与、対応中の Sub-Epic/Epic への紐付け（ネイティブ Epic リンク、または
  未チェックの子ボックスをインプレース追記）、`backlog-manifest.json` への `F` 番台ローカル ID
  （`I1.2.F1`）+ `origin` トレイル付きノード追記。`F` 番台は `export-backlog` の位置採番 ID と
  構造的に非交差で、`--update` はフォローアップノードを明示的に保持する。`implement-backlog`・
  `review-issue`・`merge-issue` は各先送りポイントを `--queue-only` でキューに接続し、
  `deliver-backlog` は起票された Issue を通常の `status::todo` 作業として取り込む。ID/マニフェスト
  契約は `skills/capture-followup/followup-contract.test.py` が検証し、チェックリスト契約には本スキルが
  所有する「未チェック子ボックスの追記」操作が加わる。

- **`/architect:report-backlog-status`(新規スキル、haiku)+ `tools/backlog-status.sh`:
  バックログデリバリーのライブターミナルダッシュボード。** Epic → Sub-Epic → Issue のツリーを
  折り畳み可能に表示し、各アイテムのデリバリー状態(`todo/doing/review/done/blocked` —
  トラッカー優先、次に `impl.status`。シードの `labels` 配列は読まない)と
  Implemented/Reviewed/Merged のステージボックスを併記。ヘッダには Issue 全体の集計、
  フォローアップキュー、パイプラインフェーズ帯。`Enter` でアイテム別アクションメニューが開き、
  次に実行すべきスラッシュコマンド(`/architect:implement-backlog I1.2.3` など)を生成 —
  デフォルトはクリップボードにコピー、`--exec` 時は `claude` をフォアグラウンド実行。
  `s`/`--sync` で glab/gh のライブラベルを重ねドリフトを表示。マニフェストは 10 秒毎に再読込、
  `--once`/`--json`/`--md` で非対話レンダリング。表示層は `token-cost-report` と共通
  (`--ascii`/`--ambiguous-width` も同じ挙動)、導出契約は
  `tools/lib/backlog_status_data.test.py` が検証。

### Changed
- **チェックボックスの意味を「マージ済み」から「実装状態」に変更。** Epic/Sub-Epic の子タスクリストの
  ボックスは従来 `merge-issue` がマージ時にのみチェックしていたため、実装・テスト完了でレビュー待ちの
  Epic でも進捗 0% と表示されていた。チェックリスト契約を再定義し、**チェックボックス = 実装+テスト
  完了**（全受入条件がテスト証跡付きでチェックされた時点で `implement-backlog` がチェックし、
  `review-issue` が照合 — 未達が判明すれば理由付きでチェックを外す）、**デリバリー状態
  （マージ/done）= `status::*` ラベルと `impl.status`** に分離。`merge-issue` は通常フローでは
  チェックせず、マージ時に検証してチェック漏れのみ補完する（マージ済み・CI グリーンが証跡）。
  `backlog-checklists.md`・`implement-backlog`・`review-issue`・`merge-issue`・`deliver-backlog`・
  `capture-followup` に反映。
- **全 Epic/Sub-Epic/Issue の本文に `## Delivery Status` セクションを追加** — トラッカーラベルを
  ミラーする `Status:` 行と、ステージ別チェックリスト（`Implemented` / `Reviewed` / `Merged`、
  親アイテムは `Implemented`/`Merged` の 2 段）。実装チェックボックスが意図的に持たない
  「マージされたか」を本文が答えられるようにする。新規アイテムは `export-backlog` と
  `capture-followup` が起票時に付与し、`implement-backlog`・`review-issue`・`merge-issue` は
  自分が確立したステージをチェックしてラベル遷移のたびに `Status:` 行を書き換える
  （機械可読の情報源は引き続きラベルと `impl.status`）。**既存アイテムはレトロフィット**:
  セクションを持たない本文を編集しようとするスキルが、ライブのトラッカー状態から初期化して
  先に追記する。`export-backlog --update` は本文同期時にセクションとチェック済みボックスを保持。

### Documentation
- **`docs/analysis-mechanism_ja.md`（新規）: architect プラグインが既存コード・設計ドキュメントを
  どう解析しているか。** `skills/common/skill-dependencies.yaml` に従うパイプライン、2 つの入口
  （コードを読む `investigate`、RFP・議事録・既存設計書を読む `define-requirements`）、AST 優先の
  ツール階層（Serena MCP → Glob/Grep → Read → サブエージェント）を辿ったうえで、内部ロジックに
  踏み込む: シンボル参照のたどり方と別名実装（naming drift）の検出、評価を文書化済みの証拠に
  限定する 2 段階ルーブリック採点、テンプレート突合とギャップ駆動ヒアリング、決定論的スキーマで
  拘束される LLM 読解、ユビキタス言語の導出手順。最後に進捗レジストリという状態機械、exit 2 に
  よるフックの自己修正ループ、5 視点 × 3 次元の二重並列レビューと externalize された品質ゲート、
  架空のレガシー EC モノリスを通した具体例まで。日本語のみ。

## [0.20.0] - 2026-08-05

### Added
- **`rules/scalardb-saga-patterns.md`（新規ルール）: ScalarDB Saga。** OKF ナレッジバンドルに
  ScalarDB Saga が 4 つ目の製品として追加されたことを受け、Saga オーケストレーションを
  「手作りのパターン」ではなく第一級の設計選択肢として扱えるようにしました。SAGA と TCC の
  選択、譲れない冪等性・補償の制約、Saga 定義（宣言的サービスステップと embedded 専用の
  コードステップ）、Saga のライフサイクルと `ESCALATED` の運用キュー、server / embedded の
  デプロイ形態とアーティファクト・Java マトリクス、`scalar.db.saga.server.*` の設定ルール
  （セキュリティプロバイダ、`owner_id`、リカバリタイムアウト、リテンション）を収録。
- **ScalarDB 3.19 を設計・採用判断のパスに反映。** サービス跨ぎトランザクションの判断を、
  2PC 既定ではなく 4 方式の順位付け——共有クラスタの 1PC、3.19 の **Global Transaction API**
  ＋ Transaction Coordinator ノード、アプリ駆動 2PC、ScalarDB Saga——に変更。
  `rules/scalardb-2pc-patterns.md`（スコープをサービス跨ぎトランザクション全体に拡大）、
  `design-scalardb`、`design-microservices`、`select-scalardb-edition`、`define-requirements`、
  `review-scalardb`、`skills/common/references/interface-matrix.md` に適用。
- **product プラグインの技術適合性チェックリストに ScalarDB Saga を追加**
  （`/product:design-architecture`、`rules/product/architecture-and-tech-fitness.md`）。Kong /
  ScalarDB / ScalarDB Analytics / ScalarDL と並んで毎回評価する対象とし、ScalarDB 採用に
  付随するのではなく「コンテキスト跨ぎで結果整合が要件」というシグナルで起動します。

### Changed
- **greenfield の適用判定ツリーで、結果整合の枝が ScalarDB Saga に接続されるようになりました。**
  `/architect:define-requirements` が実際に辿る `workflow/greenfield/01_requirements_analysis.md`
  Step 1.4 では、結果整合の枝が「ScalarDB 不要」で終端していました。これを「各ステップに補償が
  定義できるか」で分岐させ、ScalarDB Saga に到達するよう修正。ステップ名も Scalar **製品**の
  適用判定（ScalarDB / ScalarDB Saga / いずれも不要）に改め、業務プロセス単位で判定し、ScalarDB
  採用＝2PC という前提を置かないことを明記しました。Step 1.5 の XA 比較表には、共有クラスタと
  Global Transaction API を踏まえた「サービス跨ぎのアプリ実装複雑度」の行を追加。
- **`/architect:design-scalardb-analytics` の「Enterprise Premium only」表記を訂正** — ScalarDB
  Analytics は別契約の Enterprise **Option** のため、Premium 契約なら使える前提を置かず
  ライセンスを確認する挙動に変更。Oracle / MySQL / PostgreSQL 移行リファレンスのエディション表
  （ABAC を単なる Premium ではなく Enterprise Premium Option として明記）と、skill-reference の
  条件列も同様に訂正。
- **`/scalardb:migrate` は 1PC → 2PC 移行を勧める前に、そもそも必要かを確認**するようになりました。
  共有クラスタパターンと 3.19 の Global Transaction API はいずれもサービス跨ぎでもアプリコードを
  1PC に保てるためです。あわせて 2PC → 1PC の簡素化が以前より選択しやすくなった旨も記載。
- **OKF ナレッジバンドルを `7a723b8` に更新** — ScalarDB 3.19 と ScalarDB Saga 3.19 を追加。
  4 製品・21 バージョンライン・2,015 concepts（従来は 3 製品・19 バージョン・1,800 concepts）。
- **`rules/scalardb-edition-profiles.md` をバンドルの機能マトリクスに基づき全面改訂。**
  実害のある誤りがありました: SQL/JDBC/Spring Data/GraphQL は Enterprise **Standard** ではなく
  **Premium**、ScalarDB Analytics は Premium に含まれず別契約の Enterprise **Option** です。
  バンドルが使う 5 つのエディション値（ABAC 用の `Enterprise Premium Option` を含む）、3.19 の
  機能表、マイクロサービス向けクラスタトポロジ、ラインごとの保守サポート期限、そして SLA は
  エディション名ではなく商用契約で決まる旨を明記。
- **`rules/scalardb-exception-handling.md`**: 3.19 の Consensus Commit リカバリ API
  （`finishTransaction()`・`recoverRecord()`・write-set logging）はアプリの例外処理から呼ぶ
  ものではない低レベル運用 API であることを明記。あわせて Cluster pause RPC の `ABORTED` /
  `ErrorInfo` の扱い（`TIMED_OUT_STILL_PAUSED` のときは unpause しない）を追加。
- **`rules/scalardb-config-validation.md`**: 3.19 で追加された 2 つのプロパティ、グループコミットと
  2PC の非互換、`single-crud-operation` 時の注意を追加。
- **ScalarDB のアーティファクト固定を `3.16.0`/`3.17.x` → `3.19.0` に更新** —
  `spring-boot-integration`、6 つのコードパターン参照、Oracle/MySQL/PostgreSQL の移行テンプレート。
  各座標は Maven Central と v3.19.0 のリリースアセットで確認済み。
- `/architect:design-observability` は ScalarDB Cluster ネイティブの OpenTelemetry サポート
  （3.19+）を優先し、ScalarDB Saga を含む構成では Saga レベルのシグナルを追加します。

## [0.19.0] - 2026-08-04

### Added
- **`/architect:report-token-cost`（新スキル・haiku）: エージェントが実際に記録したコストを
  ターミナルに表示。** `/architect:estimate-token-cost` の対になるスキルで、あちらが LOC から
  事前に見積もるのに対し、こちらは `record_token_usage.py` フックが
  `work/token-usage.json` と `work/token-usage.jsonl` に記録した**実績**を描画します。
  モデル別コストは台帳の値をそのまま信用せず
  `skills/common/references/model-pricing.json` から**再計算**するため、価格改定に追随します。
  - `tools/token-cost-report.sh` が `tools/lib/token_cost_*.py` を使って 5 つのモードを提供:
    **対話型 2 ペインダッシュボード**（TTY での既定。上ペインでフェーズ／モデル／セッション／
    日次／イベントを選び、下ペインにその詳細を表示。セッションでは拡張思考を含むトランスクリプト
    ログを表示。10 秒ごとに台帳を再確認）、`--once` による単発描画（サマリー、フェーズ別、
    入力／出力／キャッシュ読取／キャッシュ書込に分けたモデル別、日次推移、上位セッション、
    直近イベント）、`--session=ID` による単一セッションとそのログの非対話表示、
    `--follow` によるイベントのストリーム表示、`--json` / `--md` エクスポート。
  - セッションは台帳が指す Claude のトランスクリプトから**名前を解決**し、ログもそこから読みます。
    セッション一覧が UUID の羅列ではなくプロンプトとして読めるようになります。
  - 表示オプション: `--since`、`--breakdown=tokens|cost`、`--top=N`、`--lang`、
    `--currency=jpy --fx=RATE`、`--width`、`--color` / `--no-color`。

### Fixed
- **描画の単位を文字数ではなく端末の桁数に統一。** 罫線は 1 桁につき 1 文字を出力していたため、
  East Asian Ambiguous 文字を 2 桁で描画する端末では 100 桁の罫線が 200 桁になり、すべての
  区切り線が画面外にはみ出していました。棒グラフも同じ不具合でした。どちらも桁数で計算します。
  表は 3 段階で端末幅に収縮し、収まらない場合は折り返さずモデル別の内訳列を落とします。
  `--follow` も固定 140 桁ではなく実際の幅に合わせて列幅を配分します。
- **ライブダッシュボードに前フレームの残像が残らないように。** curses は全角セルを数え違えるため、
  差分更新が「既に一致している」と判断したセルを書き換えず、セッションのコスト表に前のタブの数値が
  残ることがありました。毎フレーム全面再描画するようにしています（`touchwin()` では不十分で、
  ウィンドウを再コピーしても同じ古いモデルと差分を取るため）。
- スクロール位置の表示を表の内容の上ではなくヘッダー行と区切り行に配置。一覧ペインが行数以上に
  広がらないように修正。キー操作バーが右下セルに書き込んで毎フレーム描画に失敗していた問題を修正。

### Changed
- **Unicode の記号が正しく描画されない端末向けの描画オプションを追加。** `--ascii`
  （`--glyphs=ascii|unicode`）は棒グラフ・罫線・区切りを `# . - | ->` で描画します。これは
  **出力言語が `ja` のときの既定**になりました。日本語環境の端末は Ambiguous 幅を 2 桁で
  描画する設定が多く、フォントもシェード記号より仮名・漢字を優先して選ばれるためです。
  英語出力は従来どおり Unicode を使います。`--ambiguous-width=1|2` は Ambiguous 文字を
  何桁として扱うかを指定します（この設定を報告する端末は存在しないため、推測はしません）。
  `--debug[=PATH]` は描画環境と失敗した curses 書き込みを記録します。変更されるのは
  **描画用の記号だけ**で、日本語ラベルはいずれの場合も Unicode のままです。

## [0.18.0] - 2026-07-28

### Added
- **ScalarDB / ScalarDL の実装判断を、バージョン固定の公式ドキュメントに基づかせるように。**
  [OKF-ScalarDB-ScalarDL](https://github.com/wfukatsu/OKF-ScalarDB-ScalarDL) バンドル —
  developers.scalar-labs.com の全ドキュメントを製品ごと・バージョンごとに分割したもの
  （ScalarDB 3.14–3.18、ScalarDL 3.10–3.13、ScalarDB Community 3.4–3.13、計 1,800 概念）—
  を git submodule として `knowledge/okf-scalardb-scalardl/` に組み込み、スキルがモデルの記憶や
  バージョン不定の「latest」ドキュメントではなく、**プロジェクトが実際に動かしているリリース**を
  根拠に回答するようにした。
  - `rules/okf-knowledge-bundle.md`（新しい共有契約）: バンドルの解決（submodule →
    `~/.cache/nexus-architect/` への shallow clone → 「バージョン非固定」と明示した上での
    オンラインドキュメント）、読む前に**製品・バージョン・エディション**を確定、スキル群に対応
    づけた `lifecycle_phase`（design / implement / operate）で概念を絞り込み、バージョンを跨いだ
    回答の禁止、各概念の正規 `resource` URL の引用、依存のピン留めには frontmatter の
    `patch_version` を使用 — `rules/dependency-versions.md` / `work/version-decisions.json` の
    フローに接続する。
  - `tools/update-okf-bundle.sh` + `/architect:update-knowledge`（新スキル、haiku）: バンドルの
    リモート取得・更新・確認 — 引数なしの *ensure* は未取得のときだけ取得、`update` は最新を
    取得（submodule のポインタが進むので、固定するにはコミットする）、`status` は解決パス・
    ローカル/リモートのコミット・収録バージョンを表示。

### Changed
- **3 プラグイン横断で 19 スキルがバンドルを参照するように。** `architect`: `design-scalardb`
  （Context7 はフォールバックに降格）、`design-scalardb-analytics`、`select-scalardb-edition`
  （エディション判定を frontmatter の `editions` / `feature_status` で検証）、
  `generate-scalardb-code`（API シグネチャ・設定キー・例外のリトライ可否は、固定したリリースの
  `implement` フェーズ概念を根拠にする）、`review-scalardb`（指摘の根拠として `resource` URL を
  引用）、`define-requirements`、`migrate-database`。`scalardb`: `docs` はバンドル優先の検索に
  変更し、WebFetch は「バージョン非固定」と明示するフォールバックに降格。`build-app`・`model`・
  `config`・`crud-ops`・`jdbc-ops`・`error-handler`・`scaffold`・`review-code`・`migrate`・
  `local-env` にはナレッジグラウンディングの注記を追加。`product`: `design-architecture` は
  ScalarDB / ScalarDL の適合性判断をバンドルに基づかせる。
- エントリドキュメントを同期: `CLAUDE.md`（Rules & References 行・Conventions・コマンド
  リファレンス）、`AGENTS.md` と `OMNIGENT.md`（グラウンディング規則 + 更新コマンド）、
  `README.md`（`--recurse-submodules` での clone、新セクション **ScalarDB / ScalarDL Knowledge
  Bundle**）、`rules/scalardb-coding-patterns.md`（ルール索引の先頭にバンドルを掲載）。

## [0.17.7] - 2026-07-27

### Documentation
- **コード生成と配送の呼び出し方を明文化。** コード生成スキルはカタログには載っていたが、
  使い方が書かれていなかった — `/architect:pipeline` の外にあること、どの順で連鎖するか、
  各スキルが何を前提とするかがどこにも書かれておらず、さらにバックログ配送のスキル群
  （`export-backlog`・`deliver-backlog`・`implement-backlog`・`review-issue`・`merge-issue`）は
  `CLAUDE.md` には記載があるのに `README.md` と `docs/skill-reference*` には**まったく載っていなかった**。
  - `README.md`: Quick Start にコード生成と配送の入口を追加。新セクション **Code Generation &
    Delivery** で4つの経路と、最も重要な違い — 経路 A は `generated/` 配下の使い捨てスキャフォールド、
    経路 B はプロジェクトの実ソースツリーに書くマージ対象コード — を提示。**Backlog Delivery** の
    コマンド表を新設し、Implementation & Codegen の表に *Requires* 列を追加。依存グラフに手動拡張
    ティアの説明を追記し、v0.17.6 のフラグとプロジェクト設定を説明する **Dependency Versions**
    セクションを新設。
  - `docs/getting-started.md` / `_ja.md`: §5「コードの生成」、§6「バックログ経由でのコード配送」、
    §7「依存バージョンの選択」を新設（既存の ScalarDB / 移行セクションは 8・9 に繰り下げ）。
  - `docs/skill-reference.md` / `_ja.md`: 実装の表に *前提* 列と手動拡張ティアの注記を追加し、
    スキルごとのモデルと役割を示す **バックログ配送** セクションを新設。

### Fixed
- `CLAUDE.md` に「手動拡張ティアは `/architect:start` 経由でも呼べる」と書かれていたが、これは誤り。
  `start` は `skill-dependencies.yaml` のフェーズしか実行せず、コード生成スキルを一切参照していない。
  記述を実態に合わせ、新しい呼び出し手順への参照を追加した。

## [0.17.6] - 2026-07-27

### Added
- **依存バージョンは pin する前に必ず調べる。確認するかどうかはユーザーが選べる**
  （`rules/dependency-versions.md` — 新しい共有契約）。従来のコード生成スキルは、モデルの記憶や
  本リポジトリ自身のスキル内サンプルからバージョン番号を書いていた。そしてそれはドリフトする —
  `config`・`local-env`・`migrate`・code-patterns はいずれも ScalarDB `3.16.0` を pin していたが、
  `spring-boot-integration.md` は `3.17.0`、実際の現行安定版は `3.18.0` だった
  （`gh release list -R scalar-labs/scalardb` と
  `repo1.maven.org/.../scalardb/maven-metadata.xml` で確認済み）。記憶から書いたバージョンは
  未検証の主張であり、古いバージョンは実際のビルドにそのまま流れ込む。

  対象はバージョンを pin するすべての生成物 — Gradle / Maven、`package.json`、イメージタグ、
  Helm / Terraform / Kubernetes、CI ランナーイメージ:
  - **記憶からバージョンを書かない。** エコシステムごとに参照先を明記した:
    `repo1.maven.org/.../maven-metadata.xml`（`search.maven.org` の solr は既定の並び順が
    バージョン順では**ない**ため、古いリリースを最新のように返す。使わない）、
    `npm view <pkg> dist-tags --json`（`latest` タグ。`next`/`canary` ではない）、
    `gh release list`（`Pre-release` 表示が明示される）、Docker Hub / Terraform レジストリ API
    （Terraform の versions 配列は**未ソート** — semver で自分で並べる）、
    `helm search repo --versions`、LTS / EOL 日付は `endoflife.date/api/<product>.json`、
    互換性の記述は context7。
  - **「最新」ではなく「安定」を選ぶ。** プレリリースは除外、`:latest`/`stable` のような可変タグは
    使わない、そのエコシステムが LTS を定義しているなら LTS を優先（多くの場合 LTS は最大の番号では
    ない）、EOL のラインは pin しない、出たばかりのメジャーは既定採用せずフラグとして扱う、
    対象プロジェクト既存の lockfile / BOM / 親 POM は "latest" より優先（作業のついでに無関係な
    依存を上げない）、そして最後に相互互換性で全体を判定する — 各々の最新版の組み合わせは
    しばしば動かない。
  - **決定を記録する。** バージョン決定表（採用 / 最新安定版 / リリース日 / 情報源 / 理由 /
    却下したもの）を成果物に書き、`work/version-decisions.json` にミラーして 7 日間再利用する
    （`--refresh-versions` で再解決）。並列サブエージェントや後続スキルが同じライブラリに
    異なるバージョンを pin することを防ぐ。
  - **調べられなかった時に推測で埋めない。** プロジェクト既存の pin にフォールバックし、
    `verified: false` と理由を記録してユーザーに提示する。

- **`--confirm-versions` / `--no-confirm-versions` と `options.confirm_versions`。**
  解決したバージョン群をユーザーに確認するか、黙って採用するかは設定可能: 実行単位はフラグ、
  プロジェクト既定は `work/pipeline-progress.json` のオプション、未設定なら対話実行では確認し
  `--auto` では確認せず採用。`/architect:start` と `/product:start` が出力言語と一緒にこの設定を
  尋ね、`init-output` が初期値を書き込む。設定に関わらず必ず確認するケース: 参照に失敗した場合、
  現行の選択肢が出たばかりのメジャーのみの場合、既存 pin が EOL の場合、ダウングレードなしに
  互換な組み合わせが存在しない場合、有償エディションや private レジストリが必要な場合。

### Changed
- バージョンを pin するすべてのスキルに contract を接続: `/architect:generate-scalardb-code`、
  `/architect:generate-infra-code`、`/architect:implement-backlog`（Step 5 — 一度解決した
  バージョンをサブエージェントに渡す。既存 lockfile は拘束的）、
  `/architect:design-infrastructure`（バージョンとサポート期限を併記）、
  `/product:generate-frontend`（React / Vite / Storybook の互換性を明示）、
  `/scalardb:scaffold`（Step 4 を新設）、`/scalardb:config`、`/scalardb:local-env`、
  `/scalardb:build-app`、`/scalardb:migrate`。
- 本文中の古い pin が「現在の正解」として読まれないようにした: `config`・`migrate`・`local-env` の
  schema-loader コマンド・migrate ルーターの `SCALARDB_TARGET_VERSION` はバージョン非依存の
  プレースホルダに変更し、code-patterns・`spring-boot-integration.md`・移行テンプレートには
  参照ルールを指す「これは日付付きサンプル」バナーを追加した。
- `/scalardb:local-env` から可変タグ `:latest` を排除した — compose ファイルは再現性のために
  具体的なタグを pin する必要がある。
- エントリードキュメントを同期: `CLAUDE.md`（ルール表・規約・フラグ）、`AGENTS.md`（Codex が使う
  シェル参照コマンド）、`OMNIGENT.md`、`skills/common/progress-registry.md`
  （`options` ブロック全体を表として明文化。`confirm_versions` を含む）。

## [0.17.5] - 2026-07-27

### Added
- **Epic / Sub-Epic / Issue のチェックリストを進行に応じて更新するようになった**
  （`skills/common/backlog-checklists.md` — 新しい共有契約）。従来のバックログ系スキルは
  ステータスラベル・進捗コメント・manifest は更新していたが、トラッカー上のチェックボックスは
  誰も更新していなかった。GitLab / GitHub はタスクリストを進捗カウンタとして表示するため、
  実装・マージが完了した Issue でも受入基準と親のタスクリストのボックスが未チェックのまま残り、
  Epic を見る全員に対して実際の進捗を過少報告していた。チェックリストは 2 種類で、
  それぞれ更新責任を持つスキルは 1 つだけ:
  - **子アイテムのタスクリスト**（Epic の `## Sub-Epics`、Sub-Epic の `## Issues`）→
    `/architect:merge-issue`。しかもその子が実際に `done` になった時のみ（`done` を確定させるのは
    マージだから）。
  - **受入基準**（Issue の `## Acceptance Criteria`）→ `/architect:implement-backlog`（実装済み）→
    `/architect:review-issue`（検証済み）。

  全スキル共通のルール: 根拠がある時だけチェックし、意図ではチェックしない / 本文はその場で
  `[ ]` → `[x]` のマーカーのみを書き換える（`backlog-manifest.json` から本文を再生成しない —
  人間の編集を破棄してしまうため）/ 再実行は冪等 / レビューや revert で基準が満たされていないと
  判明した場合は理由を明記してチェックを外してよい / GitLab ネイティブ Epic・GitHub sub-issue
  経路では親がリンクを持ちタスクリストが存在しないためスキップ / `--dry-run` は本文を書き換えない。

### Changed
- **`/architect:export-backlog`** が両方のチェックリストを未チェックの `- [ ]` ボックスとして
  生成する（受入基準は 1 件 1 ボックス、子アイテムも 1 件 1 ボックス）。自身は何もチェックしない。
  Given/When/Then は 1 ボックスの *中* に収める — 散文として書かれた基準は下流のスキルが
  チェックできないため。
- **`/architect:implement-backlog`**（Step 7）がコミット済みコードで満たした受入基準を
  チェックし（根拠はコミット / テスト / ドキュメント）、未チェックのまま残したボックスを
  同じ進捗コメントに列挙する。親のタスクリストは触らない — Issue は PR/MR がマージされるまで
  done ではない。
- **`/architect:review-issue`**（Step 5）が PR/MR を上げる前にチェックリストとレビュー判定を
  突き合わせる: 確認できた基準はチェック、覆った基準は理由を Issue に書いてチェックを外し、
  未達のまま残るものは PR/MR 本文に明示する。
- **`/architect:merge-issue`** が未チェックの受入基準を **Step 2 の確認ゲート** で提示する
  （プリフライトには意図的に入れていない — 「プリフライトは全項目必須」という不変条件を
  弱めないため）。Step 4 では当該 Issue の Sub-Epic 内のボックスを、さらにその Sub-Epic が完了した
  場合は Epic 内の当該 Sub-Epic のボックスをチェックする。ユーザーが waive した基準はマージ
  コメントに記録し、完了に見せるためにチェックすることはしない。
- **`/architect:deliver-backlog`** に、チェックボックスは進捗の *出力* であり再開の入力では
  ないことを明記した。ステージ判定は従来どおり `impl.status` とトラッカーのラベルから読み、
  ずれているボックスは担当スキルが直すべき不具合として扱う。

## [0.17.4] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — v0.16.2〜v0.17.3 の全作業レビューで見つかった曖昧さ3件を解消。**
  いずれも検証済みの挙動を変えるものではなく、従来は導出可能だが暗黙だった点の明文化。
  - **単独起動時のモード判定を明記。** `--issue` なしで、かつ他スキルの一工程としてでもなく起動された
    場合は、解決された root がモードを決める — `generated/` 配下なら Scaffold、それ以外は Delivery。
    Delivery ではトラッカーへの書き込み前に `--issue` が必須で、参照する Issue が無い実行では
    コミットは作業ブランチに載せつつ、ドリフト所見はユーザーへの報告のみとなる。
  - **`findings` セクションの書き手とタイミングを明記。** 内容を生むのは Step 5 の検証だが、記載は
    Step 4 のセクション表のみで、初回実行の書き手が不在だった。Scaffold モードでは Step 5 が検証後に
    書くことを明記し、Step 4 側の記載は「前回の所見が既に存在する再実行」を扱うものと位置づけた。
  - **安定キー一覧の情報源を一本化。** SKILL.md の散文と契約テストの `STABLE` 集合に二重管理されて
    おり、同期はコメント頼みだった。テストが SKILL.md の「Section keys are stable (…)」の一文から
    一覧を parse するようになり、当該文が消えた場合はハードフェイル、ファイルが単体でコピーされた
    場合はフォールバック一覧で検査を継続する。検証済み: 8キー全て parse され、両フィクスチャと
    フォールバック経路がすべて PASS。

## [0.17.3] - 2026-07-26

本リリースの内容はすべて、バックログ配送経路を実地で動かした結果として得られたものです — マーカー契約を
実在の `/product:generate-frontend` スキャフォールドに対して、Output Location インターロックをスクラッチ
リポジトリで、Step 1 のサブエージェント委譲を実プロジェクトで、そしてトラッカーへの全書き込み経路
（ステータス遷移・進捗コメント・PR 連携・マージ・クローズ・ロールアップ）を実作業項目ではなく使い捨て
リポジトリに対して実行しました。

### Fixed
- **`/architect:merge-issue` — 親ノードの完了が manifest に届くようになった。** Step 4 の記述が
  "update the node"（単数）で、しかも Issue にしか存在しない `pr.merged` や merge SHA と併記されて
  いた。そのため Sub-Epic/Epic をトラッカー上で `status::done` にしても manifest には何も書き戻され
  なかった。実在の35ノードのバックログでまさにこの状態を観測 — Issue 27件は全て `impl` を持つ一方、
  Epic と完了済み Sub-Epic 4件には `impl` キー自体が無かった。`deliver-backlog` は `impl.status` を
  読んで resume するため、完了済みの Sub-Epic を未着手と誤認する経路になる。Step 4 はロールアップが
  動かした全ノードを更新するようになり、`pr` 系フィールドは Issue のみに限定された。
- **`/architect:export-backlog`・`/architect:deliver-backlog` — manifest の `labels` 配列は作成時の
  シード値であり現在値ではない。** 作成時に付与された内容（`status::todo` と type/domain ラベル）を
  記録するだけで以後更新されず、ステータスはトラッカーと `impl.status` にある。実バックログでは全
  ノードが `status:todo` のままなのに、トラッカー側は done 7 / doing 9 だった。現状は誰も読んで
  いないため実害は無いが resume ロジックの罠になるため、`export-backlog` にフィールドの正体
  （`--update` 時のみ書き換わることも含む）を明記し、`deliver-backlog` には状態を `impl.status` と
  トラッカーから読むこと、`labels` からは読まないこと、食い違い時はトラッカーが正であることを明示した。
- **`/architect:generate-docs` — インベントリダイジェストが観測値と推論値を区別するようになった。**
  Step 1 の委譲を実行して設計自体は検証できた（haiku の Explore が6項目すべてを埋めたダイジェストを
  返し、独立に検証済みの数値・コマンドと全件一致、ソースの貼り付けも捏造もゼロ）が、穴が判明した —
  `package.json` に `engines` の宣言が無いにもかかわらず「Node.js 18+」をインベントリとして断定して
  いた（Vite 5 の要件からの推論）。結論は正しいが、オーケストレーターはダイジェストしか持たないため
  観測と推論を区別できず、推論が事実として README に流れ込み、本スキルの中核規律を無効化する。導出値は
  `inferred: <値> (<根拠>)` と明示することが必須となり、根拠付きで書くかヘッジする扱いになった。
- **`/product:generate-frontend` — 再生成が上書きする旨を事前に告げるようになった。** 出力先自体は
  正しい（再実行での置換が前提だからこそ `adapt-change` がこのスキルを再実行する）が、再実行が出力先
  配下の手編集を破棄することへの警告が皆無だった。`adapt-change` が可逆性を担保している一方で、実際に
  書き込む当人が沈黙していた。上書きする旨を明示して確認を取り（`--auto` 時を除く）、`--out=<path>`
  による併存の選択肢を提示し、手で保守されるフロントエンドに育った時点で `generated/` の外へ移すべき
  ことを明記した。

### Added
- **`skills/implement-backlog/output-location.test.sh`** — Output Location インターロックを挙動として
  検証。`reports/`・`generated/`・`work/` を含む通常の `.gitignore` を持つスクラッチリポジトリを構築し、
  `check-ignore` が `generated/` 配下の source root を拒否して該当ルールを提示すること、ワークツリー内の
  実在する `services/` root を受理すること、ドキュメントのコミットが `feature/<issue-id>-<slug>` に
  Issue 参照付きで着地し意図したファイルを stage すること、git が無視するパスでは何も stage されず
  コミットが空コミットではなく拒否されることを確認する。11項目、失敗時 exit 1。

### Changed
- 両 CHANGELOG のリンク参照ブロックが陳腐化していた — `CHANGELOG.md` は `0.8.2` で止まり、タグ付き13
  バージョンが未リンクな上、作成されたことのないタグを指す壊れた `[0.7.0]` リンクが存在し、
  `CHANGELOG_ja.md` には参照が1件も無かった。両方に既存タグと1対1対応する参照を揃えた。
- `docs/codex-gap-analysis_ja.md` の「80 skills」を **87**（architect 50 / product 26 / scalardb 11）に修正。

## [0.17.2] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — 領域の挿入と撤去が正確な逆操作になった。** 再実行テストにより、
  マーク付き領域の周辺空白が未定義であることが判明。撤去 → 再挿入で元のファイルが再現せず、
  サイクルを繰り返すたびに空白だけの差分ノイズが残っていた（レビュー可能であることが存在理由の
  ファイルにおいて実害がある）。規則を明文化 — 領域と前後は空行ちょうど1行で区切る（ファイル
  先頭/末尾に接する場合を除く）、撤去は領域＋後続の空行1つ（EOF 隣接なら直前の1つ）を取る、
  ファイル末尾は改行1つで空行2連続は作らない。規則を書く前に検証済み: この規則の下で、中間位置と
  EOF 隣接の両方について撤去 → 再挿入がバイト一致し、撤去/追加を5サイクル繰り返してもドリフト
  しない。

### Added
- **`skills/generate-docs/marker-mechanics.test.py` — オーナーシップマーカー契約を挙動として
  検証。** SKILL.md はマーカー規則を散文で記述しているため、後の編集が再実行安全性を静かに壊し
  得た。5つの性質にわたる17項目を検査 — その場更新でマーカー外の散文がバイト単位で不変かつ領域が
  重複しないこと、再適用が no-op であること、撤去が他のコンテンツに触れないこと、安定キー一覧外の
  キーが更新・撤去の両方で拒否されること、挿入と撤去の往復がバイト一致し繰り返してもドリフト
  しないこと。埋め込みフィクスチャで自己完結して動作し、パスを渡せば実 README も検査可能。
  失敗時は exit 1（`hooks/*.sh` の CLI 規約に準拠）。

### Changed
- CLAUDE.md の検証に関する記述に本テストを追加し、陳腐化していたプラグインバージョンの記載
  （`0.15.0`）を削除。3プラグインが同一バージョンを共有し一括で bump される旨に改め、リリース
  フローにタグ作成と GitHub Release の手順を追記。

## [0.17.1] - 2026-07-26

### Fixed
- **`/architect:generate-docs` — ドリフト所見の置き場と、生成セクションの撤去規則を追加。**
  実在の `/product:generate-frontend` スキャフォールドに対して本スキルを実行したところ、3つの
  欠落が判明した。
  - **Scaffold モードにドリフト所見の置き場が無かった。** Step 5 は「ユーザーに報告し Issue に
    追記」と規定していたが、Scaffold モードにはトラッカーが存在せず、実行時にセクションキーを
    その場で発明せざるを得なかった。安定キー一覧に `findings` を追加し、モード別の記録先を表で
    明示 — Delivery モードでは **Issue** にコメントとして追記（トラッカーが記録媒体であり、
    ドキュメントには書かない）、Scaffold モードでは **`findings` セクション**に記載。いずれの
    場合もドリフトを散文で解消してはならない（コードが行っていない整合をドキュメントが主張して
    しまうため）。
  - **撤去規則が無かった。** 後続の実行で正当性を失ったマーク付きセクション（解消済みのドリフト、
    削除されたサービス、消滅した対象面）は、マーカーごと削除して実行レポートに列挙する。古い
    生成セクションが残るのは、無いことより悪い。削除可能なのは安定キー一覧にあるキーのみで、
    手書きコンテンツには触れない。一覧外のキーの発明も禁止（次回実行時に領域を発見できなくなる）。
  - **git 管理外の対象で生の git エラーが出ていた。** Delivery モードは git ワークツリー外では
    コミットできない旨を明示し、リポジトリを必要としない Scaffold モードを提案するようにした。

  検証結果（マーカー無しの手書き README を対象）: 元の散文は 24/24 行が温存され、生成領域はすべて
  安定キーのマーカー内に収まり、検証工程は実プロジェクトに対してコマンド 6/6・パス 18/18 の実在を
  確認したうえで、当該 README の実在する記述不備を3件検出した。

## [0.17.0] - 2026-07-25

### Added
- **`/architect:generate-docs` — 生成・実装されたコードのドキュメント（`architect` プラグイン、新規
  スキル）。architect プラグインは 50 スキルに。** コード生成スキルと `implement-backlog` が
  コードを出力する一方で、それを説明する README や `docs/` を作る工程が存在しなかった。本スキルが
  その工程を担い、両方の経路に定位置を持つ。
  - **2つのモード。** *Scaffold* は `generate-scalardb-code` / `generate-infra-code` /
    `/product:generate-frontend` の後に `generated/` を対象とし、コミットしない（再生成可能な
    領域のため）。*Delivery* は作業ブランチ上の解決済み `source_root` を対象とし、Issue 参照付きで
    コミットするため、コードと同じ PR/MR にドキュメントが載る — git に無視されるドキュメントは
    PR に到達できないため、`git check-ignore` とワークツリー内チェックを踏襲。
  - **その場での更新。** オーナーシップマーカー（`<!-- nexus:begin:<section> -->` …
    `<!-- nexus:end:<section> -->`）により再生成対象を本スキルが書いた領域のみに限定。人間が
    書いた散文は保持し、マーカーの無い手書き README は確認なしにその場で書き換えない。
    セクションキー（`overview`・`build-and-run`・`configuration`・`layout`・`api`・`operations`・
    `traceability`）は安定しており、再実行時は同じ領域を更新する。
  - **存在するものを書く。** 内容は実際のコード・ビルドファイル・設定から導出し、設計レポートは
    *why* のみを供給する。検証工程で、記載した各ビルド/実行/テストコマンドが実在するビルド
    ターゲットに裏付けられているか、リンクとパスが解決するかを確認し、コードのインベントリに
    無い設定キーやルートを排除し、設計とコードの乖離は散文で埋めず所見として報告する
    （Delivery モードでは Issue に追記）。
  - **コストティアリング実行。** ソースではなくダイジェストを保持する薄い sonnet オーケストレーター。
    コードのインベントリ化・設計意図の抽出・検証は haiku、ページ執筆はページ単位の並列 sonnet、
    opus は判断が重い設計解説（2PC 境界、整合性モデル、障害・復旧セマンティクス）のみ。

### Changed
- **`/architect:implement-backlog` — 実装コードを記録する Step 5b を新設。** 実装（Step 5）と
  レビュー（Step 6）の間で `/architect:generate-docs --scope=changed --source-root=<resolved>
  --issue=<iid>` を実行し、ドキュメント変更を同じ作業ブランチにコミットする。これによりコードと
  ドキュメントが1つの PR/MR でレビュー・マージされる。スキップはドキュメント対象の変更が無い
  場合に限り許容され、その理由を進捗コメントに記録する必要がある。サブエージェント割当表・
  Desired Outcome・Acceptance Criteria も併せて更新。
- **`/architect:deliver-backlog`** — ステージ (a) に、implement 工程が README/`docs/` の更新を
  同じ PR/MR へ運ぶことを明記。
- `generate-scalardb-code`・`generate-infra-code`・`/product:generate-frontend` から
  `generate-docs` への downstream 参照を追加。CLAUDE.md の manual extension tier に
  **コード生成 → `generate-docs`** の固定順序を記載。AGENTS.md のモデルティア・README.md・
  `docs/skill-reference{,_ja}.md` も同期。

## [0.16.2] - 2026-07-25

### Fixed
- **`/architect:implement-backlog` — マージ対象のコードを `generated/` ではなくソースツリーへ出力。**
  本スキルが生成するのは成果物であり、コードは `feature/<issue-id>-<slug>` にコミットされ、
  `/architect:review-issue` が PR/MR でレビューし、`/architect:merge-issue` がマージする。にもかかわらず
  デフォルト出力が `generated/` だったため契約が矛盾していた — `generated/` は再生成可能な
  パイプライン出力であり、対象プロジェクトでは `reports/`・`work/` と併せて git-ignore される
  ことが多く、`git add` が黙って何も stage せず、空コミットによって実装 → レビュー → マージの
  連鎖が破綻し得た。新設の **Output Location** セクションで source root の解決順を定義
  （`--out` → `shared-context/decisions.md` に記録された `source_root` → 既存のリポジトリ
  レイアウト → グリーンフィールドではユーザー確認のうえ `services/{service}/`）し、解決結果を
  `decisions.md` に記録することで Epic 配下の全アイテムが同一の出力先を使うようにした。
  Step 4 では、コード書き込み前に 2 つの事前チェックを必須化 — `git check-ignore -q <source_root>`
  が exit 1（無視ルール不一致）であること（それ以外の exit は git エラーとして提示し、安全と
  みなさない）、および root が対象ワークツリー内に解決されること。Step 5 では実装サブエージェントを
  解決済み root 内に限定し（外部への書き込みが必要な場合はスコープを広げず停止して報告）、
  各コミットが意図したファイルを実際に stage したかを `git show --stat` で検証し、空コミットは
  レビューへ進めず Output Location へ差し戻す。`generated/` はワンショットのコード生成スキル
  （`generate-scalardb-code`・`generate-infra-code`・`generate-frontend`）用の意味を維持し、
  使い捨てスキャフォールドが目的の場合は `--out=generated/<service>/` で従来どおり選択できる。
  `templates/output-structure.md` と CLAUDE.md のコマンドリファレンスも新しい契約に同期。

## [0.16.1] - 2026-07-25

### Changed
- **`/architect:implement-backlog` — サブエージェントによるトークン最適化実行。** スキル本体を薄い
  **sonnet** オーケストレーター（従来は opus）とし、重い工程をモデルティア別サブエージェントへ委譲。
  新設の「Sub-Agent Execution & Model Assignment」セクションに割当を明文化: 共有コンテキストパックの
  導出は並列 sonnet（Step 1）、Epic・兄弟 Issue・設計レポートのダイジェスト化は haiku の Explore
  （Step 3）、Epic 横断契約に対するミニプラン起案は opus（Step 4）、実装はまとまり単位の sonnet
  （判断が重い設計のみ opus へ昇格、Step 5）、Epic 整合性判定とロールアップレビューは opus
  （Step 6）、進捗コメントと impl-log ミラーの下書きは haiku（Step 7）。コスト規則も明示化 —
  オーケストレーターはレポート本体ではなくダイジェストのみ保持し、各工程は足りる最安ティアを使用
  （opus は計画と整合性判断のみに限定）。AGENTS.md のモデルティア表と CLAUDE.md のコマンド
  リファレンスも同期（モデル切替のないランタイム向けにセッションモデルのまま委譲構造を維持する
  指針を追記）。

## [0.16.0] - 2026-07-24

### Added
- **Backlog Delivery スキルファミリ（`architect` プラグイン、新規5スキル）** — 生成済みレポートを
  GitLab/GitHub 上のマージ済みコードまで届ける一連のワークフロー。**architect プラグインは 49 スキルに。**
  - `/architect:export-backlog` — product/architect のレポートから Epic（What/Why）→ Sub-Epic
    （What/Key Results）→ Issue（How）の3階層バックログを起票。レビューファースト
    （`reports/backlog/backlog-plan.md` + `backlog-manifest.json` を承認後にリモート書込）、冪等な
    再実行、GitLab ネイティブ Epic＋スコープドラベルのフォールバック、GitHub ラベル＋タスクリスト
    方式、全階層へのトレーサビリティ ID 引き継ぎ、全ノードへの `status::todo` 付与。
  - `/architect:implement-backlog` — Epic 全体の整合性を保ちながら選択アイテムを実装。親 Epic と
    同一 Epic 配下の兄弟を参照し、共有エンジニアリングコンテキストパック
    （`reports/backlog/shared-context/`: アーキテクチャガードレール・コーディング規約・ユビキタス
    言語・データ契約・NFR 予算・ADR-lite 決定ログ）と照合し、共有ブランチ契約
    `feature/<issue-id>-<slug>` 上で `generated/{service}/` にコードを出力。Epic/Sub-Epic/Issue へ
    進捗を追記し、軽量＋オンデマンド（`--review-epic`）の整合性レビューを実行。指定がなければ
    `status::doing` のアイテムをユーザー確認のうえ選択。
  - `/architect:review-issue` — 実装済み Issue を Epic 全体の観点（親 Sub-Epic/Epic＋関連 Issue）で
    レビューし、`[B]` ブロッカーは修正サブエージェントによる有界ループで自動修正
    （`--max-fix-rounds`＋無進捗検知。非収束時は Issue に「判断が必要」コメントを書き
    `status::blocked` にしてユーザーに確認）。ブロッカー解消後は Issue 紐付きの PR/MR を起票して
    承認待ちで停止。各ラウンドの指摘は重複排除されたプロジェクトナレッジベース
    （`shared-context/review-knowledge.md`、`KN-` エントリ）に蒸留され、以降の計画・実装が参照する。
  - `/architect:merge-issue` — 承認済み PR/MR を厳格なプレフライト（open・Mergeable 判定・承認・
    CI green・コンフリクトなし）と明示確認ゲート（スキップは `--yes-merge` のみ、プレフライトは
    スキップ不可）の背後でマージし、Issue をクローズ（`status::done` の単一権限）、Sub-Epic/Epic の
    進捗をロールアップ、Sub-Epic 完了時に Epic 統合レビューを起動。
  - `/architect:deliver-backlog` — Epic 配下の各 Issue を implement → review →（人間の承認）→
    merge の順に駆動する半自律オーケストレーター。`backlog-manifest.json` から再開し、人間ゲートで
    ハード停止。`--yes-merge` なしでは自動マージしない。
- **共通ステータス語彙** — `status::todo/doing/review/done/blocked`（GitHub は `status:` 形式）を
  ファミリ全体で共有。export-backlog が seed し、下流スキルが遷移させる。

## [0.15.0] - 2026-07-15

### Added
- **`architect` プラグイン: `/architect:estimate-token-cost` スキル** — architect パイプラインを
  コードベースに対して実行した場合のトークン使用量と USD コストを見積もる。事前見積もりモデル
  （コード行数 → 取り込みトークン → キャッシュ調整後の課金入力、typical/low/high の3バンド）と、
  `work/token-usage.json` の実測値による較正（部分実行時は残フェーズを外挿）を組み合わせる。
  インフラ・ライセンス・運用コストを扱う `/architect:estimate-cost` とは別物。
  **architect プラグインは 44 スキルに。**
- **フェーズ別トークン使用量の自動記録（`hooks/record_token_usage.py`）** — フェイルセーフな
  フック（`Write|Edit|MultiEdit|Task|Agent` の `PostToolUse` と `Stop`/`SubagentStop`）が
  セッショントランスクリプトを差分解析し、課金トークン（入力/出力、キャッシュ読み、5分/1時間
  キャッシュ書き込み、Web検索リクエスト）をパイプラインフェーズに帰属させる：`in_progress`
  フェーズ優先、次に新たに `completed` へ遷移したフェーズ（保留バケットを回収）、いずれも
  なければターン終了時に `_unassigned`。`work/token-usage.json`（フェーズ×モデル台帳 + USD）と
  `work/token-usage.jsonl`（追記専用監査ログ）を出力。初期化済みパイプラインプロジェクト外では
  不活性。並列サブエージェントの発火は flock で直列化し、message id はチャンク境界をまたいで
  重複排除。
- **`skills/common/references/model-pricing.json`** — モデル価格（期間限定の導入価格を含む）、
  キャッシュ倍率、サーバーツール価格、事前見積もりヒューリスティクスの単一ソース。記録フックと
  見積もりスキルが共有する。
- **`rules/token-pricing.md`** — 台帳スキーマ（`token-usage-v2`）、帰属の意味論と注意点、
  見積もり手法、サブスクリプション課金と API 課金の違いを記載。`CLAUDE.md` の Rules & References
  表から参照。

## [0.14.0] - 2026-07-13

### Added
- **インプット要件ガイド（`docs/product-input-requirements.md`・
  `docs/architect-input-requirements.md`、EN/JA）** — 各プラグインのパイプラインを実行する際に
  利用者が用意すべき情報をまとめたドキュメント（エントリーポイント、必須／推奨インプット、
  対話モードと `--auto` モード、フェーズごとのヒアリング項目、product→architect のハンドオフ）。
  README・`getting-started`・`skill-reference`・`AGENTS.md`・`CLAUDE.md` からリンク。

## [0.13.0] - 2026-07-07

### Added
- **`product` プラグイン: `/product:name-product` スキル** — プロダクトを**アルファベット・アクロニム**として
  命名する：各文字が英単語の頭文字になる短く発音可能なラテン文字名で、名前自体が価値フレーズに展開される。
  ビジョン/ポジショニングに根ざして候補を絞り込み、1 案を推奨する。任意実行（`full` プロファイルに含む）。
  新ルール `rules/product/naming-frameworks.md` を追加。**product プラグインは 26 スキルに。**
- **Omnigent 互換レイヤー** — `OMNIGENT.md` とローダー（`tools/omnigent/load-skill.sh`）により、
  汎用マルチエージェント・オーケストレーターが約 90 個の `SKILL.md` を無改変で実行できる。ローダーは
  `plugin:skill` 名をファイルパスに解決し、翻訳プリアンブルを出力し、`${CLAUDE_PLUGIN_ROOT}` を展開する。
  非侵襲（スキルファイルの変更なし）でテスト付き。

### Changed
- **`AGENTS.md` のモデル階層推奨を現行の product 26 スキルに同期**（16 opus / 10 sonnet）。各スキルの
  `model:` frontmatter と両依存マニフェストに一致。

### Fixed
- **入れ子 migrate サブスキルの陳腐化フラットパス（12 ファイル 30 箇所）** — 実行可能な `cd` ブロック、
  Related Skills、出力ツリー、抽出スクリプトのコメントが入れ子化前のパス
  （例: `skills/analyze-mysql-schema/...`。正しくは `skills/migrate-mysql/analyze-mysql-schema/...`）を
  参照していた。
- **ドキュメントのドリフト**: README のスキル数を修正（77 → 80）。CLAUDE.md のモデル階層表を修正
  （`analyze` = opus、`report` = haiku）し、product の階層リストを全 26 スキルに補完。CLAUDE.md に
  `/product:design-architecture` を追加。スキルリファレンス（EN/JA）に `/product:create-domain-story` と
  `/product:design-system` を追加。`generate-ui-mock` の説明を実際の駆動源（ドメインストーリー +
  デザインシステム）に更新。
- **パイプラインの範囲を明確化**: `skill-dependencies.yaml` 外の architect 12 スキル（インフラ、
  セキュリティ、オブザーバビリティ、DR、実装、コード生成、コスト見積、セキュリティ調査）を
  `/architect:pipeline` が実行しない**手動拡張ティア**として明記し、pipeline スキルの「全スキル」の
  記述を実態に合わせて修正。
- **product→architect ブリッジ成果物を受け手側で宣言**: `design-microservices` が `architecture.md` /
  `tech-stack-fitness.md` を、`design-api` が `api-design.md` を任意入力として明記（再導出でなく
  リファインするセマンティクス）。
- レビューフェーズの `parallel_with` 宣言を対称化。見出しを `Desired Outcome` / `Decision Criteria` に
  正規化（5 スキル）。scalardb ユーティリティ 5 スキルの説明に「Use when」トリガーを追加。`workflow/` と
  `research/` に位置づけ README を追加。README にドキュメント言語ポリシーを追加。Codex 監査ドキュメントに
  時点スナップショット注記を追加。getting-started（EN/JA）に `samples/ec-monolith` の導線を追加。
  define-requirements の brainstorm ドキュメントの陳腐化した `research/` ファイル名を修正。

### Documentation
- getting-started ガイド（EN/JA）に `/product:generate-frontend` を掲載。

## [0.12.0] - 2026-06-29

### Added
- **`product` プラグイン: `/product:generate-frontend` スキル** — ナビゲート可能な UI モックとアクティブな
  デザインシステムから、**実行可能な React + TypeScript フロントエンド**を `generated/frontend/` に生成する。
  画面を **Atomic Design** で分解し（デザイントークン → atoms → molecules → organisms → templates → pages）、
  デザインシステムの各 `CMP-` を対応する原子レベルのコンポーネントに、各 UI モック画面をページにする。
  コンポーネントは **CSS Modules + CSS 変数**でスタイリングし、デザイントークンのみを参照する（生値は使わない）。
  ストーリーフロー（`next`/`prev`）は **react-router** で配線し、各コンポーネントを **Storybook** に variant/state
  ごとの story として登録する。自己完結でインストール可能な scaffold（React 18 + Vite + Storybook 8 + TS）を出力する。
  新ルール `rules/product/atomic-react-storybook.md` を追加。トレーサビリティに `COMP-`/`PAGE-` ノードを
  `CMP-`/`TOK-`/`STORY-` への Upstream 参照付きで記録する。spec フェーズの `generate-ui-mock` の後に実行する。
  **product プラグインは 25 スキルに。**

### Changed
- **`product` プラグイン: `/product:start` が `generate-frontend` を選択式ステップとして提示**するようになりました。
  UI モックの後に、実行可能な React + Storybook フロントエンドを生成するか対話的に尋ね（インタラクティブ）、
  `--auto` ではプロファイルに従う（`ux-to-spec` / `full` に含まれる）。新フラグ `--frontend` / `--no-frontend` で
  選択を強制でき、決定は `work/pipeline-progress.json` → `options.frontend` に記録する。このステップは非ブロッキングで、
  後続フェーズは生成コードではなくモックを参照する。

## [0.11.0] - 2026-06-26

### Changed
- **`product` プラグイン: `/product:generate-ui-mock` がクリックで遷移できるナビゲート可能なプロトタイプを生成**
  するようになりました。これまでの画面が独立した単一 HTML ファイル群だった状態から、ドメインストーリーの
  番号付きアクティビティ順に画面を並べ、各画面の「フローを前進させるアクション」を次のアクティビティの画面への
  実際の `<a href>` リンクにします。これにより、ストーリー全体をクリックで端から端まで辿れます。各画面には
  戻る/次へのナビゲーションと `step N of M` 表示、分岐は対象画面へのリンク、ストーリーごとのフローインデックス
  （`{STORY}-index.html`）を入口として追加します。ファイル名は決定論的（`{STORY}-NN-{slug}.html`）で、ソースに
  欠けているステップは無効化した `TBD` リンクとして表示します（デッドエンドは作りません）。トレーサビリティに
  画面間の `next`/`prev` エッジを記録します。

## [0.10.0] - 2026-06-24

### Added
- **`product` プラグイン: `/product:create-domain-story` スキル** — ペルソナ起点のドメインストーリーテリング。
  アクターはペルソナ（`PER-`）、アクティビティはジョブストーリー（`JOB-`）をジャーニー（`JNY-`）順に並べたもの、
  ワークアイテムは扱う対象から導出する。各ストーリーは「あるペルソナが主要ジョブを遂行する」ハッピーパスの
  シナリオで、ペルソナ×ジョブ単位でスコープする（境界づけられたコンテキストは `--domain` による任意の拡張）。
  UX フェーズの、ジャーニー／ポジショニングの後・UI モックの**前**に実行し、`reports/01_ux/domain-stories/` を
  `STORY-` トレーサビリティ付きで出力する。`/architect:create-domain-story` の product パイプライン版。
- **`product` プラグイン: `/product:design-system` スキル** — **分離管理**のデザインシステムを構築または
  `--import` で取り込む。構築はポジショニング／ペルソナ／ビジョンから **W3C DTCG** トークン
  （color/type/spacing/radius/elevation/motion）を WCAG コントラストゲート付きで導出。`--import` は既存システム
  （Tailwind config / DTCG JSON / Figma Tokens / CSS テーマ）を同一スキーマへ正規化する。出力は `reports/` 配下では
  なく専用の `design-system/<name>/` ツリーに置き、semver の `manifest.json` を持ち、複数の名前付きシステムを
  併存でき、**standalone**（いつでも単独実行可能）。アクティブなシステムは
  `work/pipeline-progress.json` → `options.design_system` に記録する。新ルール
  `rules/product/design-system.md` を追加。**product プラグインは 24 スキルに。**

### Changed
- **`/product:generate-ui-mock` がストーリー駆動＋デザインシステム適用に** — 画面は各ペルソナ×ジョブの
  ドメインストーリーから導出し（1 アクティビティ ≒ 1 画面操作）、アクティブなデザインシステムでスタイリングする。
  各 self-contained 画面に `tokens.css` をインライン注入し、`--fidelity=lo`（トークンのみ）または
  `mid`（トークン＋`CMP-` コンポーネントスタイル）で描画する。システム未設定時はアドホックな lo-fi へフォールバック。
  画面は `STORY-`/`CMP-` もトレースする。
- **UX フェーズの順序** — `full` プロファイルで `create-domain-story` と `design-system` をポジショニングの後・
  `generate-ui-mock` の前に実行し、モックが「選択された流れ」を「共有の視覚言語」で描けるようにした。

## [0.9.0] - 2026-06-24

### Added
- **`product` プラグイン: `/product:design-architecture` スキル** — 境界づけられたコンテキスト・
  API レイヤー・データモデル・非機能要件を統合してランタイムの全体アーキテクチャを生成し（Mermaid の
  構成図 / クリティカルパス / デプロイ・スケーリングの 3 ビュー）、定型チェックリスト
  **Kong（API Gateway）・ScalarDB・ScalarDB Analytics・ScalarDL** に対する**技術適合度評価**を
  成果物の根拠に基づいて実施。各技術に **採用 / 条件付き採用 / 不採用** の判定と採用理由・配置を出力する。
  ScalarDB / ScalarDL の「採用」は architect プラグインの ScalarDB パイプラインへの橋渡しとなる。
  出力は `reports/03_domain/architecture.md` と `reports/03_domain/tech-stack-fitness.md`。
  `full` プロファイル（`define-nfr` の後の総合ステップ）と依存グラフに追加。新ルール
  `rules/product/architecture-and-tech-fitness.md` を追加。product プラグインは 22 スキルに。
- **product → architect ハンドオフ契約（`docs/design.md`）** — `product` の成果物が `architect`
  プラグインのインプットとしてどう橋渡しされるかの単一の真実。4 つの SKILL/ルールファイルで宙吊りに
  なっていた `design.md` 参照を解消。成果物マッピング（成果物ごとの ID 接頭辞 → `define-requirements`
  の成果物、§1.3）、`product` が供給しない設計上のギャップ（§1.4）、クロスプラグインの
  **トレーサビリティ書き戻し**契約（`FEAT-→FR-` リンク、`NFR-` の verbatim 再利用、§1.5）、
  正典の**適応エンジン**仕様（§7）を定義。

### Changed
- **`/architect:define-requirements` が product 成果物を取り込む** — `reports/0*_*/` の product
  レポートを自動検出し、product の ID を引き継ぎ、`tech-stack-fitness.md` を ScalarDB 適用判定の
  prior として利用し、`FR-`/`NFR-` ノードを `work/traceability.json` へ書き戻す。
- **`/architect:start`・`/architect:pipeline` の product 認識** — 前段でハンドオフ検出を行い、
  product レポートを渡してグリーンフィールドパスへ誘導する。
- **`/product:map-domains`** が `CTX-` ごとに粗い整合性ヒント（`Strong`/`Eventual`/`TBD`）を出力し、
  architect のトランザクション整合性分類の起点とする。
- **`/architect:review-consistency`** がクロスプラグインのトレーサビリティ継続性を検査する。

## [0.8.2] - 2026-06-20

### Changed
- 3 プラグインのバージョンを 0.8.2 に更新。

### Documentation
- これまで architect の 43 スキルのうち 41 件しか記載していなかった
  `create-domain-story`（設計）と `review-report`（レポート）を `README.md` および
  スキルリファレンス（en/ja）に追加。
- `/architect:pipeline` のフラグ記載を実態に合わせて修正
  （`--resume-from`・`--rerun-from`・`--skip-{phase}`・`--no-scalardb`・`--lang`）。
- Getting Started / Codex 利用ガイド（en/ja）に `product` プラグインの導線を追加：
  「プロダクトの方向性（グリーンフィールド）」の起点、`/product:*` のスキルマッピング
  （`skills/product/<name>/SKILL.md`）、product のインストールコマンドを追記。

## [0.8.1] - 2026-06-20

### Fixed
- `product:` / `scalardb:` 名前空間のスキルが読み込まれないプラグイン名前空間の衝突を修正。
  マーケットプレイス マニフェストで各プラグインに明示的な `skills[]` 配列を持たせ、
  各プラグインが自身のコマンドのみを登録するようにした。

## [0.8.0] - 2026-06-20

### Added
- **`product` プラグイン**（21 スキル、14 ルール）— プロダクトビジョンから SLA/NFR までを
  対話的・検証駆動で進めるプロダクト方向性パイプライン。深い設計の前に最もリスクの高い前提を
  抽出・検証し、トレーサビリティグラフで変更を再伝播し、システム実装設計のために
  `/architect:define-requirements` へ引き継ぐ。

これにより Nexus Architect は 3 プラグイン構成（`product`・`architect`・`scalardb`）、
合計 75 スキルのツールキットになりました。

## [0.7.0] - 2026-06-11

### Added
- グリーンフィールドの起点となる `/architect:define-requirements` スキル：機能/非機能要件の
  分類、データ・トランザクション要件分析、ScalarDB 適用判断。`--input`・`--auto`・
  `--no-scalardb` をサポート。

## [0.6.2] - 2026-06-11

### Added
- ドメインストーリーテリング用の `/architect:create-domain-story` スキル
  （ドメインごとの業務プロセスを可視化）。
- 生成された HTML レポートの品質をレビューする `/architect:review-report` スキル。
- ツールキット検証用の `ec-monolith` サンプルプロジェクト。

### Fixed
- フック・スキル・マニフェスト全体のエージェント構成監査の指摘を解消。
- Mermaid バリデータのブロック解析を修復し、ユビキタス言語の用語整合ルールを追加。
- `investigate` スキルに計算手順と自己検証を追加。

## [0.6.1] - 2026-05-12

### Added
- レビュー・評価スキルでの並列サブエージェント実行。
- スキーマレポート後の `migrate-oracle` SA3/SA4/SA5 ステージの並列化。

### Fixed
- 28 ファイルにわたる多視点レビューの修正。
- 移行パイプライン全体のスキル呼び出しとネストされたサブスキルパスを修正。

## [0.6.0] - 2026-05-07

### Added
- Codex 互換レイヤー（`AGENTS.md`）：Claude Code プラグインをインストールせずに
  同じスキルファイルを Codex から利用可能に。

### Fixed
- `/architect:` プレフィックス登録を有効にするため、全 SKILL.md から `name` フィールドを削除。
- スキル監査の指摘（マニフェスト命名、フロントマター、JDBC パターン）を解消。

## [0.5.0] - 2026-03-24

### Changed
- ScalarDB 開発スキルを独立した `scalardb` プラグインに分離。

## [0.4.0] - 2026-03-23

### Added
- データベース移行（Oracle / MySQL / PostgreSQL → ScalarDB）：スキーマ抽出、移行分析、
  ストアドプロシージャ/トリガーの Java 変換。

## [0.3.0] - 2026-03-23

### Added
- ScalarDB アプリケーション開発スキル（スキーマモデリング、設定、CRUD/JDBC パターン、
  スキャフォールド、コードレビュー、移行アドバイザリ）。

## [0.2.0]

### Changed
- リポジトリを Claude Code プラグイン互換の構成に再編。

[0.22.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.22.0
[0.21.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.2
[0.21.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.1
[0.21.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.21.0
[0.20.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.20.0
[0.19.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.19.0
[0.18.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.18.0
[0.17.4]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.4
[0.17.3]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.3
[0.17.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.2
[0.17.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.1
[0.17.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.17.0
[0.16.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.2
[0.16.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.1
[0.16.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.16.0
[0.15.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.15.0
[0.14.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.14.0
[0.13.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.13.0
[0.12.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.12.0
[0.11.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.11.0
[0.10.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.10.0
[0.9.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.9.0
[0.8.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.2
[0.8.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.1
[0.8.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.8.0
[0.6.2]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.2
[0.6.1]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.1
[0.6.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.6.0
[0.5.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.5.0
[0.4.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.4.0
[0.3.0]: https://github.com/wfukatsu/nexus-architect/releases/tag/v0.3.0
