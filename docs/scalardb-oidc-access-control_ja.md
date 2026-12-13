# OIDC でエンドユーザーごとにデータを絞り込む（ScalarDB Cluster）

OIDC のアクセストークンによって、リクエストが ScalarDB Cluster で読み書きできる行を決める方法をまとめます。
ScalarDB のユーザー・ロール・権限（RBAC）と、属性ベースアクセス制御（ABAC）を組み合わせます。
ここに書いた文・設定・コードは、すべて `samples/scalardb-oidc-access-control/` が ScalarDB Cluster 3.20.2 と
Keycloak 26.2 に対して実行したものです。C4 のような番号は、その挙動を確かめた検証項目を指します。
結果は `docs/scalardb-access-control-verification/` にあります。設計の規則は
`rules/scalardb/scalardb-access-control.md`、それを適用するスキルは `/architect:design-scalardb-access-control` です。

English: [scalardb-oidc-access-control.md](scalardb-oidc-access-control.md).

## 全体像

```mermaid
flowchart LR
    U[エンドユーザー] -->|サインイン| IDP[IDプロバイダー]
    IDP -->|アクセストークン: ユーザー名のクレーム + scalardb_abac クレーム| APP[サービス]
    APP -->|リクエストごとにトークンを渡す| SDB[ScalarDB Cluster ノード]
    SDB -->|1. 発行者の鍵でトークンを検証| SDB
    SDB -->|2. ScalarDB ユーザーの権限| SDB
    SDB -->|3. ABAC のタグ = クレーム（ユーザーのタグの範囲内）| DB[(バックエンド DB)]
```

- **ScalarDB のユーザーはサービスごとに 1 つ**です。テーブルの権限と、そのサービスの呼び出し元が持ちうる
  最も広い ABAC のタグを持たせます。
- **エンドユーザーはトークンの中にいます。** トークンの `scalardb_abac` クレームが、そのリクエストに限って
  ユーザーのタグを置き換えます。狭めることはできますが、広げることはできません（C1〜C4）。
- **クレームを決めるのは ID プロバイダーです。** サービスは受け取ったトークンをそのまま渡します。

エディション: 認証・認可は Enterprise Standard か Premium が必要です。ABAC は Enterprise Premium のオプションで、
プレビュー機能です。設計の前提にする前に、ナレッジバンドルで両方を確認してください。

## 1. ID プロバイダー

ノードは、信頼する 1 つの発行者が出した JWT アクセストークン（RFC 9068）を受け付けます。Keycloak の場合:

| 設定 | 値 |
|------|----|
| クライアント属性 `access.token.header.type.rfc9068` | `true`。トークンの `typ` ヘッダーが `at+jwt` になります。通常の `JWT` は拒否されます（A5） |
| audience のマッパー | ノードが期待する audience（既定は `scalardb`）を加えます（A2） |
| ユーザー名のクレーム（ここでは `scalardb_username`） | トークンが対応する ScalarDB のユーザー、つまりサービスのユーザー |
| `scalardb_abac` クレーム（JSON） | この呼び出し元が、ポリシーごとに何を読み書きできるか |
| アクセストークンの有効期間 | 分単位。発行済みのトークンを期限前に取り消す手段はありません（A10） |

`scalardb_abac` クレーム:

```json
{
  "policies": {
    "ticket_policy": {
      "level": {"max": "STD"},
      "compartments": {"read": [], "write": []},
      "groups": {"read": ["EMEA"], "write": ["EMEA"]}
    }
  }
}
```

- `level.max` は必須です。書かれていないコンパートメントやグループは、持っていない扱いになります（C3）。
- `write` は `read` の範囲内です（C5）。グループは子グループに届き、親には届きません（C2）。
- データタグを指定せずに挿入した行には、クレームのレベルと `write` の一覧が付きます（C9）。
- **`write` を空にしても、読み取り専用にはなりません。** 挿入は成功し、行にはレベルだけが付きます（C10）。
  書き込ませたくない呼び出し元は、`INSERT` を持たない ScalarDB ユーザーに対応させます。

`python3 tools/lib/scalardb_access_control.py <project> claims` が、設計の各トークンプロファイルについて
このクレームを書き出します。マッパーの具体例は `samples/scalardb-oidc-access-control/keycloak/make_realm.py`
（レルムのインポート形式）にあります。

## 2. ScalarDB Cluster のノード

```properties
scalar.db.cluster.auth.enabled=true
scalar.db.cluster.abac.enabled=true

scalar.db.cluster.auth.oidc.trusted_issuers=https://idp.example.com/realms/helpdesk
scalar.db.cluster.auth.oidc.audience.name=scalardb
scalar.db.cluster.auth.oidc.username.claim_name=scalardb_username
# scalardb_abac クレームがリクエストごとに絞り込む。有効にすると、クレームのないトークンは拒否される（A11）。
scalar.db.cluster.auth.oidc.abac.enabled=true
```

発行者にはノードから到達できる必要があります。ノードは発行者のディスカバリ文書と署名鍵を取得します。
認証を有効にするなら通信の暗号化は必須です。検証はローカルのネットワークに限り、暗号化なしで行いました。
`tools/lib/scalardb_access_control.py <project> properties` が、設計からこれらの行を書き出します。

## 3. ユーザー・権限・ポリシー

スーパーユーザーとして ScalarDB SQL で実行します。スーパーユーザーは OIDC を使えず（A6）、パスワードで認証します。
管理とマイグレーションは `USERPASS` のままにします。

```sql
CREATE USER helpdesk_api AUTH_METHOD OIDC;
CREATE USER helpdesk_reports WITH PASSWORD '<シークレットストアから>';
-- 1 ユーザーに両方の方式を持たせる場合:
-- CREATE USER <name> WITH PASSWORD '<…>' AUTH_METHOD USERPASS, OIDC;

GRANT SELECT, INSERT, UPDATE ON helpdesk.tickets TO helpdesk_api;

CREATE ABAC_POLICY ticket_policy WITH DATA_TAG_COLUMN ticket_tag;
CREATE ABAC_LEVEL STD WITH LONG_NAME STANDARD AND LEVEL_NUMBER 10 IN POLICY ticket_policy;
CREATE ABAC_LEVEL SENS WITH LONG_NAME SENSITIVE AND LEVEL_NUMBER 20 IN POLICY ticket_policy;
CREATE ABAC_COMPARTMENT PAY WITH LONG_NAME PAYMENT IN POLICY ticket_policy;
CREATE ABAC_GROUP EMEA WITH LONG_NAME EMEA_DESK IN POLICY ticket_policy;
CREATE ABAC_GROUP DE WITH LONG_NAME GERMANY_DESK AND PARENT_GROUP EMEA IN POLICY ticket_policy;
CREATE ABAC_GROUP AMER WITH LONG_NAME AMERICAS_DESK IN POLICY ticket_policy;
CREATE ABAC_TABLE_POLICY ticket_policy_t1 USING POLICY ticket_policy AND TABLE helpdesk.tickets;

-- サービスのユーザーのタグが上限になる。呼び出し元が持ちうる範囲の和集合にする。
SET ABAC_LEVEL SENS AND ROW_LEVEL STD FOR USER helpdesk_api IN POLICY ticket_policy;
ADD ABAC_COMPARTMENT PAY TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
ADD ABAC_GROUP EMEA TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
ADD ABAC_GROUP AMER TO USER helpdesk_api WITH READ_WRITE_ACCESS IN POLICY ticket_policy;
```

これらは手で書かず、設計から生成します（`scalardb_access_control.py <project> sql`）。上の文は
`samples/scalardb-oidc-access-control/example-design.json` から生成したもので、検証項目 I1 が実際に適用しています。
`OIDC` と `USERPASS` は予約語です。`oidc` という名前の名前空間やユーザーは構文エラーになります。

## 4. アプリケーションのコード

すべてのクライアントに `scalar.db.cluster.auth.enabled=true` と、OIDC の認証種別を設定します。
ユーザー名とパスワードは設定しません。

### CRUD API: 呼び出しごとにトークンを渡す（D1〜D4）

```java
Properties p = new Properties();
p.setProperty("scalar.db.transaction_manager", "cluster");
p.setProperty("scalar.db.contact_points", "indirect:<host>");
p.setProperty("scalar.db.cluster.auth.enabled", "true");
p.setProperty("scalar.db.cluster.client.auth.type", "oidc_jwt");
DistributedTransactionManager manager = TransactionFactory.create(p).getTransactionManager();

// マネージャはサービスに 1 つ。1 つの処理の間だけ、呼び出し元のトークンを使う。
List<Result> rows = OidcJwtAccessTokenHolder.executeWithToken(accessToken, () -> {
  DistributedTransaction tx = manager.begin();
  List<Result> found = tx.scan(Scan.newBuilder().namespace("helpdesk").table("tickets").all().build());
  tx.commit();
  return found;
});
```

ホルダーはスレッドごとで（D2）、入れ子にはできません（D3）。ホルダーの外での呼び出しは、
何も送信されないうちにクライアント側で失敗します。スレッドに結びつくホルダーが合わない場合
（リアクティブなコード、スレッドの切り替え）は、属性としてトークンを渡します。

```java
Map<String, String> attributes = new HashMap<>();
AuthOperationAttributes.setOidcJwt(attributes, accessToken);
DistributedTransaction tx = manager.begin(attributes);
```

### ScalarDB SQL（D5）

```java
// jdbc:scalardb:?...&scalar.db.cluster.auth.enabled=true&scalar.db.sql.cluster_mode.auth.type=oidc_jwt
OidcJwtAccessTokenHolder.executeWithToken(accessToken, () -> statement.executeQuery("SELECT id FROM helpdesk.tickets"));
```

文ごとに `… WITH 'auth-type' = 'oidc_jwt' AND 'auth-oidc-jwt-access-token' = '<token>'` と書くか、
`scalar.db.sql.cluster_mode.auth.oidc_jwt.access_token` で接続に固定することもできます。

### PostgreSQL 接続: Spring Data JPA、Spring Data JDBC、MyBatis（E、G）

トークンをパスワードとして渡します。ユーザー名は無視されます（E3）。

```java
Properties p = new Properties();
p.setProperty("user", "helpdesk_api");
p.setProperty("password", accessToken);
Connection session = DriverManager.getConnection("jdbc:postgresql://<host>:5432/<database>", p);
```

トークンはセッションに固定され、期限が切れると、開いているセッションも拒否されます（E6）。したがって:

| やりたいこと | 方法 |
|------------|------|
| サービス自身の身元で、プールして使う | サービスのパスワード、またはサービス自身のトークンでプールを作る。トークンの場合は、プールの最大生存時間をトークンの期限より短くする |
| エンドユーザーごとに行を絞る | リクエストごとに、そのリクエストのトークンでセッションを開く。プールはしない。サンプルの `ProbeApplication.CredentialDataSource` がこの方式のデータソースで、JPA・Spring Data JDBC・MyBatis はその上でそのまま動く（G4〜G6） |
| プールと、ユーザーごとの絞り込みの両方 | CRUD API か ScalarDB SQL を使う。こちらは操作ごとにトークンを受け取る |

### サービスをまたぐトランザクション（F、H）

各サービスはそれぞれの ScalarDB ユーザーとして、自分のトークンかパスワードを渡します。
別々のユーザーのブランチが、1 つの Microservice Transaction として確定します（F1、F6〜F8）。
権限やクレームで拒否されたブランチはそこだけが失敗し、ロールバックすればどちらにも行は残りません（F2、F3）。
分離構成では、クラスタごとにユーザーが別で、ブランチはそれが動くクラスタで認可されます（H1〜H4）。

## 5. 設計で考慮すべき挙動

| 挙動 | 検証項目 | 対応 |
|------|---------|------|
| 拒否されたトークンのエラーは、理由によらず同じ `DB-AUTH-10006`（PostgreSQL 接続では `28P01`） | A2〜A7、E4 | エラーではなく、ノードのログとトークンの中身で原因を調べる |
| ユーザーのタグより広いクレームは、認証を通過し、ポリシーのテーブルへの最初の文で失敗する | C4、C6、E5 | すべてのトークンプロファイルを検証用のクラスタで試す。ログインの成功はクレームの正しさを示さない |
| クレームは操作ごとに評価される。狭いトークンで始めたトランザクションも、広いトークンを渡せばより多く読める | D6 | 1 つの処理には 1 つのトークン。トランザクションの途中でトークンを替えない |
| トランザクションは開始したユーザーに結びつかない。トランザクション ID があれば、別の認証済みユーザーがその中で操作し、確定や取り消しもできる | D7、F4、F5 | ID は参加するサービスの間だけで渡す。外部から受け取った ID は使わない |
| Transaction Coordinator は、トークンでない文字列でも `begin`・`commit`・`rollback` を受け付ける | H5 | Coordinator には、ネットワーク上サービスだけが届くようにする |
| 発行済みのトークンは、開いている接続でも期限まで有効 | A10、E6 | トークンの有効期間が、取り消しにかかる時間。短くする |
| `write` が空でも挿入できる | C10 | 読み取り専用の呼び出し元は、書き込み権限のないユーザーに対応させる |
| クレームの範囲外の行への `UPDATE` は成功し、何も変えない（PostgreSQL 接続では 0 行） | C8、E8、G6 | 書く前に読むか、更新件数を確かめる |
| 絞り込まれたトークンでも、ユーザーの完全なタグを一覧できる | B3 | タグの名前は、呼び出し元に対して秘密にならない |
| スーパーユーザーは OIDC を使えず、すべてのポリシーを通過する | A6 | 管理は、シークレットストアのパスワードで行う |
| バックエンド DB への接続は、すべての行を読める | — | このページの範囲外: `docs/scalardb-access-control-verification_ja.md` |

## 6. 設計から、検証済みのクラスタまで

1. `work/scalardb-access-control.json` に `auth.oidc` と、呼び出し元の種類ごとの `token_profiles` を書きます
   （`skills/architect/design/design-scalardb-access-control/reference/design-schema.md`）。
2. `scalardb_access_control.py <project> check` は、ノードが拒否するクレーム、プロファイルのない OIDC ユーザー、
   拒否されるケースのないプロファイル、クレームから導かれる結果と期待が食い違うケースを拒否します。
3. `sql`・`claims`・`properties` が、文、トークンのクレーム、ノードの設定を書き出します。
4. それらを検証用のクラスタに適用し、設計の検証ケースを実際のトークンで実行します。
   `GeneratedDesignIT`（I1〜I3）が設計例についてこれを行っています。16 ケースすべてで、
   クラスタの結果は検査ツールの計算と一致しました。

## 測っていないこと

通信の暗号化（検証では無効、本番では必須）、複数ノード、署名鍵のローテーションと JWKS のキャッシュ、
`scalar.db.cluster.auth.oidc.abac.enabled=false`、Keycloak 以外の ID プロバイダー、リフレッシュトークンの流れ、性能。
結果のファイルには実行したバージョンが書かれています。ScalarDB のバージョンを上げたら、サンプルを再実行します。

```bash
cd samples/scalardb-oidc-access-control
SCALARDB_VERSION=<version> op run --env-file license.env -- ./run.sh
```
