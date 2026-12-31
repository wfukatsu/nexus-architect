# Claude Code 単体での設計検査

Architect と Nexus のプラグイン、およびリポジトリの `requirements.txt` に記載された Python 依存パッケージを用意します。
各検査はプロジェクトを読み取るだけです。検査処理は Orca、他の AI、GitHub や外部サービスを呼び出しません。

まず Claude Code で次のコマンドを実行します。パスは検査対象のプロジェクトに置き換えてください。

```text
/architect:validate-design /path/to/project
```

| 確認したいこと | コマンド |
|---|---|
| 回答の衝突、適用先、保留や提案の区別 | `/architect:resolve-decisions /path/to/project` |
| 更新失敗、復旧、状態遷移、担当者の手順 | `/architect:review-failure-scenarios /path/to/project` |
| 証拠の対象、期限、改変、承認者 | `/architect:collect-evidence /path/to/project` |
| 監査をまたぐ指摘と Issue・PR の対応 | `/architect:reconcile-findings /path/to/project` |
| 再発、検証範囲、判断待ち、次の対応 | `/nexus:retrospective /path/to/project` |

入力は `reports/`、`work/context.md` と、存在する場合は `work/traceability.json` です。
[設定例と入力仕様](local-audit.md#project-inputs)を参考に、検査する範囲を `work/design-audit.json` で指定できます。
通常は汎用の検査を使います。EC 固有の検査が必要な場合だけ `profile` を `ec` にします。
状態を持つ設計では境界の再設計後に `/architect:design-aggregate`、`/architect:design-state-machine` を順に実行し、
データ層と API の設計に反映してから `lifecycle` を `true` にして検査します。

EC の `validate-design` は `operator-saved-only` と3文書の確認手順、付与票の専任操作と
操作契約・セキュリティ設計、回帰試験の前後の移行条件を照合します。
項目は[契約表の説明](orchestration_ja.md)にあります。この検査は手元の設計資料だけで実行できます。

履歴は `history` に古い順に記録し、同じ論点には同じ ID を割り当てます。
独立した解消の証拠を検証する場合は `audit_ids` で既存の監査記録を指定します。
リポジトリ直下で次を実行すると、集計だけを JSON で確認できます。

```bash
python3 tools/orchestration/local_audit.py dashboard /path/to/project
```

終了コード 0 は指定範囲で指摘なし、1 は指摘ありまたは未検査あり、2 は入力不備です。
回答の確定、独立監査での解消、実動確認、配備・納品の承認は、それぞれ別に記録してください。

## 変更の影響、監査計画、回帰検査

入力は既存の `work/design-audit.json` に必要な項目を追記します。
[設定例と入力仕様](local-audit.md#change-impact-and-repeatable-checks)に汎用の例があります。
宣言していない条件は検証の対象外です。ECの条件を使う場合だけ `profile` に `ec` を指定します。

1. 比較元の `validate` の出力を別途保管します。`hashes` を `baseline`、`decision_snapshot` を `decision_baseline` として設定し、回答変更後の `regenerate` で間接的な影響先も確認します。
2. `facts` で正本と各資料の値、`generated` で生成元と出力のハッシュを照合します。`journeys` には成功・失敗・競合・再送・復旧の経路を、`records` には記録の所有・保全条件を、`stages` には予行と適用の前提、配布物を指定します。
3. `readings` は精読と部分確認を分けます。`cross_checks` の各組は同じ独立した審査で全資料を精読する必要があります。過去の実行記録を使う場合は、マスク済みの写しを `work/audit-runs/<実行ID>/execution.json` に置きます。写しだけでは解消を認定できません。
4. `review_plan.delta` を有効にすると、変更、影響先、未解決の指摘を優先します。証拠のない資料は残します。分割時は参照資料と前回所見もバイト数に含めます。計画の作成だけで外部送信は行いません。
5. [第15回の回帰例](examples/round15-regressions.json)は対象のEC修正版の作業コピー用です。既存の項目を残して `facts` と `regressions` の両方を追加します。汎用検査で資料間の値の違いを再現できます。両方に同じ誤りがある場合は検出できません。ダッシュボードの比率には分子と分母を表示し、比較不能な値は `null` とします。

```bash
python3 tools/orchestration/local_audit.py plan "$project"
python3 tools/orchestration/local_audit.py regressions "$project"
python3 tools/orchestration/local_audit.py dashboard "$project"
```

## ECサンプルの判断と証拠の検査

PRE-UP で配布物を確定する場合は、改善計画、移行、配備、操作契約、セキュリティの `nexus-candidate` を照合する。改修は PRE-UP 完了までに済ませ、回帰試験から停止予行、上限判断、閉鎖、適用まで同じ digest を要求する。閉鎖後は適用と再検証に限る。候補変更時は回帰試験と予行をやり直し、上限と残予算を再確認する。不一致なら開放を保留する。

EC用の検査では、回答済みの根拠と[各表の列と値](local-audit.md#ec-decision-checks)を照合する。`nexus-pause-policy` は操作契約・移行・セキュリティ・基盤・配備手順に置く。旧商品登録だけが一時停止より認証・権限の拒否を優先する。判定できない場合の503は個別承認を受けた緊急閉鎖に限る。旧発注は `pause-first` とする。

`nexus-admission` は操作契約・会員集約・データ・セキュリティ・改善計画に置く。流量検査と認可済み再送の後に占有超過、重複、全体枠を順に検査する。再発行は会員ごとに通算する。停止中を含む商品名の完全一致と補充時の台帳欠落を分ける。書込みの世代長と照合キー、照合専用の分岐、決済開始の期限を確認する。`nexus-mismatch` は操作契約・決済集約・データ・セキュリティで照合する。模擬先だけが成功した場合の終結には二者確認を要する。旧注文の `owner-read-only` と全件照合の実施状況は別に記録する。

職員の認証と失効確認は `nexus-staff`、保存結果確認・不一致終結・再発行承認の権限は `nexus-private-action` に記載する。付与票8操作の `nexus-operator` と合わせて、非公開作業箱に限定する。発注は `nexus-order-retry` と OpenAPI の自動再試行回数を照合し、409後の本人による手動照合と区別する。

不一致終結の承認 `approveMismatch` と、発注以外の更新が処理を終え変更を残さなかったことの確認 `confirmNoEffect` を採用した場合は、別々の権限と職員IDの分離を検査する。新キーには本人の再承認が必要となる。操作契約・データ層・セキュリティ設計の `nexus-staff-history` に、案件終結または権限失効後の90日保全を記録する。未確定案件を保全し、通算1回の再発行済み記録は会員の存続中保持する。職員認証、追加の権限、保存期間の根拠は分けて記録する。

発注以外の更新5操作では、3文書の `nexus-confirmation` に保存結果の読取権限と、処理終了・無効果を確認する別職員の権限を記す。保存結果が見つからないだけでは新キーを許可しない。再開には本人の再承認も必要となる。読取と再開の根拠を別々に照合する。

同じ3文書の `nexus-no-effect` では、[操作別の証拠](local-audit.md#ec-decision-checks)を元の試行IDで照合する。処理権が確定なしで終了したこと、各領域の読取専用手続き、主DBの確認対象、再開の根拠を検査する。会員登録は枠の占有、管理4操作は送信待ちと EXT-02 の受領も確認する。証拠不足・矛盾は保留し、確定後の応答喪失と取り消しを区別する。

データ層の `nexus-retention` では採用済みの判断ごとに所有者、一意条件、保全開始、未確定時と期限到達時の扱いを区別する。共通部が承認参照を業務記録と同一取引で記録し、職員権限台帳は外部で管理する場合、未付与の申請は終結後、付与済みは失効後に90日保全する。照合経過は案件終結後90日、中止記録は世代受付終了と最終応答失効の両方まで保全する。未確定なら保全を続け、期限到達だけで削除しない。会員存続中の再発行上限と業務記録の一意性を維持する。

セキュリティ設計の `nexus-staff-audit` で各手続きを保持表の記録と結ぶ。保存応答の確認は参照監査だけを残し、元の業務記録を更新しない。目標構成のサービスカタログの第4列に会員・決済・共通部の記録を所有者ごとに一度だけ列挙する。

会員登録の原因別集計を採用した場合、操作契約、問題種別、データ層、セキュリティ、基盤設計の `nexus-registration-429` を一致させる。流量と占有を内部でのみ分類し、外部は同じ種別と固定タイトルを使う。流量429だけ待ち時間を返す。

移行計画、配備手順、操作契約、セキュリティ設計で `nexus-preflight` を揃える。隔離した認証試験は保守確認を待たずに行える。両方の合格後に系列更新と回帰試験を行い、同じ候補で停止・復旧の時間を別々に測る。両方の実測、事業・運用責任者による上限決定と残予算の確認を `planned-window` として計画閉鎖の前提にする。対象環境の配備・受入試験は引き続き必要となる。 改善計画にも同じ表を置き、IMP-05 の PRE-AUTH と対象環境の受入を区別する。配備手順の ELI5 で予行と候補確定の両方の採用IDを示す。改訂時刻を比較するときはタイムゾーンを揃え、根拠のない補正は行わない。

`nexus-close-owner` で共通部の照合経過と決済領域の承認・終結を区別する。決済の `closeMismatch` だけが試行ID単位でロックし、終結を1件記録する。共通部は決済の読取専用窓口から参照する。`nexus-close-record` は二者確認の項目と試行ごとの一意性を表す。`nexus-replay-identity` は先行取引でも世代とダイジェストを使う。`nexus-admin-opening` では系列更新後の回帰試験合格と環境・操作別の承認を両方要求し、移行前の例外を旧経路に限定する。[各表の列と対象文書](local-audit.md#ec-decision-checks) に従い、EC限定の採用済み判断だけを使う。

試行IDで独立して扱う場合は、`nexus-close-owner` と同じ5文書に `nexus-attempt-store` を記す。決済領域の `attempt_store` に承認と終結の記録と専用手続きを置き、成功決済の子要素と操作から外す。成功行を取得・補作成せず、元の承認行をロックし、別職員の承認を確認して終結を一度だけ記録する。確認不能なら保留する。

`nexus-close-replay` と決済の `attempt_store.replay` には同じ再要求規則を記す。再認可後、同じ根拠なら既存の終結を参照する。根拠の異なる新たな要求は拒否し、元の終結を維持して差異を照合する。`closeMismatch` と `approveReissue` は `distinct-staff-id` で別アカウントでも同じ職員IDを拒否する。`approveMismatch` がある場合は `closeMismatch` にも同じ承認の根拠を使う。

登録操作と状態機械の枠・試行回数・会員ごとの再発行上限・結果不明時の保留・終端処理を照合する。書込み各操作の `planned-or-emergency-pause`（503）、登録の `occupancy`（429）と `grant-capacity`（503）の例から再試行案内を除く。

登録の優先順は操作契約と境界設計の `nexus-registration-order` を照合する。商品名の完全一致は独立した不変条件として正例・負例を持たせ、商品登録のコマンドと復旧試験に結び付ける。エラー応答例ごとに登録簿の種別、固定タイトル、状態番号を確認する。判断の参照元を要約行に限定するときは `bindings` の `summaryPrefix` に行頭の文字列を指定する。該当する行は1行に限り、判断番号を省略せずに記す。

占有超過429は操作契約・データ層・セキュリティ設計の `nexus-failure` に記載し、再送結果と業務監査送信待ちを保存しない。操作契約の `nexus-denial` と OpenAPI の `x-nexus-failure-basis` を占有優先の根拠と照合する。停止品を含む同名商品の切替前検査は操作契約・データ層・移行計画に置き、データ層に件数を記録する。未測定の件数は `unknown` とする。移行計画の `AP-ADMIN` 開始時には `series-verified` を直接の前提に加える。

`projections` では JSON と YAML の値を参照できる。`summaryPrefix` を指定すると、発注の自動再試行回数などを指定した要約行だけで検査する。該当行が複数ある場合や、正しい値が別の行にしかない場合も不一致になる。

### 種類別の証拠

証拠行に `kind` を指定すると `work/evidence/` 内のUTF-8 JSONの `id`、`target`、`kind` と[種類別の必須項目](local-audit.md#typed-receipts)を検査する。保守は実配布物・ロック・契約・期限・確認記録を照合する。実測は `runRef` が必須。接続枠は更新中・終了中を合算し、障害試験は対象と合格条件を照合する。旧データは全件照合と未解決ゼロを確認する。停止と復旧の実測値が揃っても停止上限の判断は別に必要となる。

通知先変更は `notification-change` の運用行に `updaterRole` を指定し、`notification-run` の実測行から `changeId` で参照する。対象と件名を一致させる。申請・別人承認・反映の時刻を順に確認し、反映後の試験で会員・管理者に各1件、再送・否決で各0件、片方の通知失敗でも注文維持・再送なしを確認する。変更番号は両記録で一致させ、申請・承認・反映・試験の参照番号は分ける。宛先、個人名、ログは記載しない。提出項目は[種類別の証拠一覧](local-audit.md#typed-receipts)を参照する。

保守範囲の根拠を必須にする場合は `requireCoverage`、接続枠の初回と更新を区別する場合は `flow`、停止と復旧を残り予算と比べる場合は `requireBudget` を指定する。旧データの同時点照合では `snapshotGroup` と区分 `category` を指定し、記録の `snapshotRef` が一致することを確認する。

通知試験の `requireExecutionTime` を有効にすると、時差付きの実行時刻 `executedAt` が必要になる。変更反映から観測までの間に実行した試験だけを受け付ける。
