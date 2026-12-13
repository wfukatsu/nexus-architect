# ScalarDB インターフェイスの検証結果

マイクロサービスが、どのトランザクションにどの ScalarDB インターフェイスを使うか。実際の ScalarDB Cluster
で測った結果です。測定は `samples/scalardb-interface-patterns/`（検証 30 件、2 つの構成で実行）によるもので、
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
| H | 分離構成のみ: 参加クラスタの 1 つが停止している間のコミットは失敗し、どちらのサービスにも行が残らない。そのクラスタが起動し直すと、Transaction Coordinator は再起動なしで再びつながる。つながるまでの間、そのクラスタへのブランチは `Unable to resolve host` で失敗する |
| I | すべての経路（クライアント、Transaction Coordinator、各クラスタ、各 PostgreSQL 接続）の通信の暗号化: クライアントには `scalar.db.cluster.tls.enabled`、認証局の証明書、サーバー証明書に載っているホスト名が必要（別の名前で接続するときは `override_authority`）。TLS の設定がない、別の認証局を信頼している、証明書にない名前で接続する、のいずれのクライアントも拒否され、Coordinator への接続でも同じ。`scalar.db.postgres.ssl.require=true` の PostgreSQL 接続は `sslmode=disable` を拒否し、`verify-ca` と `verify-full` は PostgreSQL と同じに動く。区分 A〜H の検証は、TLS を通してもそのまま通る |

分離構成では、ScalarDB SQL のクライアントは専用の設定キー
`scalar.db.sql.cluster_mode.transaction_coordinator.*` を使います。CRUD クライアントの
`scalar.db.cluster.client.transaction_coordinator.*` ではありません。

## 実行結果

| ScalarDB | 共有構成（1 クラスタ） | 分離構成（サービスごとのクラスタ + Coordinator） | 分離構成 + TLS |
|----------|----------------|--------------------|-----------------------------|
| 3.20.2 | 27 件通過、12 件は対象外: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 31 件通過、8 件は対象外: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 39 件通過: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) |
| 3.20.1 | 27 件通過、12 件は対象外: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 31 件通過、8 件は対象外: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 39 件通過: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) |

対象外の検証は、別の構成に固有のものです。区分 F と H は分離構成、区分 I は TLS の構成に属します。
アプリケーションのコードは 3 つの構成で同じで、違うのはクライアントの設定だけです。

## 測っていないこと

- クラスタや Transaction Coordinator を複数ノードにした場合の振り分けと障害時の切替
- 区分 H 以外のコミット途中の障害（コミットが受理された後のノードの停止、Transaction Coordinator 自体の停止）
- クライアント証明書を使う TLS、証明書の更新、クラスタとデータベースの間の TLS
- 認証（この検証では無効。[scalardb-access-control-verification_ja.md](scalardb-access-control-verification_ja.md) で測っています）、性能
- Kubernetes 上で、Transaction Coordinator が再起動したクラスタにつながるまでの時間（検証が測っているのは Docker の名前解決です）
- サービスごとに別のデータベースサーバーを使う構成（検証では 1 台の PostgreSQL の中の別データベース）

## 再実行の方法

```bash
cd samples/scalardb-interface-patterns
SCALARDB_VERSION=<x.y.z> op run --env-file license.env -- ./run.sh
```

`./run.sh` は共有構成と分離構成を実行し、`./run.sh all` は TLS の構成も加えます。
実行すると、`<バージョン>-shared.md`、`<バージョン>-separated.md`、`<バージョン>-separated-tls.md` が
`docs/scalardb-interface-verification/` に書き出されます。`FAILED` の行は、そのバージョンで挙動が変わった
ことを意味します。検証項目の主張と、それを引用しているルール（`rules/scalardb/scalardb-postgres-frontend-patterns.md`、
`rules/scalardb/scalardb-cross-service-transactions.md`）を一緒に直し、上の表とこのページの英語版にバージョンの行を
追加します。詳しくは `samples/scalardb-interface-patterns/README.md` を参照してください。
