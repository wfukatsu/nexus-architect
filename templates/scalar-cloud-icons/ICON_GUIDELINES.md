# Scalar クラウド構成図アイコン　ルール

AWS・Azure・Google Cloud・OCI の構成図に、各クラウドの公式アイコンと並べて置ける Scalar 製品アイコンのルールです。色と書体は Scalar Design System（Design System 成果物「Scalar」）のトークンに従います。

## 1. 対象とファイル名

| ID | 表示名 | 系統 | 用途 |
| --- | --- | --- | --- |
| `ScalarDB_Cluster` | ScalarDB Cluster | ScalarDB 系 | 分散トランザクションのサーバークラスタ |
| `ScalarDB_Saga` | ScalarDB Saga | ScalarDB 系 | Saga／TCC オーケストレーションのサーバー |
| `ScalarDB_Analytics` | ScalarDB Analytics | ScalarDB 系 | カタログ／メータリングのサーバー＋Spark ライブラリ |
| `ScalarDL_Ledger` | ScalarDL Ledger | ScalarDL 系 | 改ざん検知台帳 |
| `ScalarDL_Auditor` | ScalarDL Auditor | ScalarDL 系 | Ledger の監査（ビザンチン障害検知） |
| `Scalar_Envoy` | Scalar Envoy | 運用系（補助） | indirect モード・ScalarDL の L7（gRPC）ロードバランサー |
| `Scalar_Manager` | Scalar Manager | 運用系（補助） | ScalarDB／ScalarDL の監視・管理 UI |

- ご依頼の「ScalarDB Auditor」は製品名どおり **ScalarDL Auditor** としました。
- Envoy と Manager は構成図に必ず出てくるため補助アイコンとして追加しています。
- ファイル名は `<ID>_<STYLE>.svg／.png`（STYLE＝AWS／AZURE／GCP／OCI）。PNG は 64px と 256px。

## 2. 共通の形（グリフ）

- 1 製品 1 モチーフを 48×48 グリッドで設計し、4 テイストで同じ形を使う。テイストが変わっても製品が見分けられることを優先する。
  - Cluster：六角形ノード 3 つの相互接続（Scalar シンボルの六角形を引用）
  - Saga：3 ステップの順方向矢印と、破線の補償（ロールバック）矢印
  - Analytics：棒グラフと分析ルーペ
  - Ledger：ハッシュチェーンでつながる 3 つのブロック
  - Auditor：盾とチェック
  - Envoy：六角形ハブから 3 方向への振り分け
  - Manager：パルス波形のモニター
- 角は丸めず端点のみ丸める（stroke-linecap/linejoin＝round）。文字はアイコンに入れない（製品名は図のラベルで書く）。

## 3. Scalar ロゴ（シンボル）の入れ方

- すべてのアイコンの右下に、公式 Symbol（`assets/Scalar/Scalar_LOGO-Symbol.svg` のパス）をバッジとして置く。
- シンボルは公式 SVG の viewBox（Safe Area 込み 86.19×92.23）ごと 17×18.2px（64px 基準）で配置し、Safe Area の内側にグリフを入れない。
- 色は公式の 2 種だけを使う：色付きの面（AWS のタイル）の上は **White**、白・明るい地の上は **brand-blue #0074C0**。再着色・変形・影付けはしない（Design System「ロゴ」の規則どおり）。
- バッジを入れる分、グリフはタイル内で 80%（AWS）、それ以外は 90% に縮小し左上寄せにしている。
- 構成図のタイトル横にも公式 Symbol（カラー）を置いた。SCALAR の文字ロゴは打ち直さない規則のため、図中では使っていない。

## 4. 色（系統色）

| 系統 | 主色（p） | 副色（s） | アクセント（a） |
| --- | --- | --- | --- |
| ScalarDB 系 | `brand-blue` #0074C0 | `link`（dark）#5AAEF0 | `brand-green` #78C540 |
| ScalarDL 系 | `success` #3B7D23 | `brand-green` #78C540 | `brand-blue` #0074C0 |
| 運用系 | `ink-muted` #4B5563 | #9CA3AF | `brand-blue` #0074C0 |

- ScalarDL 系の主色を brand-green ではなく `success`（#3B7D23）にしたのは、白のグリフ・白の線を載せたときのコントラスト確保のため（brand-green と白は 2.1:1 で不足）。
- Azure のグラデーション上端色は各色に白を 45% 混ぜた派生色。

## 5. テイスト別ルール

| | AWS | Azure | Google Cloud | OCI |
| --- | --- | --- | --- | --- |
| 下敷き | 64×64 の正方形タイル（角丸なし）を系統主色で塗る（AWS のカテゴリ色タイルに相当） | なし（透明） | なし（透明） | なし（透明） |
| グリフ | 白の線画（線幅 ≈2px） | 塗りの図形＋上→下の縦グラデーション、3 色 | フラットな塗り、2 色（主色＋副色。公式の「2-color 汎用カテゴリアイコン」に合わせる） | Bark #312D2A の線画（線幅 ≈2px）＋アクセント 1 色 |
| ロゴバッジ | White | brand-blue | brand-blue | brand-blue |
| 図での置き方 | 56px のアイコン＋下にラベル | 50〜56px のアイコン＋下にラベル | Product Card（白カード＋左にアイコン＋右にラベル） | 56px のアイコン＋下にラベル |

- 各クラウド公式アイコンとの並びを優先し、同じ図の中で他クラウドのテイストを混ぜない。
- 最小表示サイズは 32px。それより小さい場合はロゴバッジが判読できないため PNG 256 から縮小せず SVG を使う。

## 6. 使ってはいけない例

- グリフやバッジの色を系統色・公式 2 色以外に変える。
- ロゴバッジを外す、位置を変える、Safe Area にほかの要素を重ねる。
- AWS 以外のテイストにタイル（下敷き）を付ける／AWS テイストからタイルを外す。
- アイコンに製品名などの文字を入れる。
