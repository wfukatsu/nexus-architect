# 複数の AI で分析を分担する、既存レポートをレビューする

`/nexus:orchestrate` では、Orca で分析を分担するか、既存レポートを指定した AI にレビューさせるかを選べます。Claude Code 単体、Codex 単体、Omnigent での実行方法は変わりません。通常の `/nexus:start` や `/architect:pipeline` では追加の CLI を探したり起動したりしません。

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

**分析ではソースコードを外部の AI に送ります。** 各担当が受け取るのは、プレビューの `files` にある Git 管理下の作業ファイル（UTF-8、合計 1 MiB 以下）、担当スキルと参照資料、前の段階までのレポートです。`tools/orchestration/analysis.py` に列挙したソースや設定ファイルが対象です。隠しパス、生成物、未追跡ファイル、代表的な認証情報のファイル名は除外します。機密情報を検出した行を伏せ、行番号を `redactions` に表示します。自動検出には限界があります。承認前に送信内容を確認し、信頼できる Orca ホストを使ってください。

コーディネーターがフェーズ単位でレポートを検証し、`work/orchestration/<id>/output/reports/` に保存します。進捗、コンテキスト、監査記録は `output/work/` に置き、元のプロジェクトの進捗や判定は維持します。`status "$project" --run=<id>` で各担当の状態を確認できます。`output` ディレクトリを `review` の対象にもできます。失敗が確定した場合は承認済みのコマンドに `--resume=<id>` を追加します。完了分の内容を再確認し、未完了分だけ実行します。状態が未確定の担当が残る間は再開できません。対象は分析 6 フェーズまでです。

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
