# ScalarDB アクセス制御の検証結果

ScalarDB Cluster のアクセス制御が実際にどう動くかを、動作中のクラスタで測った結果です。測定は
`samples/scalardb-access-control/`（検証 45 件: ユーザー、権限、ロール、ABAC）と
`samples/scalardb-oidc-access-control/`（検証 69 件: OIDC のトークンとクレーム、PostgreSQL 接続、
アクセス制御を有効にしたサービス間トランザクションと分離構成）によるもので、このページはその要約です。
`docs/scalardb-access-control-verification/` 配下のファイルは、サンプルが実行のたびに書き出す記録です。
ここから導いた設計規則は `rules/scalardb/scalardb-access-control.md`、OIDC でエンドユーザーごとに絞り込む実装方法は
`docs/scalardb-oidc-access-control_ja.md` にあります。

English: [scalardb-access-control-verification.md](scalardb-access-control-verification.md).

## 設計で知っておくべきこと

| 分かったこと | 検証 | 設計への影響 |
|---|---|---|
| スーパーユーザーは、すべての権限チェックと ABAC ポリシーを通過する | D1 | 「データを読めない管理者」は作れない。スーパーユーザーは少数にし、利用を検知する |
| `INSERT` は `UPDATE` なしでは付与できず、書き込みには `SELECT` が要る | B2, B3 | 追記専用・書き込み専用のアカウントは作れない |
| バックエンドのデータベースに直接接続すると、タグに関係なく全行が読める | E1 | 権限とポリシーが縛るのは ScalarDB のユーザーだけ。バックエンドの認証情報と到達経路も設計に含める |
| 行に書き込めるユーザーは、その行のデータタグを下げられる | D11 | 書き込み権限は、機密区分を下げる権限でもある |
| タグのないユーザーは何も読めず、タグのない行は誰にも見えない | D2, D6 | ポリシーは閉じる側に倒れる。タグを付けずに投入した行は見えなくなる |
| 読めない行への `UPDATE` と `DELETE` は、エラーなく成功し、何も変えない | D8 | アプリケーションは「エラーなし」を「完了」と扱えない |
| 読めない行のキーへの `INSERT` は競合で失敗する | D15 | キーが存在することは漏れる |
| どのユーザーも、全ユーザーの一覧と他人の権限を参照できる | A5 | アカウント名と権限は秘密にならない |
| 初期のスーパーユーザーは `admin`、パスワードは `admin` | A2 | クラスタに到達できるようになる前に変更する |
| グループの権限は親から子にだけ伝わる | D5 | 行には、読ませたい最も狭いグループを付ける |
| 既定の行タグはレベルだけ | D9, D16 | 書き込むサービスがタグを明示的に設定する |
| レベル名 `INT`、名前空間名 `roles` | F1 | 予約語は構文エラーになる。生成した SQL は先に検証用クラスタへ適用する |

## 実行結果

| ScalarDB | 検証数 | 結果 | ファイル |
|---|---|---|---|
| 3.20.2 | 45 | 45 件通過 | [3.20.2.md](scalardb-access-control-verification/3.20.2.md) |

`samples/scalardb-oidc-access-control/`（Keycloak 26.2）の実行:

| ScalarDB | 構成 | 検証数 | 結果 | ファイル |
|---|---|---|---|---|
| 3.20.2 | 共有 | 63 | 63 件通過 | [3.20.2-oidc-shared.md](scalardb-access-control-verification/3.20.2-oidc-shared.md) |
| 3.20.2 | 分離 | 6 | 6 件通過 | [3.20.2-oidc-separated.md](scalardb-access-control-verification/3.20.2-oidc-separated.md) |

## OIDC のトークンを使う場合

この表の検証番号は `samples/scalardb-oidc-access-control/` のものです。

| 分かったこと | 検証 | 設計への影響 |
|---|---|---|
| トークンの `scalardb_abac` クレームが、そのリクエストに限ってユーザーのタグを置き換える。書かれていないものは持っていない扱い | C1〜C3 | ScalarDB のユーザーはサービスごとに 1 つにし、エンドユーザーはクレームで表す |
| クレームは狭めるだけで広げられない。検査されるのはログイン時ではなく、ポリシーのテーブルへの最初の文 | C4、C6、C12 | すべてのトークンプロファイルを試す。認証の成功はクレームの正しさを示さない |
| `write` を空にしても、読み取り専用にはならない | C10 | 読み取り専用の呼び出し元は、書き込み権限のないユーザーに対応させる |
| トークンはリクエストごとに検証され、期限前に取り消せない | A10 | トークンの有効期間が、取り消しにかかる時間になる |
| スーパーユーザーは OIDC で認証できない | A6 | 管理はパスワードで行う |
| クレームは操作ごとに評価され、トランザクションは開始したユーザーに結びつかない | D6、D7 | 1 つの処理には 1 つのトークン。トランザクション ID は、持っていれば使える鍵になる |
| トランザクション ID を持つ認証済みユーザーは、誰でも全体を確定・取り消しできる | F4、F5 | ID は参加するサービスの間だけで渡す |
| Transaction Coordinator は、トークンでない文字列でも `begin`・`commit`・`rollback` を受け付ける | H5 | Coordinator には、ネットワーク上サービスだけが届くようにする |
| 分離構成では、クラスタごとにユーザーが別。ブランチは、それが動くクラスタで認可される | H1〜H4 | ユーザーとトークンは、クラスタごとに設計する |
| PostgreSQL 接続では、トークンがパスワードになり、ユーザー名は無視され、トークンの期限でセッションが切れる | E2、E3、E6 | エンドユーザーごとのセッションは、リクエストごとに開き、プールしない |
| JPA・Spring Data JDBC・MyBatis は、そのセッションの上でそのまま動く | G1〜G6 | サービス内のパターンは、アクセス制御を有効にしても成り立つ |
| 検査ツールが生成した文とクレームを適用すると、設計例の 16 ケースすべてで、計算どおりの結果になる | I1〜I3 | 生成し、検証用クラスタに適用し、ケースを実行する |

`samples/scalardb-interface-patterns/` で調べたパターンを、アクセス制御を有効にして再度実行しました。
PostgreSQL 接続上のサービス内スタック（元の区分 A、ここでは G）、Microservice Transaction API と SQL の
`GLOBAL_TRANSACTION` モード（元の B・E・G、ここでは F）、Transaction Coordinator を使う分離構成
（元の F、ここでは H）です。どれも成り立ちます。アクセス制御によって加わる挙動は、上の表のとおりです。

## 測っていないこと

ノードはクラスタごとに 1 つだけです。通信の暗号化、`oidc.abac.enabled=false` の OIDC、署名鍵のローテーション、
Keycloak 以外の ID プロバイダー、名前空間
ポリシー、アクセス判定の監査記録、ポリシー適用時の性能は測っていません。ABAC は Enterprise Premium の
別契約オプションで、プレビュー機能です。設計が依存する前に、バンドルで状態を確認してください。

## 再実行

```bash
cd samples/scalardb-access-control
SCALARDB_VERSION=<バージョン> op run --env-file license.env -- ./run.sh
cd ../scalardb-oidc-access-control
SCALARDB_VERSION=<バージョン> op run --env-file license.env -- ./run.sh    # 両構成
```
