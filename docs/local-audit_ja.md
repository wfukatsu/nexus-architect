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
