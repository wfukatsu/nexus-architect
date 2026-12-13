# システム移行ガイド

テストがほとんどないレガシーシステムを、アーキテクチャを作り直した新システムへ、証拠にもとづいて
移行するための 12 のスキルを説明します。旧システムが何をしているか、新システムが何をすべきか、
実際にそうなっているか、データ・トラフィック・所有権をどう移すか、そして最後に旧システムを
止めるところまでを扱います。

[データベース移行](database-migration_ja.md)（データベースを ScalarDB へ移す）とは別の仕事です。
両者はデータを動かすところで接します。ここでのデータ移行スキルは、スキーマと SQL について
データベース移行のスキルを再利用します。

すべてのスキルが従う規則は、節番号が通しの 3 ファイルです。`rules/migration/system-migration.md`（§1〜§9）、`rules/migration/system-migration-verification.md`（§10〜§15）、`rules/migration/system-migration-stages.md`（§16〜§21）です。このガイドは地図で、
規則ファイルが正本です。

## 全体像

```mermaid
flowchart TD
    subgraph offline["オフライン段階: /architect:migrate-system"]
        A[discover-behaviors] --> B[capture-baseline]
        B --> C[define-behavioral-contracts]
        C --> D[generate-migration-adapters]
        D --> E[verify-behavioral-equivalence]
        E --> F[assess-migration-readiness]
    end
    subgraph waves["ウェーブ段階: 個別に実行"]
        G[design-migration-bridge] --> H[design-data-migration]
        G --> I[design-cutover]
        G --> J[verify-coexistence]
        K[design-replay-shadow]
    end
    F --> G
    D --> K
    H --> I
    J --> I
    I --> L[plan-decommission]
    F --> L
```

| 段階 | 答える問い | 入口 |
|---|---|---|
| オフライン | 新システムは、旧システムがしていたこと（または誰かが承認した別のこと）をしているか | `/architect:migrate-system` |
| ウェーブ | 2 つのシステムをどう並行稼働させ、状態の所有権をどう一つずつ渡すか | 6 つのウェーブスキルを 1 つずつ |
| 終わり | 移行はいまどこにいて、旧システムを止めてよいか | `/architect:plan-decommission` |

全体に共通する考え方は 3 つです。

- **判定はツール、説明はスキル。** 「同等」「ready」「一致」「合格」「進行可能」「ブロック」といった
  判定は、すべて `tools/lib/` の Python ツールが記録済みのファイルから計算します。スキルが判定を
  書き込むことはなく、検証のたびに再計算されるので、合格しない証拠の上に「合格」とは記録できません。
- **分からないものは合格ではない。** ウォーターマークが違う比較、シナリオの主題を含まないトレース、
  外向き通信を誰も観測していない実行は `inconclusive` になり、不合格と同じく先へ進めません。
- **人にしか決められないことは人が決める。** 承認、意図的な差異、しきい値、保持期間、サインオフは
  質問され、決めた人の役割とともに記録されます。`--auto` では `unasked` と記録して、そこで止まります。

これらのスキルは本番に対して何もしません。トラフィックの取得、データの移動、経路の切り替え、
アクセス権の取り消し、削除は行いません。設計し、検査し、記録するだけです。

## クイックスタート

```bash
# オフライン段階をフェーズごとに実行し、人のゲートで止まる
/architect:migrate-system --legacy=./legacy --target=./target --scope="order handling"

# 移行の現在地を、各数値の根拠となる証拠つきで表示する
/architect:plan-decommission --status-only
```

モデルもネットワークも使わずに全体の動きを確かめるには、サンプルを実行します。

```bash
python3 samples/migration-shop/evaluate.py
```

小さなレガシープログラムと、3 サービスに分かれた新システムをループバック上で起動し、欠陥のない
新システムを検証したあと、10 種類の欠陥と 9 種類の「欠陥の隠し方」を仕込んで、すべて検出される
ことを確かめます（`samples/migration-shop/README.md`）。

## 出力先

すべて、作業対象プロジェクトの `reports/10_migration/` に書かれます。

| 種類 | ファイル | バージョン |
|---|---|---|
| コア成果物 | `migration-manifest.json`、`behavior-catalog.json`、`behavioral-contracts.json`、`behavior-mappings.json`、`evidence-index.json`、`approved-deviations.json`、`migration-baseline.json`、`migration-adapters.json`、`migration-verification.json`、`migration-readiness.json` | 共通のスキーマバージョン。マニフェストに列挙される |
| ステージ成果物 | `migration-waves.json`、`data-migration.json`、`cutover-runbook.json`、`coexistence-verification.json`、`replay-shadow.json`、`decommission-plan.json` | それぞれ独自の `schema_version`。任意で、存在すれば検証される |
| 証拠 | `evidence/…` | すべて `evidence-index.json` にハッシュつきで登録される |
| 実行状態 | `work/migration-run.json` | 追記のみ。`migration_run.py` だけが書く |

全体の検証は 1 コマンドです。

```bash
python3 tools/lib/system_migration_artifacts.py validate <project_dir>
```

## オフライン段階

`/architect:migrate-system` は、1 つのプロジェクトディレクトリに対して 6 つのスキルを順に実行し、
どこまで進んだかを記憶し、4 つの人のゲートで止まります。

| # | スキル | モデル | 作るもの | 直後のゲート |
|---|---|---|---|---|
| 1 | `/architect:discover-behaviors` | sonnet | 振る舞いカタログと、その元になったインベントリ | `catalog_review` |
| 2 | `/architect:capture-baseline` | sonnet | レガシーシステムが実際にしたことの実行記録 | — |
| 3 | `/architect:define-behavioral-contracts` | opus | 契約、マッピング、承認済みの差異 | `contract_approval` |
| 4 | `/architect:generate-migration-adapters` | sonnet | 正準モデルと、システムごとのアダプター | `adapter_review` |
| 5 | `/architect:verify-behavioral-equivalence` | sonnet | 検証ケースとその結果 | — |
| 6 | `/architect:assess-migration-readiness` | sonnet | カバレッジ、しきい値、ゲートの評価 | `readiness_decision` |

**発見。** カタログはシステムがしていることを列挙し、各振る舞いに「どう分かったか」（観測、推定、
不明）と「業務側が承認したか」を付けます。インベントリ（入口、ジョブ、テーブル、外部呼び出し）が
分母です。読めなかったものは「読めなかった」と記録されます。

**ベースライン。** レガシーシステムを 2 回実行し、したことを記録します。2 回の結果が違う振る舞いは、
その違いが説明されるまでベースラインになりません。

**契約。** 契約は、ある振る舞いについて新システムが何をすべきかと、その根拠を述べます。意図的な
違いは、責任者つきの承認済みの差異です。それ以外の違いは欠陥です。

**アダプター。** 2 つのシステムは API もスキーマもステータスコードも共有しません。アダプターが
それぞれを 1 つの正準モデルに結び付け、同じ業務シナリオを両方で実行できるようにします。アダプターは
測定器なので、専用のレビューゲートがあります。無視する項目と変換表はすべて人に示されます。

**検証。** 各ケースはシナリオを両方のアダプターで実行し、観測結果を比較します。結果は `equivalent`、
`approved_change`（違いが、差異として宣言されたとおりである）、または不一致です。

**レディネス。** 分母の 11 の次元についてカバレッジを測り、人が承認したしきい値と比べます。ゲートは
9 つの基準がすべて成り立つときだけ通ります。その中には、保存された証拠から記録済みの判定が再現する
ことも含まれます。

### 再開と、古くなった作業

オーケストレーターは次に何をするかをツールに尋ねます。会話の記憶からは決めません。

```bash
python3 tools/lib/migration_run.py plan <project_dir>
```

中断したフェーズは再開されます。フェーズの実行の外で成果物が変更されると、それを読むフェーズと、
その後ろのすべてが「古い」状態になり、古いフェーズは他の何よりも先に再実行されます。ゲートの判断は、
フェーズが完了した時点の出力に対するもので、出力が変われば改めて尋ねられます。

レディネスゲートの通過は、この実行が起動したシステムの上で、新システムが合意どおりに振る舞うことを
意味します。本番で使える状態という意味ではありません。それを扱うのがウェーブ段階です。

## ウェーブ段階

次の 6 つのスキルは個別に実行します。おおむね下の順で、`--wave` フラグのあるものはウェーブごとに
実行します。

### `/architect:design-migration-bridge`

移行をウェーブに分け、その間 2 つのシステムを並行稼働させるブリッジを設計します。各ウェーブで
どちらが各状態を所有するか、呼び出しとイベントがどう境界を越えるか、ウェーブごとの前提条件・
中止基準・ロールバックを定めます。共有される状態の書き手は、どの時点でも 1 つだけです。

```bash
python3 tools/lib/migration_waves.py plan <project_dir>
```

### `/architect:design-data-migration`

データの移し方（ウォーターマークつきの一貫したスナップショットと、その後の変更）と、両者の照合の
仕方を設計します。設計は、実データを動かす前にサンプルの変更ストリームで確かめます。

```bash
python3 tools/lib/migration_reconcile.py apply     <project_dir> stream=<json> state=<json>
python3 tools/lib/migration_reconcile.py reconcile <project_dir> source=<json> target=<json>
```

| 適用 | 照合 |
|---|---|
| 変更は何度届いても 1 回だけ適用する | 同じウォーターマークで、遅延の上限内のときだけ比較する。それ以外は `inconclusive` |
| 古い変更で新しい行を上書きしない | 欠落・余分・重複・相違のある行を報告する |
| 削除の印を残し、遅れて届いた更新で行が復活しない | 件数と合計を、ソースのすべての行について比較する |
| 正確に変換できない変更は停止するか隔離する。黙って捨てない | 隔離された変更と、行のバージョンの抜けを指摘として扱う |

数値は、文字列または整数から作る十進数です。浮動小数点数は丸めずに拒否します。この適用処理は
意味を確かめるための参照実装で、本番のパイプラインではありません。

### `/architect:design-cutover`

ウェーブごとの手順書を書きます。書き込み停止、ドレイン、照合、フェンス、所有権の移譲、経路切替、
観察の各手順に担当・確認方法・中止手順を付け、復旧目標、引き返せなくなる点、新システムが書き込みを
受ける前と後それぞれのロールバックを定めます。

手順書はリハーサルにもとづいて承認されます。リハーサルはオフライン・テスト・ステージング環境で
行い、ツールが読むログを残します。

```bash
python3 tools/lib/migration_cutover.py rehearse <project_dir> runbook=CUT-001 scenario=happy_path log=<json> environment=test
```

次のいずれかを示すログは不合格です。状態を所有していない側の書き込みが受理された。確認応答を返した
書き込みが消えた。同じ書き込みが 2 回保存された。ストリームのドレインと照合の一致より前に所有権が
動いた。手順が飛ばされた。障害が回復されていない。目標時間を超えた。承認には `happy_path` と
`failure_during_transfer` の合格したリハーサルが必要です。新システムが書き込みを受けた後のロール
バックは、専用のリハーサルに合格したときだけ主張できます。そうでなければ、手順書は引き返せなくなる
点を明記し、前進して直す計画になります。

### `/architect:verify-coexistence`

2 つのシステムが一緒に動いている状態を検証します。不変条件（保存される合計、上下限、一意性、参照、
古い読み取りの禁止、ちょうど一度だけ起きる効果）を定め、最終状態だけでなく途中の状態でも検査します。
ウェーブごとに、次の 7 つの分類のシナリオが必要です。

| 分類 | 試すこと |
|---|---|
| `old_to_new`、`new_to_old` | 境界を越える呼び出し（それぞれの向き） |
| `in_flight_at_cutover` | 所有権が動く前に始まり、動いた後に終わる操作 |
| `duplicate_event`、`reordered_event` | 2 回届くイベント、順序が入れ替わったイベント |
| `stale_read` | 書き込み直後の読み取り |
| `dependency_outage` | 相手側が止まっている |

あるウェーブで起こりえない分類は、理由と決めた人を添えて「該当なし」と記録します。

```bash
python3 tools/lib/migration_coexistence.py record <project_dir> scenario=CXS-001 trace=<json> environment=test
python3 tools/lib/migration_coexistence.py status <project_dir>
```

すべてのシナリオの最新の実行が合格したときだけ、ウェーブは進行可能になります。進行可能でない
ウェーブのカットオーバー手順書を承認すると、検証が失敗します。

### `/architect:design-replay-shadow`

実際の業務の流れを使った検証を設計します。承認されサニタイズされた業務シーケンスを、開始時点の
状態バージョン・時計・ウォーターマークとともに取得し、隔離した新システムでリプレイします。任意で、
専用のデータベース・トピック・資格情報と、本番の送信先すべての代替を持つシャドーへ、本番の
トラフィックを複製します。

```bash
python3 tools/lib/migration_replay.py scan   <project_dir> file=<json>
python3 tools/lib/migration_replay.py record <project_dir> run=<json> environment=test
```

- `scan` は、資格情報、予約済みの例示ドメイン以外のメールアドレス、カード番号、サニタイズ規則に
  反する形の項目を含むファイルを拒否します。
- リプレイは到着順ではなく、何が何を引き起こしたかで比較します。
- 本番へ、または設計が許可していない宛先へ何かが届いた実行は、他の結果がどうであれ不合格です。
  外向き通信を記録していない実行は `inconclusive` です。

このスキル自体は何も取得せず、何も複製しません。設計に記録された承認のあとで、チームのツールが
行います。

## ステータスと廃止

`/architect:plan-decommission` は 2 つのことをします。

**ダッシュボード。** 実行状態、進捗レジストリ、すべての成果物から計算します。振る舞いと未知事項、
承認済みの変更、証拠とその経過日数、レディネス、各ウェーブの手順書・リハーサル・共存状態、照合と
その遅延、リプレイ実行を示します。各数値には根拠となる証拠ファイルが付き、古くなったものは
「古い」として列挙されます。同じ入力と同じ `now=` からは同じ出力が得られるので、報告を再現できます。

```bash
python3 tools/lib/migration_status.py status <project_dir> [now=<ISO time>] [format=json]
```

**廃止ゲート。** レガシーシステムごとの計画（利用者とその調べ方、保持、アーカイブとリストア試験、
アクセス権の取り消し、ロールバックの判断、リスク、手順）と、新システムの運用保証（SLO、災害復旧、
セキュリティ、受け入れ）です。

```bash
python3 tools/lib/migration_status.py gate <project_dir>
python3 tools/lib/migration_status.py sign <project_dir> system=DCM-001 by="<役割>"
```

ゲートは次の場合に止めます。稼働中の利用者がいる（または調査期間内に利用が観測された）。依存関係の
調査が終わっていない。重大なリスクが未解決である。保持またはロールバックの判断がない。アーカイブが
試験でリストアされていない。アクセス権の取り消しが挙がっていない。運用保証が満たされていない。
ready のレディネス評価がない。サインオフは、止めるものが何もないときだけ記録され、その根拠の
フィンガープリントを持ち、根拠が変わると無効になります。計画の手順はすべて手作業です。ここにある
ツールは、何も削除せず、取り消さず、止めません。

## 判定の一覧

| ツール | 通る | 止まる |
|---|---|---|
| `migration_diff.py` | `equivalent`、`approved_change` | 不一致すべて |
| `migration_readiness.py gate` | `ready` | `not_ready` |
| `migration_reconcile.py reconcile` | `matched` | `mismatch`、`inconclusive` |
| `migration_cutover.py rehearse` | `passed` | `failed` |
| `migration_coexistence.py record` / `status` | `passed` / `clear` | `failed`、`inconclusive` / `blocked` |
| `migration_replay.py record` | `passed` | `failed`、`inconclusive` |
| `migration_status.py gate` | 止めるものなし | ブロッカーの一覧 |

## ツールに見えないもの

- ツールは記録されたものを判定します。リハーサルのログ、共存トレース、外向き通信のログに書かれ
  なかったことは、読んでも検出できません。それらを書くハーネスはチームのものです。
- 行の最後の変更が失われても、バージョンの抜けは残りません。照合は誤った行を見つけますが、適用処理
  だけでは見つかりません。
- `synthesize` のサニタイズ規則は、ファイルからは検証できません。
- サンプル自体の限界は `samples/migration-shop/README.md` にあります。

## 前提条件

Python 3.9 以降。ツールは標準ライブラリだけを使います。サンプルと検証には、データベースクライアントも
ネットワークも要りません。

## 参照先

| 知りたいこと | 読むもの |
|---|---|
| ある検査の根拠となる規則 | スキルが引用している節。`rules/migration/system-migration.md`、`rules/migration/system-migration-verification.md`、`rules/migration/system-migration-stages.md` のいずれかにあります |
| 各コマンドの入力とフラグ | [スキルリファレンス](skill-reference_ja.md) |
| 成果物の形 | 各スキルの `reference/*-shape.md` |
| 各テストスイートが守っているもの | [Test Suites](test-suites.md) の `migration_*` の行 |
| 動く例 | `samples/migration-shop/` |
