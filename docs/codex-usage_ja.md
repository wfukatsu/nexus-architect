# Codex で Nexus Architect を使う

Nexus Architect は引き続き Claude Code plugin として利用できます。同時に、リポジトリ直下の `AGENTS.md` により Codex からも利用できます。`AGENTS.md` はすべてのランタイムに共通する唯一の入口文書で、その § Runtimes 節に Codex 向けの読み替え規則があります。

### 指示ファイルのサイズ

Codex は `AGENTS.md` を `project_doc_max_bytes`（既定 32 KiB）までしか読まず、それを超えた部分は警告なしに切り捨てます。このリポジトリは `AGENTS.md` を 32 KiB 未満に保っている（超えると `tools/docs_consistency.test.py` が失敗する）ため、既定値のままで足ります。リポジトリより上の階層に自分の大きな指示ファイルを置いている場合は、`~/.codex/config.toml` で上限を引き上げてください:

```toml
project_doc_max_bytes = 65536
```

## セットアップ

リポジトリをクローンし、必要に応じて依存パッケージを入れます。

```bash
git clone https://github.com/wfukatsu/nexus-architect.git
cd nexus-architect
pip install -r requirements.txt
```

Mermaid のレンダリングが必要な場合は任意で入れます。

```bash
npm install -g @mermaid-js/mermaid-cli
```

## スキルの呼び出し方

Claude Code では `/nexus:start`、`/product:start`、`/architect:start`、`/scalardb:model` のような slash command が使えます。

Codex では同じコマンド文字列をチャットで依頼してください。Codex は `AGENTS.md` § Runtimes の規則に従って対応する `SKILL.md` を読みます。

- `/product:start` -> `skills/product/start/SKILL.md`（product スキルは `skills/product/` 配下にネストされています）
- `/nexus:start ./path/to/project` -> `skills/nexus/start/SKILL.md`（全体の入口。選択肢は番号つきリストで提示されます。[ワークフロー入口ガイド](workflow-entry_ja.md)）
- `/architect:start ./path/to/project` -> `skills/architect/entry/start/SKILL.md`
- `/architect:pipeline ./path/to/project` -> `skills/architect/entry/pipeline/SKILL.md`
- `/scalardb:model` -> `skills/scalardb/model/SKILL.md`
- `/scalardb:review-code ./path/to/app` -> `skills/scalardb/review-code/SKILL.md`

次のようにファイルを直接指定しても構いません。

```text
skills/architect/design/design-microservices/SKILL.md を使って ./target-app の目標アーキテクチャを設計してください。
```

## 互換ルール

Codex では Claude Code の tool 参照を次のように読み替えます。

| Claude Code の参照 | Codex での動作 |
|---|---|
| `Read` | `sed`, `cat`, `rg` などでファイルを読む |
| `Write`, `Edit`, `MultiEdit` | `apply_patch` で編集する |
| `Bash` | shell command を実行する |
| `Glob`, `Grep`, `LS` | `rg --files`, `rg`, `find`, `ls` を使う |
| `WebFetch`, `WebSearch` | Codex の web access、Context7、または承認済み `curl` を使う |
| `AskUserQuestion` | 番号付き選択肢をチャットで提示し、回答を待つ |
| `Agent`（旧称 `Task`）、`Subagent` | ユーザーが明示的に sub-agent 利用を依頼しない限り、Codex のメインスレッドで実行する |
| `Skill` | 参照された `SKILL.md` を開いて従う |
| `/ship`, `/steward`（Claude Ship） | 利用不可: Claude Code のコマンドです。Codex ではデリバリースキルは引き継ぎ案内を表示しません。Claude Ship のホスト側（Code Review・PR Steward・Claude Approvals）は GitHub の pull request そのものに作用するため、文書化された条件はすべて GitHub 側にあるので、リポジトリで有効化されていれば Codex が個人のアカウントで開いた PR も対象になる見込みで（ドキュメントからの読み取りで、実測はしていません）、`tools/lib/claude_ship.py <project> pr <number>` で同じように状態を読めます。PR Steward は bot / App の ID で作成された pull request をスキップするので、個人の GitHub アカウントで push してください。`/architect:setup-ship` はそのまま動きます（`rules/delivery/claude-ship.md` § 2） |

## 実行時パス

Codex ではリポジトリ root を `CLAUDE_PLUGIN_ROOT` とみなします。これは skill 本文中の `${CLAUDE_PLUGIN_ROOT}` の読み替え規則で、その名前の shell 変数は設定されません。パスが必要なコマンドにはリポジトリ root そのものを渡します（移行 skill の STEP 0 に記載）。

通常の出力先は以下です。

```text
reports/      分析・設計ドキュメント
generated/    生成コード
work/         パイプライン状態と中間コンテキスト
```

一部の database migration スキルは `.claude/configuration/databases.env` と `.claude/output/` を使います。これは Claude Code との互換パスとして残し、Codex からも同じ設定を使えるようにします。

スキルが `.claude/docs/` や `.claude/rules/` の Claude インストール済み参照ファイルを指す場合、Codex ではリポジトリ内の `skills/common/references/` と `rules/` の実体を使います。

Migration スキルが `${CLAUDE_PLUGIN_ROOT}/subagents/<db>/` または `${CLAUDE_PLUGIN_ROOT}/skills/common/subagents/<db>/` の subagent prompt template を指す場合、Codex では `skills/common/subagents/<db>/` を使います。

## 検証

Claude Code では hooks が自動で実行されます（検証スクリプトは `PostToolUse` hook、ゲートの hook は Bash に対する `PreToolUse` hook）。Codex では必要に応じて手動実行してください（Backlog Delivery で push、PR/MR の作成、マージを行う前には `hooks/block-on-gate-fail.sh <project>` も実行します。終了コードが 0 以外なら品質ゲートの判定が FAIL で、引き渡しはそこで止まります。複数の Issue を並行して進めているときは、その Issue のチェックアウトの中で実行してください。そこから、その Issue の判定を探します）。

```bash
hooks/validate-frontmatter.sh reports/before/example/technology-stack.md
hooks/validate-mermaid.sh reports/before/example/codebase-structure.md
hooks/validate-security-masking.sh reports/before/example/technology-stack.md
```

3 つの検証 hook はいずれも Claude Code の stdin JSON 形式を引き続き受け付けるため、Claude Code 互換性は維持されます。

4 つ目の hook `hooks/record_token_usage.py` は Claude Code のペイロードを stdin から読むもので、手で実行しても
何もしません。Codex では `work/pipeline-progress.json` を観測するものがないため、フェーズにスタンプを打ったら
対応する監査イベントを自分で追記してください（`skills/common/progress-registry.md` § Audit Log）。

```bash
python3 tools/lib/audit_log.py <project_dir> PHASE_STARTED phase=investigate plugin=architect
python3 tools/lib/audit_log.py <project_dir> PHASE_COMPLETED phase=investigate plugin=architect
```

## Claude Code 互換性

Claude Code での使い方はこれまで通りです。

```bash
claude plugin marketplace add wfukatsu/nexus-architect
claude plugin install product@nexus-architect --scope user
claude plugin install architect@nexus-architect --scope user
claude plugin install scalardb@nexus-architect --scope user
claude plugin install infra@nexus-architect --scope user claude plugin install nexus@nexus-architect --scope user
```

インストール後は、`README.md` に記載された `/product:*`、`/architect:*`、`/scalardb:*`、`/infra:*` のコマンドを利用できます。

Claude Code も同じ `AGENTS.md` を読みます。v2.1.277 以降は直接読み、それ以前の版でも、リポジトリの `CLAUDE.md` の中身である `@AGENTS.md` の import を通じて読みます。**Project instructions** の設定がどれであっても、import した `AGENTS.md` を二重に読み込むことはありません。
