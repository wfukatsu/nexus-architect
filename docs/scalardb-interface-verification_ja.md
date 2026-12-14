# ScalarDB インターフェイスの検証結果

マイクロサービスが、どのトランザクションにどの ScalarDB インターフェイスを使うか。実際の ScalarDB Cluster
で測った結果です。測定は `samples/scalardb-interface-patterns/`（検証 64 件、2 つの構成とその派生で実行。派生は TLS、サービスごとのデータベースサーバー、Kubernetes 上の 2 ノードの共有構成）によるもので、
このページはその要約です。`docs/scalardb-interface-verification/` 配下のファイルは、サンプルが実行のたびに
書き出す記録です。

English: [scalardb-interface-verification.md](scalardb-interface-verification.md).

## 結論

| 処理（ユースケース）の種類 | 使うインターフェイス |
|---|---|
| 1 つのサービス内で完結する | ScalarDB Cluster の PostgreSQL 接続と、Spring Data JPA / Spring Data JDBC / MyBatis |
| サービスをまたぐ | 参加する全サービスで Microservice Transaction API。サービスごとに `BranchTransaction` を 1 つ、`commit()` は 1 回 |
| サービスをまたぎ、SQL で書きたい | ScalarDB の JDBC ドライバ（`jdbc:scalardb:`）の `GLOBAL_TRANSACTION` モード |

使い分けの単位は「処理ごと」で、レイヤーごとではありません。グローバルトランザクションの途中で PostgreSQL
接続から書いた分は別のトランザクションになり、単独でコミットされます。

## 測ったこと

| 区分 | 分かったこと |
|---|---|
| A | Spring Data JPA、Spring Data JDBC、MyBatis は PostgreSQL 接続経由でコミットとロールバックができ、1 つのトランザクションを共有できる |
| B | 2 つのサービスのブランチが、1 つのトランザクションとしてコミット・ロールバックされる |
| C | PostgreSQL 接続のセッションは、グローバルトランザクションに参加しない。`BEGIN BRANCH '<id>'` を送ると受理されるが、どこにも参加せず、エラーも出ない。両方のインターフェイスは互いのコミット済みの行が見え、競合は負けた側のコミット時に失敗する（PostgreSQL 接続では SQLSTATE `40001`）。`NUMERIC(10,2)` の列は、CRUD API からは位取りされた整数として読める（19.90 → 1990） |
| D | PostgreSQL 接続では、`UNIQUE` とキー以外の `NOT NULL` は効かず、`SERIAL` は採番されず、`FOR UPDATE` はロックを取らず、同じトランザクションで書いた行の検索は失敗する |
| E | ScalarDB SQL のブランチは、CRUD API が始めたトランザクションに参加し、一緒にコミット・ロールバックされる |
| F | 分離構成のみ: クラスタとその PostgreSQL 接続は、自サービスのテーブルにしか届かない。Transaction Coordinator の設定がないと、相手側のクラスタのブランチは参加できない（`DB-CLUSTER-20001`） |
| G | 3.20 以降、アプリケーションから見たインターフェイスは 1 フェーズ。`TwoPhaseCommit*` のクラスも `prepare` / `validate` もなく、`commit` は 1 回。分離構成では Transaction Coordinator が内部で 2 フェーズコミットを実行する |
| H | 分離構成のみ: 参加クラスタの 1 つが停止している間のコミットは失敗し、どちらのサービスにも行が残らない。そのクラスタが起動し直すと、Transaction Coordinator は再起動なしで再びつながる。つながるまでの間、そのクラスタへのブランチは `Unable to resolve host` で失敗する。Transaction Coordinator が停止している間のコミットも失敗し、どちらのサービスにも行が残らない。Coordinator が起動し直すと、同じクライアントのまま、何も再起動せずに、サービスをまたぐトランザクションを再びコミットできる。コミットの途中、狙った段階での停止: 両方のクラスタが prepare を終えた後に参加クラスタが失われてもコミットは止まらず、`commit()` は成功を返し（実行では約 30 秒後）、失われたクラスタの行は、復帰後の最初の読み取りでコミットされる。Transaction Coordinator がコミット状態の書き込みの前後で失われると `UnknownTransactionStatusException` になり、クラスタは Coordinator なしでトランザクションを確定させる。状態の書き込みが失われた場合は中断（トランザクションの期限が切れるまで、読み取りは `DB-CORE-20017` で失敗する）、書き込まれていた場合は最初の読み取りでコミットされる |
| I | すべての経路（クライアント、Transaction Coordinator、各クラスタ、各 PostgreSQL 接続）の通信の暗号化: クライアントには `scalar.db.cluster.tls.enabled`、認証局の証明書、サーバー証明書に載っているホスト名が必要（別の名前で接続するときは `override_authority`）。TLS の設定がない、別の認証局を信頼している、証明書にない名前で接続する、のいずれのクライアントも拒否され、Coordinator への接続でも同じ。`scalar.db.postgres.ssl.require=true` の PostgreSQL 接続は `sslmode=disable` を拒否し、`verify-ca` と `verify-full` は PostgreSQL と同じに動く。区分 A〜H の検証は、TLS を通してもそのまま通る。どのサーバー（ノード、Coordinator、PostgreSQL 接続）もクライアント証明書を求めず、3.20 にはその設定がない。ディスク上で差し替えた証明書は、プロセスを再起動するまで使われない。同じ認証局の新旧の証明書を持つノードは一緒に動く |
| J | 2 ノードの 1 クラスタ（Kubernetes によるメンバーシップ）で、サービスごとに別のノードへ接続: どちらのノードで始めた Microservice Transaction も、もう一方のノード経由のブランチを受け入れる。片方のノードの PostgreSQL 接続で作ったテーブルに、もう一方のノードからすぐに `INSERT` できる。別々のノードのセッションが同じ行を更新すると、後からコミットした側が失敗する（SQLSTATE `40001`）。ノードが突然失われると、そのノードが持っていた未コミットのトランザクションは、コミット時に `CommitConflictException`（`DB-CLUSTER-20001`。停止の直後は `DB-CLUSTER-20000` のこともある）で失敗して行を残さない。残ったノードが持っていたトランザクションはコミットでき、新しいトランザクションも残ったノードでコミットできる。両方のノードでコミットが進行している最中にノードを失っても、成功と報告されたコミットはすべて揃っていて、半分だけ反映されたものはない。停止を依頼されたノード（計画的な切り離し）は、持っている未コミットのトランザクションを待たない。5 秒後、まだ停止処理中でも、ノードを失ったときと同じように失敗する。もう一方のノード経由のコミットは 10 秒以内に続く。データベースサーバーが異常終了して再起動しても、ノードは再起動せず、コミットは 1 分以内に再開する。失敗するトランザクションは競合ではなく通常の `CommitException`（`DB-CORE-30036`）になる。ノード同士が 45 秒間通信できない間、コミットは 1 件も失敗せず、すべてのストリームがネットワークの復旧まで待たされる |
| K | サービスごとにデータベースサーバーを分けた分離構成: 各サービスの行は自分のサーバーに、Coordinator のテーブルは 3 台目にある。両方が prepare を終えた後に参加側のサーバーが失われても、コミットは止まらない。Coordinator のテーブルのサーバーがコミット状態の書き込み中に失われると `UnknownTransactionStatusException` になり、トランザクションは中断される。書き込み後に失われた場合は `commit()` が成功を返し、そのサーバーなしで両方の行が読める。相手サービスのサーバーが停止していても、サービス内のトランザクションはコミットできる。Coordinator のテーブルのサーバーが停止しているとコミットできない（SQLSTATE `40003`、`DB-CORE-40003`） |
| L | 各クラスタを 2 ノード、Transaction Coordinator も 2 ノードにした分離構成（Kubernetes）: サービスをまたぐトランザクションは、どのノードが持っていてもコミットできる。8 本のストリームで実行している最中に、参加クラスタの 1 ノード、または Coordinator の 1 ノードを失っても、成功と報告されたコミットはすべて揃っていて、半分だけ反映されたものはなく、コミットは続く（成功したコミットの間隔は、2 回の実行で最長 0.5〜1.2 秒）。失敗したトランザクションは 1 回の実行につき 0〜5 件で、コミット時に `CommitConflictException`（`DB-CORE-20031`）で失敗し、行を残さなかった |

分離構成では、ScalarDB SQL のクライアントは専用の設定キー
`scalar.db.sql.cluster_mode.transaction_coordinator.*` を使います。CRUD クライアントの
`scalar.db.cluster.client.transaction_coordinator.*` ではありません。

## 実行結果

| ScalarDB | 共有構成（1 クラスタ） | 共有構成の 2 ノード（Kubernetes） | 分離構成（サービスごとのクラスタ + Coordinator） | 分離構成 + TLS | 分離構成 + サービスごとのデータベースサーバー | 分離構成の各 2 ノード（Kubernetes） |
|---|---|---|---|---|---|---|
| 3.20.2 | 27 件通過、37 件は対象外: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 36 件通過、28 件は対象外: [3.20.2-shared-2node.md](scalardb-interface-verification/3.20.2-shared-2node.md) | 36 件通過、28 件は対象外: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 46 件通過、18 件は対象外: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) | 42 件通過、22 件は対象外: [3.20.2-separated-dbs.md](scalardb-interface-verification/3.20.2-separated-dbs.md) | 33 件通過、31 件は対象外: [3.20.2-separated-2node.md](scalardb-interface-verification/3.20.2-separated-2node.md) |
| 3.20.1 | 27 件通過、18 件は対象外: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 32 件通過、13 件は対象外: [3.20.1-shared-2node.md](scalardb-interface-verification/3.20.1-shared-2node.md) | 32 件通過、13 件は対象外: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 40 件通過、5 件は対象外: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) | 未実行 | 未実行 |

対象外の検証は、別の構成に固有のものです。区分 F と H は分離構成、区分 I は TLS の構成、区分 J は 2 ノードの構成、
区分 K はサービスごとにデータベースサーバーを分けた構成、区分 L は各クラスタを 2 ノードにした分離構成に属します。
アプリケーションのコードはどの構成でも同じで、違うのはクライアントの設定だけです。
3.20.1 の行は、以前の 45 件の検証によるものです。その後に追加した検証は 3.20.2 でだけ実行しています。

3.20.2 では、共有構成の検証が Spring Boot 3.5.16 と Hibernate ORM 6.6.53 の組み合わせでも通過しました
（通常は Spring Boot 4.2 と Hibernate 7）。27 件通過、37 件は対象外:
[3.20.2-shared-hibernate6.md](scalardb-interface-verification/3.20.2-shared-hibernate6.md)。

3.20.2 と 3.20.1 の 2 ノードの実行では、ノードを失った前後で、成功したコミットの間隔は最長で 0.6〜1.5 秒でした
（1 台のマシン上の minikube）。これはその実行での値で、検証が保証している値ではありません。

## 測っていないこと

- 各クラスタを 2 ノードにした分離構成での、1 ノードの突然の停止以外の障害（計画的な切り離し、データベースの異常終了、
  ネットワークの分断、クラスタや Coordinator の 2 ノード両方の停止）
- 複数ノードのうちの 1 ノードを、1 件のコミットの特定の段階で停止させる場合（区分 H は 1 クラスタ 1 ノードで行い、
  区分 J はコミットが進行している最中に、段階を選ばずに停止させます）
- 共有構成の 2 ノード以外での、ノードの計画的な切り離し、データベースの異常終了、ネットワークの分断。45 秒より長い分断
- 再起動なしでの証明書の再読み込み、クラスタとデータベースの間の TLS。ScalarDB Cluster 3.20 にはクライアント証明書の
  設定がなく、どのサーバーもクライアント証明書を求めませんでした（I9）
- 認証（この検証では無効。[scalardb-access-control-verification_ja.md](scalardb-access-control-verification_ja.md) で測っています）、性能
- Kubernetes 上で、Transaction Coordinator が再起動したクラスタにつながるまでの時間（検証が測っているのは Docker の名前解決です）

## 再実行の方法

```bash
cd samples/scalardb-interface-patterns
SCALARDB_VERSION=<x.y.z> op run --env-file license.env -- ./run.sh
```

`./run.sh` は共有構成と分離構成を実行し、`./run.sh all` は TLS の構成と、サービスごとにデータベースサーバーを分けた構成も加えます。
`PROBE_STACK=hibernate6 ./run.sh shared` は共有構成を Hibernate 6 で実行し、`./run-k8s.sh` は専用の minikube プロファイルで 2 ノードの構成を実行します。
実行すると、`<バージョン>-shared.md`、`<バージョン>-separated.md`、`<バージョン>-separated-tls.md`、`<バージョン>-separated-dbs.md`、
`<バージョン>-shared-hibernate6.md`、`<バージョン>-shared-2node.md`（`./run-k8s.sh separated-2node` では `<バージョン>-separated-2node.md`）が
`docs/scalardb-interface-verification/` に書き出されます。`FAILED` の行は、そのバージョンで挙動が変わった
ことを意味します。検証項目の主張と、それを引用しているルール（`rules/scalardb/scalardb-postgres-frontend-patterns.md`、
`rules/scalardb/scalardb-cross-service-transactions.md`）を一緒に直し、上の表とこのページの英語版にバージョンの行を
追加します。詳しくは `samples/scalardb-interface-patterns/README.md` を参照してください。
