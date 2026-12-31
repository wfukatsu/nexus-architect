# 複数の AI で分析を分担する、既存レポートをレビューする

`/nexus:orchestrate` では、Orca で分析・ドメイン再設計・レビューを分担するか、既存レポートを指定した AI にレビューさせるかを選べます。Claude Code 単体、Codex 単体、Omnigent での実行方法は変わりません。通常の `/nexus:start` や `/architect:pipeline` では追加の CLI を探したり起動したりしません。

## ローカル検査と状態を持つ設計

[Claude Code 単体での設計検査](local-audit_ja.md) では、判断台帳、異常時の復旧、証拠、指摘履歴をローカルで照合できます。
状態を持つ設計では、境界の再設計後、データ層・API 設計の前に集約と状態機械を設計します。
Orca で分担するときは `--scope=full-design` に `--lifecycle` を付けると、この 2 工程を加えた
15 工程をプレビューできます。送信前に新しい計画を確認してください。省略時は従来の 13 工程です。

## 単体での動作確認

`work/pipeline-progress.json` のあるプロジェクトで、Claude Code から
`/architect:report-status --once --view=architect --phase=investigate` を実行します。
Codex ではインストール先の `skills/architect/report/report-status/SKILL.md` を読ませ、
同じプロジェクトで同じ指定をします。Architect のインストール先を `plugin_root` とし、
`"$plugin_root/tools/nexus-status.sh" --view=architect --phase=investigate --json`
と工程の状態・出力件数が一致することを確認します。ワーカーは起動せず、Orca の実行記録も作りません。

- MCP ツールが多い環境で Claude Code が `Prompt is too long` を返した場合は、
  `claude -p '/architect:report-status --once --view=architect --phase=investigate' --strict-mcp-config --mcp-config '{"mcpServers":{}}'`
  でこの読み取り専用の確認を再実行できます。MCP サーバーを制限するのはこの呼び出しだけです。
- Codex でスキル一覧の容量警告が出る場合は、上記のスキルのパスを明示します。
  スキルを自動検出できない場合もあるため、実際のコマンドの結果と照合してください。

## 分析を分担する

ローカル Orca の専用 worktree にあるコーディネーターから、別の場所にある Git プロジェクトを指定します。`runner` と `project` はいずれも絶対パスです。

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja
```

スキルからの呼び出しは `/nexus:orchestrate analysis /path/to/app --via=orca --lang=ja` です。言語の既定は英語です。Architect の `analysis` プロファイルを深さ `minimal` で実行し、各行の全成果物が検証に通ると次の行へ進みます。

| 順序 | フェーズと既定の担当 |
|---|---|
| 1 | `investigate` → Codex |
| 2 | `analyze` → Claude Code |
| 3 | `evaluate-mmi` → Codex、`evaluate-ddd` → Claude Code |
| 4 | `integrate-evaluations` → Antigravity、`map-domains` → Claude Code |

`--assign=analyze:codex` のように、変更するフェーズごとに担当を 1 回指定できます。担当は `claude`、`codex`、`antigravity` から選びます。送信範囲と料金を確認し、同じ引数に `--approve=<プレビューの approval 値>` を追加して実行します。入力、スキル、言語、担当、作業場所、タイムアウトを変えると再承認が必要です。タイムアウトの既定値は操作ごとに 900 秒です。

**分析ではソースコードを外部の AI に送ります。** 既定の各フェーズが受け取るのは、プレビューの `files` にある Git 管理下の作業ファイル（UTF-8、合計 1 MiB 以下）、担当スキルと参照資料、前の段階までのレポートです。`tools/orchestration/analysis.py` に列挙したソースや設定ファイルが対象です。隠しパス、生成物、未追跡ファイル、代表的な認証情報のファイル名は除外します。機密情報を検出した行を伏せ、行番号を `redactions` に表示します。自動検出には限界があります。承認前に送信内容を確認し、信頼できる Orca ホストを使ってください。

コーディネーターがフェーズ単位でレポートを検証し、`work/orchestration/<id>/output/reports/` に保存します。進捗、コンテキスト、監査記録は `output/work/` に置き、元のプロジェクトの進捗や判定は維持します。`status "$project" --run=<id>` で各担当の状態を確認できます。`output` ディレクトリを `review` の対象にもできます。失敗が確定した場合は承認済みのコマンドに `--resume=<id>` を追加します。完了分の内容を再確認し、未完了分だけ実行します。状態が未確定の担当が残る間は再開できません。既定では分析 6 フェーズで終了します。

## 実行範囲と担当を選ぶ

```bash
python3 "$runner" analysis "$project" --via=orca --lang=ja \
  --scope=review --profile=quality --jobs=2 --max-revisions=1
```

既定の `--scope=analysis` は上記 6 フェーズで 15 件のレポートを作成します。
`--scope=design` は Claude を既定の担当として `redesign` を追加し、境界づけられたコンテキストの設計とコンテキストマップを含む合計 17 件を作成します。
`--scope=review` はさらに、この設計 2 件だけを別の担当にレビューさせます。
`--reviewers=codex,antigravity` で担当を変更できます。設計者は選べません。
レビュー結果は参考情報です。ゲートの更新、コード生成、納品の承認は行いません。

| `--profile` | 担当と入力 | レビューの既定人数 |
|---|---|---|
| `balanced`（既定） | 上表の担当。ソースと完了済みの全レポートを使用 | 1 人 |
| `speed` | 各フェーズを Codex が担当。直接依存するレポートに絞り、簡潔に回答 | 1 人 |
| `quality` | 標準の担当。ソースの再確認や反例の検討を追加 | 2 人 |
| `cost` | 標準の担当。直接依存するレポートに絞り、簡潔に回答。`integrate-evaluations`、`map-domains`、`redesign` にはソースを再送しない | 1 人 |

個別の `--assign` 指定が優先されます。`--jobs=1` は逐次実行、2 または 3（既定）は同時実行数の上限です。
現行の各段階は最大 2 件で、検証が済んだ成果物から保存します。次の段階はすべての検証が終わるまで待ちます。
プレビューの `inputs` で各担当への送信範囲を確認してください。速度や費用は環境や入力によって変わります。

## 引き継ぎと修正の上限

各担当は未解決質問と判断根拠を返します。コーディネーターは根拠の引用を新しいレポートの原文と照合し、同じ質問には共通の ID を付けて `QUESTION_DEFERRED` を監査記録に残します。
後続の担当には、入力を絞った場合も質問と判断理由をまとめた `work/context.md` と、成果物間の依存を表す `work/traceability.json` を渡します。
同じ段階の別担当の結果は再試行の入力に加えません。レポートや引き継ぎ情報の変更後は再開できません。
旧形式の分析結果は `status` で引き続き参照できます。旧形式から再実行する場合は新たにプレビューしてください。

`--scope=review` では既定の `--max-revisions=0` で指摘の報告まで行います。1〜3 を指定すると、その回数を上限に修正と再レビューを行います。
重大な指摘、未解決質問への言及、または `[edit]` のない指摘が 1 件でもあれば人の確認を待ちます。
意思決定、外部情報、前工程の作業を要する指摘も残ります。
修正時は設計担当に分析レポート、直前の設計、引き継ぎ情報、指摘を渡し、ソースは再送しません。
原本の `output/` を維持して同じ階層の `revisions/01/` 以降に修正版を保存し、未解決質問を引き継ぎます。
変更がなければ停止します。実行が完了しても指摘や確認できなかった点が残る場合があります。
`latest_output`、`reviews`、`review_status`、`stop_reason` を確認してください。

## 設計範囲を広げる、失敗時の担当を決める

```bash
python3 "$runner" analysis "$project" --via=orca --scope=full-design \
  --retries=1 --fallback=design-security:codex
```

`full-design` は全13工程です。標準6工程の途中、`analyze` の直後に Codex が現行データモデルを分析します。
分析後は Claude が境界と目標アーキテクチャ、Codex が ScalarDB を使わないデータ層と API を設計します。
Antigravity は目標構成と API を基にセキュリティを設計し、Claude がその結果と同梱の Kubernetes・Terraform 資料を使って論理インフラを設計します。
`speed` や明示的な担当指定で分担を変更できます。`cost` の後続設計工程には直接の依存文書を渡し、ソースは再送しません。

API 形式の報告書は JSON から生成し、REST では OpenAPI と相互参照の検査も行います。
事前に `requirements.txt` の依存パッケージを用意してください。出力は1工程あたり合計 1 MiB までで、API 仕様の各ファイルも個別に記録します。
対象は設計までです。インフラの生成やデプロイは行いません。外部確認が必要なバージョンは未決として記録します。
境界再設計の独立レビューと自動修正は従来の `--scope=review` で行います。

既定では自動再試行を行いません。`--retries=1` は失敗した分析・設計工程を元の担当がもう1回試す指定です（追加は最大2回）。
`--fallback=工程:担当` は元の担当の試行後、指定した別の担当に1回だけ依頼します。再試行0回でも指定できます。
代替担当もインストール済みである必要があります。再設計のレビュアーは執筆を代行できません。
承認対象には試行上限と代替担当を含めます。対象は失敗が確定した場合と、完了後の成果物検査で不合格になった場合です。
起動結果や終了が不明なら再試行も再開も止めます。手動で再開すると失敗工程の試行枠を改めて適用します。

## 設計全体のレビューから実装へ引き渡す

新しい `full-design` ではコスト優先でも、調査結果を MMI 評価、統合評価、目標構成設計、セキュリティ設計に渡します。
目標構成設計とセキュリティ設計には統合改善計画も渡し、セキュリティ設計とインフラ設計にはデータ層設計も渡します。
重大な指摘に対する対策と検証手順を ID ごとに確認します。実行済みの記録は変わりません。

### 会員識別・認証情報の保管・冪等キーの一意範囲を照合する

`data-layer-design.md`、`operation-contracts.md`、`security-design.md` の判断を操作ごとに照合します。
同じ判断には3文書で共通の名前を使います。次は認証主体と会員の対応を別表に保管する例です。

| 検査 | 操作 | 会員との対応 | パスワードの保管先 | キーの一意範囲 |
|---|---|---|---|---|
| nexus-check | * | identity_links | external | none |
| nexus-check | placeOrder | identity_links | external | principal+operation+key |

個別の操作は共通行 `*` に優先します。対象外には `none`、未決には `unknown` を使います。
`consistency` には矛盾（`conflict`）と根拠不足（`insufficient`）の区別、操作、文書、行番号が残ります。
独立レビューを通過しても重大な不整合があれば引き渡しは停止します。従来の文書では
`users.issuer` と `users.subject` を必要とする設計に対応する列が見当たらない場合など、
特定の表記を検査します。自由記述の内容は引き続き独立レビューでも確認します。

### 移行中の権限と並行再送を照合する

新しい全体設計では、操作契約とセキュリティ設計の両方に
`| nexus-policy | topic | value |` の形式で各項目を 1 行ずつ記録します。
次の5項目を表に示す文書にも記録します。

| 項目 | 照合する文書 | 値 |
|---|---|---|
| `interim-admin` | `transformation-plan.md` | 管理権限を検証できるまで拒否する `deny` または許可する `allow` |
| `other-principal-key` | `data-layer-design.md` | 別主体が自分の対象に同じキー文字列を使った場合に独立して扱う `independent` または拒否する `reject` |
| `parallel-replay` | `data-layer-design.md` | 先行処理を待つ `wait`、即時競合の `conflict`、同一キーの待機期限を設ける `bounded-wait` |
| `replay-mismatch-status` | `data-layer-design.md` | 同一キーで内容が異なる場合の公開応答 `422` |
| `replay-inflight-status` | `data-layer-design.md` | 同一キーの処理中に競合を返す場合の公開応答 `409` |

操作契約、セキュリティ設計、インフラ設計には、さらに4項目を記載します。
登録時の `registration-rate-key` と認証後の `authenticated-rate-key` には、送信元別の `source`、
主体別の `principal`、両方の `both` を使います。登録を除外する明示的な回答がある場合のみ、
後者に `principal-except-registration` を使えます。OpenAPI の登録操作には `x-nexus-registration: true` を
指定します。`registerMember` と `registerUser` も登録操作として認識します。認証必須の登録で計数単位が
競合すると、操作と回答IDが表示されます。再実行の前に回答を確認してください。
共通カウンター停止時の `counter-unavailable-status`（`503`、`429`、`allow`）と
通常の上限超過時の `rate-exceeded-status`（`429`、`503`）は別々に照合します。
`nexus-policy counter-unavailable-status=503` などの承認回答は、3文書が同じ誤りを含む場合も照合できます。

セキュリティ設計とインフラ設計では、流量制限の実施場所 `rate-limit-location` を `gateway`、
`application`、`both` から選びます。`infrastructure-architecture.md` の `availability-budget` には
可用性の百分率、対象日数、復旧目標の分数をスラッシュで区切って記録します。`99.9/30/60` の場合、
復旧に60分を使うと許容停止時間の43.2分を超えるため、リスクとして表示します。実際の停止時間は別途計測します。

対象外は `none`、未決は `unknown` です。値の不一致、照合先の欠落、未決、公開応答の誤り、権限確認前の
許可は引き渡しを止めます。可用性のリスクと、本文や図から限定的に検出した差異は主要な確認事項として示します。
実際の認可と同時実行は実装後に試験します。旧版の記録は維持します。共通の指示ハッシュを使う旧版からの
初回更新は5工程が対象です。以降は工程ごとに指示の変更を検査します。

### 引き渡し前に工程の順序と復旧手順を確認する

`transformation-plan.md` では移行を `migration`、`deployment-guide.md` では初回構築を `initial`、
更新を `update` として別々に記載します。各行の先頭に表の識別子を入れます。
次の例では2工程を並行して開始できます。在庫補充を開放するには両方の試験の合格が必要です。

| nexus-step | flow | id | event | wave | provides | requires | enables |
|---|---|---|---|---|---|---|---|
| nexus-step | migration | T-06 | start | 1 | - | - | - |
| nexus-step | migration | T-08 | start | 1 | - | - | - |
| nexus-step | migration | T-06 | pass | 2 | admin | - | restock |
| nexus-step | migration | T-08 | pass | 2 | version | - | restock |
| nexus-step | migration | restock | open | 3 | - | admin,version | - |

同じ工程IDで着手 `start` と合格 `pass` を記載し、合格時の成果物に名前を付けます。
開放 `open` の `requires` には、開放条件を示した全工程の成果物を指定します。`wave` は正の整数で、
依存先を先の段階に置きます。初回構築と更新の双方から `migration/admin` を参照できます。
未定義の前提、合格条件の欠落、順序の逆転、循環依存を工程IDと記載箇所付きで報告します。
検査対象は表に宣言した依存関係です。表がない旧設計は引き渡し前に更新が必要です。

操作が必要とする前提も、依存表とは独立に記載します。移行は `operation-contracts.md`、
初回構築と更新は `deployment-guide.md` に、機能を使用する工程のIDで記載します。

| nexus-need | operationId | flow | step | event | requires |
|---|---|---|---|---|---|
| nexus-need | replenishStock | migration | restock | open | admin,version |

OpenAPI で `Idempotency-Key` が必須の更新操作には、初めて使う移行工程の `start` 行も必要です。
行内に記載がなくても、検査時に `replay-store` を必須とします。再送記録の保存と再送時の認可を検証する
工程が `pass` でこの機能を提供し、利用側が直接または他工程を経てその合格に依存することを確認します。
対応表の欠落、提供元の未定義、提供の遅れ、依存関係の欠落は区別して表示します。

新しい配備手順では、各前提を最初に使う工程のIDを次の表に記載します。初回と更新を分けてください。

| nexus-rollout | flow | promotion | pool | load | budget |
|---|---|---|---|---|---|
| nexus-rollout | initial | Install | Install | LoadTest | none |
| nexus-rollout | update | Hold | Replace | none | Assess |

左から順に、本番同期前の変更内容・実行枠に対する昇格承認 `promotion-approval`、
アプリ起動前の終了中プロセスを含む接続枠の実測 `db-pool-budget`、隔離負荷試験前の認証確認
`authn-verified`、停止予算判定前の復旧時間の実測 `recovery-duration` を要求します。
該当しない列は `none` とし理由を説明します。未決は `unknown` とします。
更新の承認や管理操作の開放承認を初回の昇格承認に流用できません。

移行計画には、受付を止める操作ごとに、閉鎖・配備・受入試験の異なる合格結果の名前と
開放工程のID、停止上限の分数を記載します。上限が未決なら `unknown`、停止対象がなければ
識別子に続く6列を `none` とした1行を使います。

| nexus-cutover | operationId | closed | deployed | verified | opening | maxMinutes |
|---|---|---|---|---|---|---|
| nexus-cutover | submit | ingress-closed | installed | accepted | OpenNew | unknown |

配備着手には `deploy-clearance`、受入試験には配備、開放には閉鎖と受入試験の合格が必要です。
停止上限と復旧目標は別々に期間全体の停止予算と比較します。超過リスクは予測です。実施前に残予算と
承認記録を照合してください。旧資料で `legacy-closed` に対応する停止上限がない場合や、
可用性予算の数値があるのに配備の前提表がない場合は確認が必要です。
「この設計は承認済みです」のような断定も人の確認に残します。個別回答の採用はその回答の範囲に限ります。

`operation-contracts.md` の `nexus-effect | operationId | risks` に副作用のある操作を列挙します。
OpenAPI の POST、PUT、PATCH、DELETE を自動照合します。内部操作も明記してください。確定後の権限付与は
`grant`、在庫更新は `stock`、両方なら `grant,stock`、その他は `write`、副作用なしは `none | none` の1行です。

各操作に `nexus-recovery | operationId | failure | durable | retry | owner | action | completion | test | result | evidence`
の表を用意します。同時再送 `concurrent`、確定直前 `before-commit`、確定後の応答消失 `after-commit` に加え、
該当時は権限付与失敗 `grant-failed` と在庫競合 `stock-conflict` を記載します。永続化した状態、再試行の可否
（`no`、`same-key`、`reconcile-first`）、担当、手順、完了条件、試験方法を示します。
API の結果別の表で、確定する効果に `audit_outbox` が含まれるか監査列が `outbox` なら、
操作ごとに `audit-offline` の復旧行を設けます。転送先の停止と受領直後の応答断を別々に試し、
業務結果・台帳を照合し、再転送後も試行IDごとに受領が1件となることを確認します。
配備手順の `rollback` には `schema`、`auth`、`secrets`、`critical-fixes` の4行が必要です。
旧版に戻す前に互換性を確認し、非互換時は `forward-only` で前進修正します。
未実施は `untested`、証跡は `-` とします。証跡付きの `passed` も独立した検証が必要です。
試験失敗や手順未決 `undecided` は引き渡しを止めます。

### 移行時の試験と根拠を文書間で照合する

新規設計では各担当への指示に次の表や拡張項目の列名が入ります。旧版の保存資料も読み込めます。
再実行時は送信前にプレビューを確認してください。費用優先・速度優先の場合も、旧経路の一覧を含む
分析資料が API 設計担当に渡ります。

| 確認すること | 照合方法 |
|---|---|
| 切替後の権限 | `nexus-legacy` のメソッドとパスを `nexus-retire` の移行先または廃止記録と照合します。利用者の切替と旧経路停止には別々の根拠が必要です。契約・移行・セキュリティの `nexus-access`、`nexus-access-test`、`nexus-grant` を照合し、管理操作を公開側に残す例外には回答済みの質問 ID を求めます。 |
| 書込み失敗後に残る記録 | 該当する OpenAPI 操作に `x-nexus-transaction` で `payment`、`stock`、`sale` のいずれかを指定します。データ層・契約・セキュリティの `nexus-failure` を操作と理由で突き合わせ、`nexus-payment` と `nexus-stock` を比較します。待機期限と競合の例は `nexus-wait`、`nexus-race` に記録し、未承認の値は `undecided` にします。 |
| 既存データの読取り | 履歴照会に `x-nexus-history` を設定し、既存の文字数、本人限定のカーソルと終端・不正位置、例外データ、新規入力の制約を示します。新規の状態と旧履歴専用の状態を分けます。審査資料に集約・状態機械・イベント台帳がなければ検証は未完了です。 |
| 復旧の再現性 | `nexus-drill` に確定直前・直後の中断、決済先との照合、通信の隔離を初回・更新別に記録します。両方で同じ記録と接続先を検査します。想定外の書込みは隔離環境で再現し、本体 DB では読取専用で差分を調べ、不一致なら受付停止を維持します。 |
| 実行と承認の証拠 | `nexus-support` には宣言と解決版を分け、配布元、公開元の保守資料、契約、確認日、期限、運用確認を記録します。`nexus-remedy` では重大問題ごとに対策、試験、結果、証拠、承認を追跡します。検査中に記載先の URL へ接続することはありません。 |
| 計画と図の一致 | `nexus-roadmap` に直接依存する全項目を書き、Mermaid 内で `Provider --> Consumer` を1行ずつ描きます。`nexus-transfer` を監査送信待ちの作成操作と図の関係 ID・送信先で照合します。`nexus-notification` には設定・役割・手順の参照 ID だけを書き、実際の宛先や秘密値は含めません。 |

集約の定義がある場合、書込み操作ごとにコマンドと、そのコマンドが守る不変条件を照合します。
単独のコマンドで名前が一意なら操作IDをそのまま使えます。別名や複数のコマンドには、
OpenAPIの操作に `x-nexus-commands` を置き、`{aggregate: AGG-001, command: issue, invariants: [INV-1]}`
のような要素を配列で指定します。`also_writes` に挙げた他の集約のコマンドも含めます。

同期決済では、通信方式表の該当する関係IDの行に `503 outcome-unknown` と書き、目標構成に次の表を置きます。

| nexus-charge | operationId | relation | status | lookup | reconcile | charge |
|---|---|---|---|---|---|---|
| nexus-charge | buy | R-10 | 503 | attempt-id | primary+provider | hold |

セキュリティ設計の順序図では、再送分岐の直前に `%% nexus-replay buy` と書きます。
`buy` は実際の操作IDに置き換え、分岐名と応答は生成指示に従います。成否不明を最優先で保留し、
異内容は処理中でも422、同内容で待機期限に処理継続を確認した場合だけ409とします。
Retry-After の最小値と処理中の応答例の待ち時間を、応答用に残る時間と比較します。
収まらないときは別要求の扱いを判断する必要があります。

決済対象の操作にはデータ層、API、セキュリティの3資料に同じ表を置きます。
決済開始の最終時刻には、それまでの処理と待機を含めます。そこに決済の上限、正の確定時間、
応答用の時間を足して元の期限内に収めます。実測で決済が速くても上限で計算します。
未承認の欄は `undecided` とします。

| nexus-settlement | operationId | lastStartMs | commitMs | uncertain | beforeCall | expiredKey | identityHours | basis |
|---|---|---|---|---|---|---|---|---|
| nexus-settlement | buy | 4300 | 100 | hold | rollback-retain | reject | undecided | undecided |

同じ3資料に承認済みの上限を別表で記載します。開始期限を早める場合は別の根拠が必要です。
決済成功と主DBの不一致の終結条件、中止後の再発注、識別情報の破棄後の重複防止が未決なら開放を保留します。

| nexus-payment-resolution | operationId | latestAllowedMs | limitBasis | unmatchedSuccess | afterAbort | afterPurge | basis |
|---|---|---|---|---|---|---|---|
| nexus-payment-resolution | buy | 4400 | OQ-191 | undecided | undecided | undecided | undecided |

決済開始の上限と、模擬先だけが成功した場合の処置は別々の回答で確認します。発注には決済集約の
`recordSuccess`、`recordDecline`、`reconcile` と各不変条件を対応付けます。操作契約と状態機械の
説明でも、取引内の仮注文と読取専用の旧履歴を区別します。

`x-replay-store` のある書込みでは `x-nexus-key-expiry` に応答の保持時間 `responseHours` と
識別情報の保持時間 `identityHours` を正の整数で示します。後者は前者以上とし、期限後・破棄後に
再実行を防ぐ方法を書きます。`expired` と `afterPurge` は `reject`、`basis` は回答済みの根拠IDとし、
未決の値は `undecided` のままにします。決済の保持時間と期限後の扱いも照合します。

決済前中止が提案段階なら `x-nexus-proposed-problems.payment-not-started` を `undecided` とし、
応答例とスキーマから除きます。承認後に提案の印を外し、再送指示なしの503の例を記載します。
どちらの場合も、全引当を戻す計画を記載します。`payment-not-started` の `nexus-failure` は
`503 | abort_marker | none | no`、`nexus-outcome` は `rollback | abort_marker | none | none` とし、
再試行を指示しません。中止記録の確定を確認できなければ処理を保留し、主DBと決済先を照合します。

`x-nexus-lookup-only` では手動照合の根拠 `basis` と、期限・流量枠・意図の検査の根拠 `controlsBasis` を
分けます。後者が未決なら `undecided` とし、`Idempotency-Intent` をパラメーターに含めず開放を保留します。
採用後は submit で照合フラグなし、または lookup で `Idempotency-Lookup-Only: true` の組だけ許可します。
元の期限を越えた待機は再認可した読取専用の照合に限ります。409の待機指定を照合条件にそろえ、
自動再送は0回、中止済みの照合は404（`aborted: 404`）とします。

販売状態の変更は同じ3資料の `nexus-sale-version` に操作ID、認証付きGETの操作ID、版の項目名、
`match`、`increment` を記載します。読取、変更要求、成功応答の版は同じ範囲の非負整数で必須とします。
旧版による販売変更は409 `state-conflict`、補充は412 `precondition-failed` とします。

付与待ちの上限を設ける場合は3資料の `nexus-grant-queue` で、上限、警告と失効の分数、作業票・受付番号の扱い、
処理中の保護、枠の一度だけの解放、本人再確認、満枠対策、回答済みの根拠IDを照合します。
再発行時には旧番号の照合手段を残し、同じ行を再利用する方式では履歴を別に保存します。
状態機械の `creation` は `initial` を `registerMember`、`reissue` を `reissueGrant`、
`to` を `PENDING`、`capacity` を `acquire-once` とします。明確な付与拒否は `confirmAbsent` で
`IN_PROGRESS` から枠を保持して `PENDING` に戻し、結果不明のときだけ `UNKNOWN` へ進めます。
`duplicate_attempt` は `{"same":"replay","different":"reject"}` とします。
満枠、同時再申請、旧番号の再送、付与結果不明を試験します。

本人確認後に付与を繰り返し拒否される場合は、本人未確認の失効と分けて同じ3資料に記載します。
試行上限は正の整数、未付与と処理終了を確認した担当者による打ち切りは `operator`、結果不明は
`hold`、終端での枠解放は `once`、再発行は `review` または `deny`、停止時間の算入は
`count` または `exclude` とし、未決の項目を明示します。

| nexus-grant-refusal | operationId | attemptLimit | termination | unknown | release | reissue | downtime | basis |
|---|---|---|---|---|---|---|---|---|
| nexus-grant-refusal | join | undecided | undecided | hold | once | undecided | undecided | undecided |

移行計画、配備手順、セキュリティ設計の `nexus-closure` の根拠は計画停止の上限だけを指します。
既存入口の使用根拠と緊急閉鎖の根拠を分け、発動条件と承認者のID、管理経路の同時閉鎖 `joint` または
先行閉鎖 `separate`、拒否優先 `deny-first` または一時停止優先 `pause-first` を記載します。
緊急閉鎖の承認方式は別の回答を得るまで `undecided` とし、個別承認を採用した場合だけ
`per-incident` とします。これらの記載で配備や再開は承認されません。

| nexus-emergency | operationId | ingressBasis | trigger | approver | adminClosure | precedence | basis |
|---|---|---|---|---|---|---|---|
| nexus-emergency | buy | OQ-177 | undecided | undecided | undecided | undecided | undecided |

旧履歴の状態が決済を伴う書込みを参照する場合、データ層設計と移行計画に同じ表を置きます。
旧行を別形式で保全し新規だけに一意制約を設ける場合は `separate` と `new-only`、
移行用IDを付けて全行に適用する場合は `assign` と `all` を選びます。未決は `unknown`、
重複が残る場合は `duplicates`、実際に照合を完了した場合だけ `checked` と記載します。

| nexus-payment-history | operationId | identity | legacy | duplicates | uniqueScope | recharge |
|---|---|---|---|---|---|---|
| nexus-payment-history | buy | unknown | read-only | unknown | unknown | no |

補充と販売変更は、拒否の結果を版不一致の `precondition-failed` と照合し、台帳欠落の
`ledger-missing` を分けて記録します。保存範囲が未決なら補充競合の復旧行は durable を
`unknown`、result を `undecided` とし、決定後は失敗表と同じ保存項目を記入します。
補充量と残数はそれぞれの上限で検査し、超過時の応答に `stock-overflow` の例を示します。

次の2行は試験計画の抜粋です。計画段階とローカルでの模擬試験は、結果と証跡の列で区別します。

| nexus-drill | flow | fault | scope | action | verify | onFailure | owner | result | evidence |
|---|---|---|---|---|---|---|---|---|---|
| nexus-drill | initial | before-commit | isolated | reconcile-first | order,stock,payment | hold | ops | planned | - |
| nexus-drill | update | before-commit | isolated | reconcile-first | order,stock,payment | hold | ops | simulated | local-run-7 |

合格と記録された場合も証跡を別途検証します。表の記載だけで配備や受付再開を承認することはありません。

### 操作を開放する前の条件を照合する

操作IDを使って移行計画と契約を結びます。未測定の値は `unknown`、拒否時の保存方針が未決なら
`undecided` とします。試験計画や記録番号を記入した後も、実施結果を別途確認します。

| 検査対象 | 確認すること |
|---|---|
| `nexus-grant-flow` | 満枠のとき新規受付だけを止め、既存の作業票は個別に照合し、権限付与だけを再試行します。却下、失効、再申請、受付番号の伝達、完了通知を別々に試験します。 |
| `x-nexus-listener` | 管理操作の入口が未決なら `closed` とし、両入口で拒否を試します。セキュリティと基盤の両図に `Operator -->\|createProduct\| Closed` のように操作IDを付けます。決定後は `Internal` または `Public` に揃え、操作別承認を検査します。 |
| `nexus-retirement-policy` | 旧経路のメソッドとパスごとに、回答と停止時の応答を照合します。利用者の切替と停止試験は別の記録で確認します。 |
| `nexus-notification-test` | 宛先の値を記載せず、設定参照、回答、変更記録を結びます。確定後の一度だけの通知、再送・否決時の抑止、通知失敗後の注文維持を確認します。 |
| `nexus-notification-evidence` | 移行計画で通知経路ごとに同じ変更IDを使い、申請・承認・反映の別々の記録、申請者と別人の承認者を示す匿名ID、境界設計の更新専用権限を照合します。変更IDが未提示なら `unknown`、欠けた項目は `-` とします。試験は未実施なら `untested`、実施済みなら `passed` または `failed` と別の試験記録IDを記載します。宛先や氏名を記載せず、実記録は運用担当が確認します。 |
| `nexus-notice` と `nexus-notice-test` | 領域をまたぐアプリ内通知について、対象領域と宛先別の重複判定キーをイベント台帳に合わせます。各宛先の失敗を個別に想定し、全宛先への試行は各1回、再試行は0回、取引は確定済みのままとします。 |
| `nexus-admin-route` | 内部管理操作の経路、役割、環境別・操作別の承認条件を分析とセキュリティの両表に記載し、OpenAPI と API5 に照合します。公開側で商品登録を拒否する場合は 404 とし、同じパスの匿名 GET を維持します。セキュリティ設計と基盤設計の図では、登録・照会を含めて内部管理操作を数え、操作IDごとに矢印を1本描きます。 |
| `nexus-audit-recovery` | 成功時と拒否時の送信待ちを個別の拒否理由も含めて照合します。`audit-offline` には `reconcile-first` を指定します。主 DB で確定を確認し、同じ試行 ID で監査だけを再転送します。宛先停止と受領直後の応答断を別々に試します。 |
| `nexus-transition` | 同期成功を処理する内部コマンドを特定し、集約単体と統合試験を分けます。同一試行の再遷移を止め、本人の再送には結果を再生し、追加決済は拒否します。成否不明時は照合します。 |
| `nexus-batch` | 親のページを先に決め、本人条件を保って親ごとに明細を上限より1件多く取得します。明細0件、上限と同数、上限より1件多い場合に親件数を維持し、最後の場合だけ続きを返します。 |
| `x-nexus-write-window` | 決済を伴わない更新は待機、応答の余裕、再試行までの遅延と実行時間を元の期限に収めます。処理中の409で打ち切る場合は再試行時間を0にし、再試行を指示しません。登録拒否は理由ごとに保存範囲と再送ヘッダーを照合します。 |
| `x-nexus-read-window` | 照会の総期限には、経過時間 elapsedMs と、429・503 の最大待機時間と retryMs を足して x-max-retries 倍した時間を含めます。Retry-After は秒、retry_after_ms はミリ秒です。追加試行なしなら retryMs は 0 とし、根拠に回答 ID または undecided を記録します。 |
| `nexus-retry` | 条件付きで最大1回なら mode を if-fits とし、当初の期限を超える試行は止めます。経過時間と再試行時間を固定せず、承認済みの上限と根拠を、追加0回の提案と未決の根拠から分けます。操作契約とセキュリティ設計にも同じ条件を記録します。 |
| `nexus-confirmation`、`nexus-denial` | 再送を止めた更新では、割当を受けた専任者が再認可後に保存結果だけを照合します。記録なしと期限切れは手動確認とし、成否不明なら保留します。再実行条件と根拠を3文書で照合し、理由別の保存内容と監査転送を復旧表に対応付けます。 無効果確認を採用した場合、別職員が処理終了と無効果を確認し、本人が再承認した場合だけ新キーを許可します。保存結果の不在だけでは再開できません。 |
| `nexus-legacy-count`、`nexus-initial` | 項目と理由ごとに調査母数、該当件数、照合件数を記録し、未測定は保留します。各状態機械の作成操作と初期状態を本文と照らし、attempt-before-transition で重複試行の応答を先に判定し、遷移の再適用を防ぎます。 |
| `nexus-upgrade-run` | 移行計画で保守確認、系列更新、認証移行、回帰試験を対応付けます。順序が未決なら保留し、両変更後に隔離環境での回帰試験を経てから開放します。再送記録を独立再評価の直接の前提に加えます。EC では回帰試験に `order-aggregate-gate` を要求し、在庫・決済・通知の各段は回帰試験の合格を開始条件にします。 |
| `nexus-pool`、`nexus-continuity` | 基盤設計と配備手順の値を照合します。割当から移行・運用・監視の予約を引き、稼働中・更新用・終了中の全プールで初回と更新の上限を確認します。待機系、時点復元、カウンター障害の試験を区別し、記録の実証を別途求めます。 |
| `x-nexus-failure-basis` | 会員・商品登録の拒否と管理操作の対象なしに、理由ごとに回答 ID または undecided を付けます。両登録には処理中 409、キー再利用 422、成否不明 503 の保存範囲も記載します。`after409: stop` では `inFlightRetries: 0` とします。`x-replay-store` がある場合は `confirmation: operator-saved-only` とし、根拠を3文書の `nexus-confirmation` と揃えます。通常の同一キー再送と、専任者による保存結果だけの照会を区別します。 |
| `nexus-operator` | 付与票の専任操作ごとに、操作契約とセキュリティ設計へ `command, entry, authentication, role, authorization, access, retry, audit, basis` の順で記録します。非公開作業箱で担当者を個別に認証し、票と操作の割当を確認します。再試行前に結果を照合し、遷移を監査します。HTTP 操作には含めません。 |
| `nexus-context`、`nexus-lifecycle` | 集約ID、領域名、主キーをモデルに照合し、在庫の数量と版、決済試行、販売状態の往復、付与票の終端、旧注文の読取専用状態を確認します。再発行は別票とし、同じイベントで枠を二度解放しません。 |
| `nexus-repository`、`nexus-invariant`、`nexus-command` | 集約ごとに本文と JSON の取得キー、不変条件、成立・拒否例、実行者、適用条件を照合します。取得キーは repository.lookups に統一し、主キーと決済の試行 ID を区別します。各操作には guard と同じ predicate を持ち、used_by でその操作を指す仕様を対応させます。 |
| 確定前の中断と承認範囲 | 全更新操作の復旧表と初回・更新の演習表で、確定直前の中断には `reconcile-first` を指定します。主 DB の確定状況が不明な間は再実行を止めます。確定後の応答喪失では同じキーで保存応答を再生します。基盤設計・配備手順の両方の要約に、保留した閉鎖の質問 ID と未決の状態を同じ文で明記します。採用済みの個別条件、未承認案、配備・再開の承認を区別します。 |
| `nexus-legacy-check` | 旧単価異常と状態の欠落・未分類を別々に記録し、切替前の検査を移行計画とデータ層で照合します。一覧の `firstPage` と詳細の上限をそろえ、他人の注文は404、明細カーソルの不正は400に分けます。 |
| `legacy_matrix` | 新規の仮状態を旧履歴と分け、旧状態ごとに全イベントの拒否を明記します。切替前検査表を操作契約・データ層・移行計画で照合し、未決の行は hold にします。 |
| `nexus-closure`、`nexus-pause` | 上限や実測値が欠けていれば計画停止を保留します。緊急閉鎖の権限と既存入口で扱える範囲は別に記録します。代替経路なしで恒久廃止が決まった操作は一時停止中も承認済みの404または410と根拠IDを維持し、実際の停止は別途確認します。 |
| `nexus-opening` | 各開放の直接の前提と同一フロー内の合格段を工程表・操作表で照合します。別の段を経て満たす前提の記載漏れと、依存をたどっても到達できない前提を分けます。 |
| `nexus-upgrade` | アプリと基盤の保守台帳を改善計画に結び、保守確認、系列更新、認証・SQL・既存動作の回帰試験、再採点、配備の順を依存図で確認します。記録された結果の裏付けは別途確認します。 |
| `nexus-auth-sequence`、`nexus-handoff` | 系列更新、認証移行、回帰試験、順序、判断根拠を記録します。更新に対する移行順は before または after です。未決なら順序と根拠を undecided とし、直接・間接の順序を付けません。両方から回帰試験へ接続し、系列更新と再送記録の ID を引継ぎ表で included とします。 |
| 会員経路の再開 | 認証切替が前提の会員登録・本人操作では、更新の工程表・開放表・操作表に authn-verified と、migration/ を付けた authn-adapter、member-link-gate、auth-cutover-gate を明記します。内部管理の図の件数は権限表と照合します。 |
| `x-nexus-rejections` | 同じHTTP状態でも拒否理由ごとに巻戻し、再送、監査と回答を区別します。再生を示すヘッダーは保存した結果を返す場合だけに付けます。 |
| `nexus-load` | 経過、待機、決済上限、応答確保分の合計を総期限と比較します。同一商品への同時発注数と補充成功率を合格値と照合し、未測定なら保留します。 |
| `nexus-outage` | 停止と復旧全体の予行時間を上限と比較し、上限が残予算内か確認します。緊急の入口閉鎖と計画切替は分けます。 |
| `nexus-readiness` | 初回と更新でイメージ作成の前提を検査し、読取負荷と更新負荷を分けます。隔離した更新試験には認証、模擬先、発注、管理認可、接続予算が必要です。間接的な依存もたどります。 |
| `nexus-support-link` | 製品ID、解決版、確認日と区分を改善計画に転記します。更新候補と採用版を区別し、証拠が揃うまで配備を保留します。 |

### 回答の出典と最終判定を照合する

台帳の出典は `work/context.md OQ-021` のように質問IDで記します。行を挿入したり並べ替えたり
した後も、検査は各IDの最新行を使います。過去の判断は `## 判断履歴` に分け、旧行は引用にします。
影響欄の課題番号は提供された課題台帳と照合します。旧資格の交換、パスワード、管理操作、
CSRF に関する明示的な記述では、対応する課題を一意に特定できた場合に番号のずれも検出します。
入口製品を尋ねた欄に計数キーだけが入っていると、再実行前に `mismatched_answers` で該当IDを返します。

元の質問への参照があり、確認済みの言い換えと適用条件が一致する場合は正本に関連付けます。
回答が同じという理由だけではまとめません。保存済みの回答が異なるときは条件の違いを確認してから
正本に回答します。正本が空欄の間は差異を残します。過去の引き継ぎは当時の形式で検証できます。

| 対象 | 照合内容 |
|---|---|
| API要件 | REST操作ごとに OpenAPI の `x-nexus-requirements` と操作契約の `operationId`、`requirement_ids` を照合します。RESTの各提供面に属する操作の要件IDをまとめ、方式選定JSONからMarkdownを再生成します。 |
| 業務規則とコード | `domain-code-mapping.md` の要約では、現行の挙動と採用した規則を分けます。要約と本文で同じ回答IDを引きます。重複明細を扱う場合は、入力上限、引当前の集約、再送時に元の明細列を比較するかどうかを区別します。 |
| 照会 | データ層の `nexus-reads` に GET と HEAD の総数、公開・本人・管理者・認証済みの各一覧、内部照会の一覧を1行で記します。空欄は `-` とし、各照会の `nexus-check` とAPIの `nexus-access` を照合します。 |
| 判断 | 操作契約と問題台帳で、回答済みのIDは「採用した条件」、未回答のIDは「判断が必要な点」に記します。 |
| 承認 | 見出しも「採用した条件」とします。回答を採用しても設計や配備の承認は別途必要です。承認を断定する表現と、未承認・承認待ち・引用例を区別して検査します。 |
| モデルの参照 | 集約・状態機械・イベントを照合したときは、目標アーキテクチャ、データ層設計、操作契約の `input_files` に3件のJSONを列挙します。追補時は初版日時を `original_generated_at` に保存し、改訂日時を `generated_at` に記します。日時には時差を含めます。`nexus-model \| AGG-001 \| STM-001 \| OrderConfirmed \| structure` のように集約、状態機械、イベントの発行元を照合します。実動試験と再採点には別の証拠が必要です。 |
| 監査転送 | 関係図と構成図の矢印には関係IDに続けて操作IDを、境界設計の送信行には関係ID・操作ID・宛先IDを記します。拒否時の転送には `declined=op1,op2` を添えます。移行計画の `nexus-transfer-test` には `nexus-transfer` と同じ項目に `deliveries` を追加し、再送後も試行ごとに1件とします。 |
| 最後の在庫 | MMI総評、移行計画、操作契約の `nexus-race` で操作IDを揃えます。残り1点に対して決済可能な2注文が競合した場合、確定はちょうど1件、残数と予約数はともに0とします。 |
| 最終判定 | 移行計画の最終検査に MMI と DDD の `nexus-rescore` を結び、指標・工程・元の採点方式・採点者・独立評価者・結果・証跡IDを記します。未実施は `pending`、未確認のIDは `-` とします。自己採点では合格にできず、合格の記載があっても第三者が証跡を確認する必要があります。 |

### 質問に回答して影響範囲を確認する

完了した13工程の実行 ID を `design_id` に指定します。1行目は初回だけ実行し、`answers` の値だけを
編集します。再実行で作成した候補では、適用済みの回答が入った状態から始まります。

```bash
python3 "$runner" questions "$project" --run="$design_id" | jq .template > answers.json
python3 "$runner" questions "$project" --run="$design_id" --answers=answers.json
python3 "$runner" questions "$project" --run="$design_id" --answers=answers.json --interactive
python3 "$runner" rerun "$project" --run="$design_id" --answers=answers.json
```

保存済みの回答に差がある場合、`questions` の該当グループにローカル比較用の `answer_comparison` が付きます。
一致した文と個別の文を、記載された質問ID・元の回答元とともに `conflicting_answers` の原文で確認します。
共通部分だけを自動採用することはありません。明示的に解決するまで標準監査と再実行は停止します。

`questions` は設計の分岐に関わる質問を先に表示し、工程ごとの選択肢、担当者、影響を残します。
`question_links` には最小番号の正本ID、元の全ID、回答元、工程、担当者、役割、適用範囲を残します。
適用範囲を限る場合は影響欄に `[scope=production]` のように記します。工程内のID、継続注記、末尾の疑問符を
除いて照合し、元IDが明記された場合は助詞「は」の直後の読点と文末の「か」の後の句点の有無も同一視します。
選択肢、担当者、役割、
適用範囲が揃う場合だけ回答を共有します。言い換えは確認済みの質問と選択肢の組に限定します。
内部操作にするかと、その入口をどこに置くかは別の判断です。旧形式の回答ファイルのIDとダイジェストは維持します。
保存済みの回答間の矛盾は `answer_conflicts` に示し、確認用の回答欄を空にします。
再実行後の `question_progress` は新規、継続、回答済みへの移行、再確認を区別し、追加の重複を `duplicates` に示します。
未回答が減らない場合は `stalled` を表示します。再実行前に適用範囲と担当者を確認してください。
回答は1行で記入します。空欄は未回答です。不明な ID、キーの重複、回答の矛盾、検出した機密情報、
`run` や `questions_digest` の不一致はエラーになります。端末で `--interactive` を指定すると、
設計の分岐、重大な指摘への影響、依存工程数の順で優先して1問ずつ提示します。番号または自由記述で
回答し、数値そのものは `:text 42` のように入力します。Enter で保留、`:quit` で終了します。
回答ごとに保存され、同じコマンドで再開できます。通常は標準入力を待たず JSON を返します。

`rerun` は変更した質問 ID、引き継ぎや文書で参照する工程、依存工程、順序、担当、入力範囲、再利用する
ファイルを表示します。変更がなければワーカーを起動しません。専用の作業ツリーで内容を確認し、
承認後に同じ引数へ `--approve=<digest>` を付けて実行します。ソース・依存関係・スキル・元の成果物を
確認し、回答を `work/context.md` に反映した別の候補を作ります。再利用したファイルはバイト単位で照合します。
失敗時は直近の完了済み設計から再度プレビューします。次の質問と監査には候補の ID を使い、
回答ファイルもその ID で作成してください。

回答を変えずに特定の工程をやり直す場合は **設計 ID** と `--force` を指定します。複数の工程を指定する場合は
`--force` を繰り返し、全工程をやり直す場合は `--force=all` を使います。実行前にプレビューを確認してください。

```bash
python3 "$runner" rerun "$project" --run="$design_id" --force=design-data-layer
```

`cache` には、各工程の再利用元、検査記録、判定理由が表示されます。回答が変わっていなければ、
指定工程をやり直した後に入力が一致した後続工程（`upstream_pending`）は再利用できます。
回答変更時は該当工程と依存工程をやり直します。ソース、スキル、指示、実行設定が元の計画と
一致しない場合は、全体設計を新たに実行します。未検証の結果や改変済みの成果物は再利用できません。
再利用した工程は試行数にも費用にも加算しません。
v1.5.0 の設計を更新する場合、新たな判断表が必要な移行計画・データ層・API・セキュリティ・インフラの5工程を
`instructions_changed` と表示します。共有する判断や質問が変わった場合は、元の報告書を
直接受け取らない後続工程も再実行の対象になります。
統合評価、境界再設計、移行計画では、認証・資格情報・冪等性・通知・管理権限について後の工程で
出た質問を既存文書の語句と照合します。送信前に `references` を確認してください。保存済みの回答が
該当する計画の担当に渡っていなければ、次のプレビューで `new_references` と `answer_scope_changed`
を表示します。`changed` が空でも対象工程を確認し、新しい計画の承認を得ます。

`nexus-policy rate-limit-location=gateway` のように明示した回答は、元の質問 ID と対応付けます。
EC 検証で使った「入口での流量集計」と「管理操作の暫定拒否」の日本語回答にも対応しています。
その他の自由記述は原文を保ち、選択肢や `unknown` から判断を推定しません。
`decisions` と `decision_scope` で根拠の ID と対象文書を確認します。決定の変更時は関係する
工程の再利用を止めます（`approved_policy_changed`）。回答同士の矛盾があれば再実行を止めます。
監査では、回答間の矛盾（`contradictory_answers`）、回答と設計の矛盾（`answer_conflict`）、
設計への記載不足（`missing_decision`）を区別します。引き渡し時にも回答と適用範囲を照合します。

### 監査前に設計を比較する

[EC サンプルの検証用回答](orchestration-ec-answers.ja.json) は、元の質問 ID
42 件を 27 問に集約したものです。当初の 4 工程版では `partial: true` の 15 問を使い、残りは空欄にします。
この入力を修正後の判定で再計算すると、上流の計画 3 工程も対象になります。
全 13 工程版では 27 問すべてを使います。実行ごとに ID が変わり得るため、今回のテンプレートと
質問の意味を照合してから転記し、新しい質問は未回答のまま残します。回答の適用は EC サンプルに
限ります。ワーカーへの送信には別途承認が必要です。

```bash
python3 "$runner" compare "$project" --design-only --baseline="$partial_id" --run="$full_id"
```

一部工程を再実行した候補を含め、完了した設計の ID を 2 件指定します。成果物、契約、追跡情報を
ローカルで検査し、ハッシュと計測値を標準出力に返します。監査記録の作成や指摘の解消判定は行いません。
差分は `--run` から `--baseline` を引いた値です。所要時間を比較する前に、マスク済みソースが同じか
（`same_source`）、適用した回答と ID が同じか（`same_answers`）を確認してください。
両方を同じ Orca 作業ツリーで実行した場合は `--local-usage="$coordinator"` で利用量を補えます。
一部のみ取得できた場合は `known_input_tokens` と `known_output_tokens` に小計を示し、
全試行分がそろうまで合計の差分を不明とします。

### 独立レビューを比較する

```bash
python3 "$runner" audit "$project" --run="$candidate_id" --reviewers=codex,claude \
  --baseline="$earlier_audit"
python3 "$runner" compare "$project" --baseline="$earlier_audit" --run="$later_audit"
```

初回の監査では `--baseline` を省略します。対象設計の回答は `--answers=<file>`、修正を1回許可する場合は
`--max-revisions=1` を指定します。比較元を指定すると、各担当に渡す資料にその文書の前回指摘が加わります。
新しい監査の実行記録に `comparison` が残ります。既存の監査同士も `compare` でローカル比較でき、
後の監査の実行記録と同じ場所に `comparison-<前回の監査ID>.json` が保存されます。
重要度別に解消・継続・新規・未確認の件数と根拠を確認します。解消には、対象を検査した独立レビュアーが
修正を示す新しい箇所を一意に引用する必要があります。単なる指摘の欠落、検査範囲の制約、曖昧な対応は
未確認です。比較元を指定した監査で重大な指摘が未確認なら、実装への引き渡しは停止します。

再監査では制約の理由（`reason`）、影響を受ける対象文書（`paths`）と前回指摘（`keys`）を記録できます。
配列は両方とも必要で、少なくとも一方に対象を指定します。対象外の指摘は個別に解消を確認できます。
旧形式を含め、文字列だけの制約はその担当の全範囲に適用します。相反する判定や複数の指摘で
使い回した引用では解消と判定しません。制約が一つでも残る場合、監査全体の承認は保留します。

監査のプレビューを確認し、同じ引数に `--approve=<digest>` を付けて実行します。各成果物は代替担当も含めて
実際の作成者を除く1名以上が担当し、全員に質問と判断の記録を渡します。1名につき上限は 1 MiB です。
`assignments` は監査対象です。`references` は参照専用の上流資料と、それを必要とする対象文書を示します。
自分が作成した資料が含まれる場合もあります。別ファイル `references.json` の資料は監査実績、指摘先、
解消根拠に使えません。`input_bytes` は対象資料、参照資料、前回指摘の JSON を合計したバイト数です。
資料が欠けている場合や容量超過時は送信を止めます。範囲の変更には再承認が必要です。
ソースは再送しません。修正回数の既定値は0です。1〜3を指定すると、手で編集できる Markdown の一意な1行内の
引用に限り、`[edit]` の指摘を作成者に戻します。`work/orchestration/<監査ID>/candidates/` の各修正案で
判断の根拠が残っていることを検査し、再度独立レビューを行います。検査範囲の制約、重大な指摘、必要資料の不足、
人の判断が必要な事項があれば自動修正は止まります。`completed` でも指摘が残り得ます。
`review_status`、`stop_reason`、`unanswered` を確認してください。

判断待ちの指摘があるときも別の文書の修正を進めるには、監査プレビューに
`--auto-edit --max-revisions=1`（上限3回）を含め、その範囲を承認します。`triage` で対象と保留理由を
確認できます。未決の質問、外部確認、一意に特定できない引用、工程の再実行が必要な指摘があれば、
該当文書全体を保留します。重大指摘、意見の不一致、監査範囲の不足、検査の制約、引き渡しを妨げる
設計矛盾がある場合は全件の自動修正を止めます。修正案ごとに独立再監査を行い、保留した指摘は
次の監査で言及されなくても記録に残し、引き渡しを止めます。

`cross_review` でデータ層、API、セキュリティの文書をまとめて読める担当を確認します。プレビューには
担当候補、実行後には全対象を制約なく確認できた担当が表示されます。共通の担当がいない場合
（`no_common_reviewer`）や容量超過（`input_limit`）は未確認です。担当を自動で追加することはありません。
担当のない文書や上限を超える送信があれば実行を止めます。同じ箇所の指摘は担当別の意見を保持してまとめ、
見解が異なる箇所を表示します。合意した修正は1回だけ依頼し、修正案が食い違う場合や
進展がない場合は自動修正を止めます。

```bash
python3 "$runner" triage "$project" --run="$audit_id"
```

このコマンドは監査 ID を使い、引用行、修正を担当するスキル、影響を受ける工程をローカルで確認します。
たとえば認証設計で引用された会員識別用の列が不足していれば、データ層設計を修正候補として示します。
重大な指摘、担当が曖昧な指摘、判断や外部確認を伴う指摘は人に戻します。再実行には別途承認が必要です。
レビュー本文のコマンドは実行しません。

### 指摘を選んで修正し、候補を独立再監査する

次の2つは別々のプレビューです。どちらも同じ監査 ID を使い、送信する際はそれぞれの承認後に
そのプレビューの `--approve=<digest>` を付けて再実行します。`key` は `triage` の指摘 ID、
`candidate_id` は1つ目の実行で得た修正後の設計 ID です。

```bash
python3 "$runner" repair "$project" --run="$audit_id" --finding="$key" --max-rounds=2
python3 "$runner" repair "$project" --run="$audit_id" --candidate="$candidate_id"
```

`--finding` を繰り返すと複数選択、省略すると全件が対象です。担当が曖昧な指摘、見解の衝突、重大な指摘、
判断や外部確認を伴う指摘は人に戻します。監査時に隔離した候補を直接編集した場合は、元の設計との
差分を先に整理します。回答を変更する場合や監査時だけ回答を適用した場合は、最初のプレビューで
`--answers=<file>` を指定します。`repair.notes`、工程別の送信範囲、`cache`、`conditional`、
`repair.predicted_recheck` を確認してください。選択した指摘は該当工程の担当者だけに資料として渡し、
影響のある工程を再生成します。再利用できるかどうかは上流の実際の結果に照らして確認します。

次のプレビューで実際の変更と依存関係から対象を再計算します。`repair.recheck`、`repair.reuse` と
監査担当を確認します。前回の担当が既定値です。変更する場合は `--reviewers=codex,claude` のように指定します。
未解決の指摘、入力変更、独立した証跡の欠落、確認上の制約がある場合は再確認します。
変更の影響がなく、内容が同じで、有効な独立監査の証跡がある文書だけを再利用します。
2回目以降も過去の証跡をたどって検証し、最初に独立監査した際の ID を維持します。
依存資料の記録がない旧形式は再確認します。参照用資料としての送信はあり得ます。部分監査で納品は承認できません。
`repair_result` に修正前後の指摘 ID、修正と監査の合計時間、利用量の測定件数と取得率が残ります。
欠損値は不明のままです。次の修正は新しい監査 ID でプレビューします。変更なし、解消を確認できない場合、
判断待ち、上限到達で停止します。上限は1〜3回、既定は2回です。

### 監査履歴を確認する

```bash
python3 "$runner" history "$project" --run="$audit_id" --format=text --lang=ja
python3 "$runner" history "$project" --run="$earlier_audit" --run="$later_audit"
```

監査 ID が1件なら比較元をたどります。複数指定する場合は古い順に並べます。既定の JSON と端末表示は
どちらも読み取り専用です。初回を基準に、重要度別の新規・継続・解消・未検証、設計 ID、根拠の位置、
未回答数、引用の重複と見解の相違を表示します。指摘数の減少を評価する前に、ソース、適用回答、監査範囲の
変更を確認します。比較元が異なる場合はその組の解消証跡を採用しません。不明値は `null` または `?`、
引用を一意に特定できない場合は行番号を不明とします。

### 引き渡しの準備

引き渡しには **監査 ID** を使います。全問回答済みで指摘・制約がなく、レビュー対象が変わっておらず、
追跡対象のソースが確定し、GitHub の取得先・送信先が指定と一致することが条件です。
段階ごとにプレビューし、その段階の承認値を付けて再実行します。

```bash
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --stage=implement --issue=I1.1
```

ランナーはローカルで引き渡しを準備します。`prepare` の承認後、隣接する Git worktree にレビュー対象のソースと
設計書、回答、追跡情報、バックログの材料を配置します。`/nexus:orchestrate delivery` はそこで対応する
Architect スキルを呼び出します。GitHub への登録前にバックログを確認します。その後はマニフェストにある
Issue のローカル ID を `implement`、`test`、`pr` に渡します。テスト時に検証した HEAD の完全な値を
品質ゲートの `commit` に記録します。PR レビューには同じ Issue・コミットに対する8段階の合格記録と
単体テストの実行証跡が必要です。`prepared` は次のスキルを開始できる状態です。
Issue 登録、プッシュ、PR 作成にはそれぞれ人の確認が残ります。自動マージは行いません。

各段階の間で次の読み取り専用の検査を行います。[検証データの形式](orchestration-evidence.md)に
従い、毎回最新のローカルファイルを渡します。これらのコマンドは GitHub に接続しません。

```bash
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --stage=backlog --evidence="$draft"
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --issue=I1.1.1 --stage=publish --evidence="$review"
python3 "$runner" delivery "$project" --run="$audit_id" --repo=owner/shop --issue=I1.1.1 --stage=ci --evidence="$jobs"
```

`backlog` には `--dry-run` の階層案を使います。プッシュ前、PR 作成前、作成後の各時点で
`publish` を実行し、書き込み前にそれぞれ承認を得ます。最新の PR の HEAD とジョブ一覧を
取得して `ci` で照合し、macOS のローカル代替分を区別して報告します。
監査を比較するときは `compare` の標準出力も保存してください。`design` には成果物と追跡情報の
ハッシュ差分、契約検査、所要時間と利用量が含まれます。未計測値は `null` です。
回答や対象範囲が違う場合は、実測差のすべてを再利用の効果とみなさないでください。

## 判断と監査の根拠をローカルで確かめる

`questions` は内容、決定者、適用範囲から同義の質問をまとめ、行が移動しても追跡できる参照を付けます。
関連するだけの質問は分けます。同じ ID が別の意味に使われた場合や回答が衝突する場合は、回答の引き継ぎを止めます。
保存済みの実行の台帳は変更しません。

`triage <project> --run=<audit>` は再利用できる承認済み回答と判断待ちの論点を分けます。
`proposal_template` をローカルの JSON にコピーし、紐付け情報、参照、既存の質問と選択肢、決定者を保持します。
新しい論点には質問、決定者、選択肢を二つ以上記入し、`recommendation` に選択肢の一つ、`rationale` に理由を記入します。
提案できない行はそのまま残します。`triage <project> --run=<audit> --proposals=<file>` で
同一プロジェクトの監査と回答に照らして検査し、根拠と影響先を表示できます。外部送信や回答の変更はありません。
明示的に承認された内容だけを別途、回答の手順で記録します。

新規のデータ層、API、セキュリティ設計では、各更新操作について `success`、`declined`、`unknown` の
3 行を `| nexus-outcome | operationId | case | savepoint | commits | audit | replay |` に記載します。
確定対象はカンマ区切り、再送は HTTP 状態コード、`reconcile` または `none`、未決事項は `undecided` です。
操作契約の `| nexus-field | operationId | side | field | presence | maxItems | reject |` には
`request` または成功コード、ドット区切りの項目名（配列の子は `[]`、ルート配列は `$`）、必須・任意・禁止の
`required`、`optional`、`forbidden`、配列の上限、入力拒否コードを記載し、該当しない欄は `-` とします。
JSON の入力項目と入出力の配列を OpenAPI と照合します。未知の項目を許さない入力では、操作の
`x-validation-status` に指定がなければ 400 と照合します。不一致には操作名と根拠箇所が付きます。

`rerun` は `artifact_impact` で成果物ごとの理由を示し、生成は工程単位で行います。`repair` では変更箇所と
波及先を再検査し、同じ工程でも独立性を証明できる成果物の監査結果だけを再利用します。作者の除外と再承認は維持します。
`history` は解消候補ごとの採否と理由を示し、一般的な前提と判定を妨げる制約を分けます。
範囲不明の旧形式の制約がある場合は未確認を維持します。`compare --design-only` は検査結果、試行数、
計測済みの入力バイト数、時間、利用量の取得率を比較します。欠測値は不明のまま残し、納品可否は判定しません。

## 回数を限定して定期実行する

```bash
python3 "$runner" schedule "$project" --via=orca --name=ec-check --interval-minutes=60 --runs=3
```

専用 worktree からプレビューし、全回分の送信先、入力、回数、費用を確認します。
この予定専用の `--approve=<digest>` を付けて再実行すると、初回を直ちに開始します。
端末を開いたままにすると、例では各回の完了から60分後に次回を開始し、合計3回で終了します。
回数は1〜30回、間隔は1〜43,200分です。常駐サービスは登録しません。

cron や launchd から呼ぶ場合は、同じ worktree と Orca 環境で絶対パスを用い、同じ引数に `--tick` を追加します。
期日を過ぎた場合だけ1回実行します。`work/orchestration/schedule-<名前>.*` の実行記録と排他ロックで重複を防ぎます。
入力が変わると承認は無効になります。失敗、中断、未解消のレビュー指摘があれば自動実行を止めます。
`--scope=investigate` なら最初の調査工程だけで再試行や代替担当を確認できます。
最後の実行の失敗が確定した場合は、同じ予定の引数から `--approve` を外し、
`--resume=<最後の実行ID>` を加えて再度プレビューします。追加の試行と送信先を確認し、
新しい承認値を指定すると、完了済みの工程を保持したまま同じ回を再開します。
復旧後は一度終了し、次回以降は元の承認値で予定を続けます。
ワーカーの状態が不明な場合や実行予約の途中で中断した場合は、その状態を手動で確認します。

## エージェント別の進捗と費用

API 方式や契約の検査で不合格になった場合、JSON の `tasks[].diagnostics` に試行番号、
担当、検査名と既知のエラー項目の出現回数を残します。同じ操作で複数回発生することがあります。
検査の生出力は記録しません。Orca が完了を確認したワーカーは、成果物が不合格でも
ローカルの利用量を照合できます。

```bash
bash tools/nexus-status.sh "$project" --view=orchestration --lang=ja --watch=5
bash tools/nexus-status.sh "$project" --view=orchestration --run="$id" --json
```

元のプロジェクトを指定します。ID 省略時は起動時点で最後に更新された実行を選びます。`--once` で 1 回だけ表示します。
外部への問い合わせは行いません。工程の時間は直近の試行分、担当別の集計は再試行を含む全試行分です。全体の経過時間には再開までの待ち時間を含みます。
トークン数と米ドル建て費用には、実行基盤から取得できた値を使います。未取得は `?`、JSON では `null` と表示します。
一部しか取得できない場合は小計と取得件数／試行数を示します。単体実行のトークン台帳は変更しません。

`--local-usage=/absolute/coordinator/worktree` を明示したときだけ、元の作業場所に対応する Claude Code のプロジェクト記録、Codex のスレッド索引とセッション記録をローカルで読みます。
時刻、タスク ID、ディスパッチ ID が一致する記録が一意に見つかった場合だけ欠損値を補います。会話本文は出力せず、実行記録も書き換えません。
候補が複数ある場合や未対応のエージェントは不明のままです。Claude の同梱単価表による参考額 `estimated_cost_usd` と、プロバイダーが返した `cost_usd` は区別します。
入力トークンにはキャッシュ分を含むため、再加算しないでください。

端末と JSON では、実行の進捗とレビュー結果を分けています。`quality` は未回答数、重要度別の指摘、
前回との差分、未確認範囲、次の対応を示します。照合の記録がない旧監査は `coverage_unknown` です。
`metrics.models` の取得率は、担当・モデル別に入力と出力の両方を取得できた試行数を重複のない試行数で割った値です。
欠損項目と理由は `tasks[].attempt_details`、再利用元は `tasks[].reused_from` に残ります。
担当の累計時間は並行処理で重なることがあります。

Antigravity は [CLI の最終結果](https://antigravity.google/docs/cli/headless/) を使います。Orca から
計測値が得られない場合、`--local-usage` で `<coordinator>/work/orchestration/usage/*.json` の
Nexus 用の計測記録（各 64 KiB 以下）を照合できます。以下の識別情報と計測値だけを保存し、
不明な項目は省略してください。会話本文や認証情報を含めないでください。作業場所、実行 ID、
タスク ID、ディスパッチ ID、時間帯が一致する記録が複数ある場合やモデルが異なる場合は不明のままです。

ローカルの収集ツールで `*.jsonl`（各 64 KiB 以下）を作る場合は、各行に同じ項目を含め、
`"result"` と同じ階層に `"event":"result"` を付けます。照合対象は最終結果だけです。
Orca が一部の値を報告済みなら、両方にある値がすべて一致したときだけ欠損を補います。
計測値が異なる場合は `counter_mismatch` と表示し、元の値を保ちます。トークン数が
すべて揃っても、提供元が料金を報告していなければ報告額は不明です。

```json
{"cwd":"/absolute/coordinator","orca_run":"run_example","task":"task_example","dispatch":"ctx_example",
 "timestamp":"2026-12-24T02:00:00Z","result":{"model":"example","usage":{"input_tokens":120,
 "output_tokens":40,"cache_read_tokens":80,"thinking_tokens":12}}}
```

## 既存レポートをレビューする

この変更を含む nexus プラグインを有効にした Claude Code、またはこのリポジトリを開いた Codex で、次のように依頼します。

```text
/nexus:orchestrate review ./app --phase=investigate --reviewers=codex,antigravity
```

1. `./app` を分析済みのプロジェクトに置き換えます。`--reviewers` には `claude`、`codex`、`antigravity` から選んだ担当をカンマ区切りで指定します。上の例で使う CLI は `codex` と `agy` です。事前にそれぞれの認証を済ませてください。
2. プレビューに表示されたファイル一覧、送信先、タイムアウト、元の設計判定を確認します。承認後に最大3つのレビューが並列で始まります。利用料や各サービスのデータ保持条件を確認してください。
3. 実行 ID を使って結果を確認します。各担当が読んだファイル、指摘、原文の引用、確認できなかった点が残ります。同じ指摘には担当者の一覧が付きます。

```text
/nexus:orchestrate status ./app --run=<実行ID>
```

`completed` は追加レビューの処理が完了したことを表します。設計の合格を意味しません。元の設計判定は `design_verdict` に表示します。判定を行わない分析だけのプロジェクトでは `null` です。元の成果物、進捗、承認状態は変更しません。

## Orca を使う場合

ローカルの Orca に**分析対象とは別のレビュー専用 worktree** を用意します。互いに親子関係のないディレクトリを使い、その worktree のルートから、分析対象を絶対パスで指定します。専用 worktree に他の案件のファイルや秘密情報を置かないでください。

```text
/nexus:orchestrate review /path/to/app --via=orca --phase=analyze --reviewers=claude,codex,antigravity
```

- Orca のターミナルかチャットから実行します。`orca status --json`、`orca worktree current --json`、`orca agent installed --json` で状態を確認できます。
- 承認後に新しい Run を作り、各エージェントに個別の入力コピーを渡します。レビュー中は Task の状態を監視し、Run、Task、Dispatch の ID を保存します。
- 作業ディレクトリは各担当で分けていますが、同じ worktree を使うため相互にアクセスできる可能性があります。OS 側でも権限を制限し、不要な接続先を無効にしてください。終了時に入力コピーを削除します。Orca や各サービスには履歴が残る場合があります。

## Python から直接使う場合

プラグインを入れ替える前でも、このチェックアウトの実行プログラムを使えます。以下は直接 CLI を呼ぶ例です。Orca の場合は専用 worktree から、両方のコマンドに `--via=orca` を追加して実行してください。

```bash
runner="/absolute/path/to/nexus-architect/tools/orchestration/runner.py"
project="/absolute/path/to/app"
python3 "$runner" review "$project" --phase=analyze --reviewers=claude,codex
```

初回はプレビューだけです。ファイルも実行履歴もプロジェクトに書き込みません。内容を確認した後で、出力の `approval` の値を次のコマンドに指定します。

```bash
python3 "$runner" review "$project" --phase=analyze --reviewers=claude,codex \
  --approve="<確認したapprovalの値>"
```

入力や担当が変わると、古い値では起動できません。この値は確認した条件の識別に使います。実行者の認証や権限管理はホスト側で行ってください。

## 対象の絞り込みと再開

- [依存関係マニフェスト](../skills/common/skill-dependencies.yaml)にあるフェーズ名を `--phase` で指定します。複数回指定できます。省略時は完了した architect コアフェーズのうち、内容の重複する統合レポート生成工程を除きます。統合レポート自体は `--phase=report` で選べます。
- 1回の入力上限は合計 1 MiB です。大きすぎる場合はフェーズを絞ってください。送信するのは検査済みのテキストレポートです。ソースコードや進捗ファイルは含めません。マスキング検査に通っても、組織の機密情報を外部と共有できるかは別途確認が必要です。
- タイムアウトは各処理で既定900秒です。`--timeout=300` のように1〜7200秒で設定できます。
- `work/orchestration/<実行ID>/execution.json` で各担当の進捗を確認できます。失敗が確定した場合は、承認済みの実行コマンドに `--resume=<実行ID>` を加えると、同一の入力で失敗した担当だけを再試行します。
- `unconfirmed` は Orca 側の終了を確認できない状態です。二重起動を避けるため、自動再試行は行いません。Orca で記録済みの Dispatch を確認し、処理が停止したことを確かめてから改めて実行してください。
- 同じプロジェクトで追加レビューを同時に複数開始することはできません。従来の単体実行にはこの制限が及ばないので、レビュー中のレポートの更新は避けてください。
