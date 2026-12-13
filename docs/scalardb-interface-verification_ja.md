# ScalarDB インターフェイスの検証結果

マイクロサービスが、どのトランザクションにどの ScalarDB インターフェイスを使うか。実際の ScalarDB Cluster
で測った結果です。測定は `samples/scalardb-interface-patterns/`（検証 44 件、2 つの構成で実行。共有構成は Kubernetes 上の 2 ノードでも実行）によるもので、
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
| J | 2 ノードの 1 クラスタ（Kubernetes によるメンバーシップ）で、サービスごとに別のノードへ接続: どちらのノードで始めた Microservice Transaction も、もう一方のノード経由のブランチを受け入れる。片方のノードの PostgreSQL 接続で作ったテーブルに、もう一方のノードからすぐに `INSERT` できる。別々のノードのセッションが同じ行を更新すると、後からコミットした側が失敗する（SQLSTATE `40001`）。ノードが突然失われると、そのノードが持っていた未コミットのトランザクションは、コミット時に `CommitConflictException`（`DB-CLUSTER-20001`。停止の直後は `DB-CLUSTER-20000` のこともある）で失敗して行を残さない。残ったノードが持っていたトランザクションはコミットでき、新しいトランザクションも残ったノードでコミットできる。両方のノードでコミットが進行している最中にノードを失っても、成功と報告されたコミットはすべて揃っていて、半分だけ反映されたものはない |

分離構成では、ScalarDB SQL のクライアントは専用の設定キー
`scalar.db.sql.cluster_mode.transaction_coordinator.*` を使います。CRUD クライアントの
`scalar.db.cluster.client.transaction_coordinator.*` ではありません。

## 実行結果

| ScalarDB | 共有構成（1 クラスタ） | 分離構成（サービスごとのクラスタ + Coordinator） | 分離構成 + TLS |
|----------|----------------|--------------------|-----------------------------|
| 3.20.2 | 27 件通過、12 件は対象外: [3.20.2-shared.md](scalardb-interface-verification/3.20.2-shared.md) | 31 件通過、8 件は対象外: [3.20.2-separated.md](scalardb-interface-verification/3.20.2-separated.md) | 39 件通過: [3.20.2-separated-tls.md](scalardb-interface-verification/3.20.2-separated-tls.md) |
| 3.20.1 | 27 件通過、12 件は対象外: [3.20.1-shared.md](scalardb-interface-verification/3.20.1-shared.md) | 31 件通過、8 件は対象外: [3.20.1-separated.md](scalardb-interface-verification/3.20.1-separated.md) | 39 件通過: [3.20.1-separated-tls.md](scalardb-interface-verification/3.20.1-separated-tls.md) |

対象外の検証は、別の構成に固有のものです。区分 F と H は分離構成、区分 I は TLS の構成、区分 J は 2 ノードの構成に属します。
アプリケーションのコードはどの構成でも同じで、違うのはクライアントの設定だけです。
上の 3 列は区分 J を追加する前の記録なので、ファイルに載っている検証は 39 件です。

| ScalarDB | 共有構成の 2 ノード（Kubernetes） |
|----------|------------------------------------------|
| 3.20.2 | 31 件通過、1 件失敗、12 件は対象外: [3.20.2-shared-2node.md](scalardb-interface-verification/3.20.2-shared-2node.md) |

失敗したのは、エラーコードを `DB-CLUSTER-20001` だけとしていた最初の J4 です。3 回の実行は通過し、4 回目で、
停止直後の最初のコミットが `DB-CLUSTER-20000`（hop limit is exceeded）を返しました。主張は両方のコードを
挙げる形に直しましたが、その後は実行していません。次に `./run-k8s.sh` を実行すると、このファイルは置き換わります。

3.20.2 の 2 ノードの実行では、ノードを失った前後で、成功したコミットの間隔は最長で 0.6〜1.5 秒でした
（1 台のマシン上の minikube）。これはその実行での値で、検証が保証している値ではありません。

## 測っていないこと

- 分離構成のクラスタや Transaction Coordinator を複数ノードにした場合（参加クラスタの 1 ノードの停止、Coordinator の 1 ノードの停止）
- 1 件のコミットの特定の段階を狙ったノードの停止（区分 J は、コミットが進行している最中に停止させます）、ノードの計画的な切り離し、データベースの停止、ノード間のネットワークの分断
- 分離構成での、区分 H 以外のコミット途中の障害と、Transaction Coordinator 自体の停止
- クライアント証明書を使う TLS、証明書の更新、クラスタとデータベースの間の TLS
- 認証（この検証では無効。[scalardb-access-control-verification_ja.md](scalardb-access-control-verification_ja.md) で測っています）、性能
- Kubernetes 上で、Transaction Coordinator が再起動したクラスタにつながるまでの時間（検証が測っているのは Docker の名前解決です）
- サービスごとに別のデータベースサーバーを使う構成（検証では 1 台の PostgreSQL の中の別データベース）

## 再実行の方法

```bash
cd samples/scalardb-interface-patterns
SCALARDB_VERSION=<x.y.z> op run --env-file license.env -- ./run.sh
```

`./run.sh` は共有構成と分離構成を実行し、`./run.sh all` は TLS の構成も加えます。`./run-k8s.sh` は、専用の minikube プロファイルで 2 ノードの構成を実行します。
実行すると、`<バージョン>-shared.md`、`<バージョン>-separated.md`、`<バージョン>-separated-tls.md`、`<バージョン>-shared-2node.md` が
`docs/scalardb-interface-verification/` に書き出されます。`FAILED` の行は、そのバージョンで挙動が変わった
ことを意味します。検証項目の主張と、それを引用しているルール（`rules/scalardb/scalardb-postgres-frontend-patterns.md`、
`rules/scalardb/scalardb-cross-service-transactions.md`）を一緒に直し、上の表とこのページの英語版にバージョンの行を
追加します。詳しくは `samples/scalardb-interface-patterns/README.md` を参照してください。
