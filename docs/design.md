# 設計

スコープは [scope.md](scope.md) を参照。この文書は、実装されているツール、設定、拒否の条件の説明です。
[agy-slack-bridge](https://github.com/so5/agy-slack-bridge) の `tools/gdrive_cli.py`(置き換え済み)の挙動を、MCP のツールに移したものが出発点です。

## 前提

- Python(3.11 以上)と公式の `mcp` SDK、stdio。Linux、macOS、Windows で動く(CI で確認)。
- 起動: `google-sa-mcp --profile NAME --workspace DIR`。環境変数 `GOOGLE_SA_MCP_CONFIG_DIR` で設定ディレクトリを上書きする。 プロファイルの代わりに `--key-file <鍵ファイルの絶対パス>` でも起動できる([MCPB バンドル](mcpb.md)で使う)。
- `--workspace` は、ローカルのファイルを読み書きしてよい範囲で、**必須(絶対パス)**。agy は MCP を、プロジェクトのディレクトリではなく agy 自身のカレントディレクトリで起動するため、カレントディレクトリには頼らない。

## 設定

設定ディレクトリ(既定は `~/.config/google-sa-mcp/`)の構成:

```
<config>/
  config.json            # 全体の設定(省略可)
  profiles/NAME.json     # プロファイル(SA の鍵の取り方)
  actions.log            # 実行の記録(JSON Lines、0600)
```

**プロファイル**(`profiles/NAME.json`、未知のキーはエラー):

- `credentials.file`: SA の鍵(JSON)のパス(相対パスは設定ディレクトリが基準)。または
- `credentials.command`: 鍵を標準出力に出すコマンド(例: パスワードマネージャーの CLI)。標準出力と標準エラーは、どこにも出さない。
- どちらか一方だけを指定する。
- `credentials.paths`(任意): 権限を確認して警告する対象のファイル。

**`config.json`**(すべて省略可。未知のキーはエラー):

| キー | 既定 | 内容 |
|---|---|---|
| `upload_deny.names` / `upload_deny.dirs` | 下記 | アップロードを拒否するファイル名とフォルダ名。指定すると、既定値に足すのではなく置き換える。大文字と小文字は区別しない |
| `max_read_chars` | 200,000 | テキストの返却の上限。超える分は切り、切ったことを明記する |
| `max_download_bytes` | 50 MB | `drive_download` と `drive_export_pdf` の上限。超えるときは保存しない |
| `max_upload_bytes` | 50 MB | `drive_upload` と `drive_update` の上限 |
| `batch_max_requests` | 100 | `*_batch_update` の 1 回あたりの `requests` の数 |
| `log_errors` | `false` | 失敗した呼び出しのエラー本文を `actions.log` に残す(デバッグ用) |

`upload_deny` の既定値: `.env*`、`*.pem`、`*.key`、`*.p12`、`id_rsa*`、`id_ed25519*`、`token*.json`、`*credentials*.json`、`*secret*`、`*.kdbx` と、フォルダ `.git`、`.venv`、`node_modules`、`.ssh`、`.aws`、`.gnupg`。

**ファイルの権限:** Linux と macOS では、自分以外が書き込めるプロファイル、`config.json`、それらのフォルダは拒否し、他人が読める鍵のファイルは警告する。Windows には同じ形式の権限がないので、この確認はしない(ACL も調べない)。

**スコープ:** 読み取りは `drive.readonly` などの読み取り専用スコープ、書き込みだけが書き込みスコープを使う。

## 共通の規則

- ID は Drive の URL でも受け付ける。形が不正なら拒否する。
- ローカルのファイルは `--workspace` の中だけを読み書きする(シンボリックリンクを解決した上で判定)。ダウンロード先は `<workspace>/scratch/gdrive/` に固定。
- ファイルの削除と、共有の権限の変更は、実装しない。
- 失敗は `isError` で返す。Google API のエラーは、秘密を除いて、ステータス、`reason`、`message` を返す。
- **再試行:** 読み取りは、`429`、`5xx`、レート制限の `403`、接続エラーのとき、指数バックオフで最大 3 回再試行する。書き込みは再試行しない(二重に適用される恐れがあるため)。
- 実行のたびに `actions.log` に 1 行記録する(時刻、プロファイル、ツール名、成否、対象の ID)。本文などの中身は記録しない。`log_errors` が有効なときだけ、失敗した行にエラーの本文(伏せ字、2,000 文字まで)を加える。
- 読み取りのツール(11 個)には、MCP の注釈 `readOnlyHint: true` を付ける(表示のための情報で、安全の根拠にはしない)。
- ツール名には、サービスの接頭辞(`drive_`、`docs_`、`sheets_`、`slides_`)を付ける。

## Drive のツール(16 個)

| ツール | 引数 | 内容 |
|---|---|---|
| `drive_list` | `folder_id` | フォルダの中の一覧(ID、種類、更新日時、サイズ、名前)。最大 200 件 |
| `drive_search` | `name`、`in_folder`(任意) | 名前の部分一致で検索。最大 50 件 |
| `drive_meta` | `file_id` | メタデータ |
| `drive_read` | `file_id` | テキストで返す(ドキュメントとスライドはテキスト、スプレッドシートは最初のタブの CSV、ほかはテキストとして読めるもの) |
| `drive_download` | `file_id` | `<workspace>/scratch/gdrive/` に保存してパスを返す(ドキュメントとスライドは PDF、スプレッドシートは xlsx) |
| `drive_export_pdf` | `file_id` | ドキュメント、スプレッドシート、スライドを PDF に書き出す。常にファイル全体で、スプレッドシートは全タブが入る(タブが複数なら、返答でタブ名を示し、必要なページを切り出すよう案内する)。10 MB を超えると Google が拒否する(権限のエラーではないと案内する) |
| `drive_comments_list` | `file_id` | コメントと返信の一覧(解決済みかどうかを含む) |
| `drive_comment_add` | `file_id`、`content` | コメントを付ける。「閲覧者(コメント可)」の共有でも通る |
| `drive_comment_reply` | `file_id`、`comment_id`、`content` | 返信する |
| `drive_comment_resolve` | `file_id`、`comment_id` | 解決済みにする |
| `drive_mkdir` | `parent_id`、`name` | フォルダを作る。同名があればそれを返す。マイドライブでも通る |
| `drive_rename` | `file_id`、`name` | 名前を変える |
| `drive_move` | `file_id`、`new_parent_id` | フォルダ間で移動する(所有者は変わらない) |
| `drive_copy` | `file_id`、`folder_id`、`name`(任意) | コピーを作る。**保存先が共有ドライブでなければ拒否する** |
| `drive_upload` | `folder_id`、`local_path`、`name`(任意) | ファイルを新規作成する。**保存先が共有ドライブでなければ拒否する** |
| `drive_update` | `file_id`、`local_path` | 既存ファイルの中身を置き換える。**ドキュメント、スプレッドシート、スライドとフォルダは拒否する** |

アップロード元(`local_path`)は、`--workspace` の中の通常ファイルで、`upload_deny` に当たらないもの。

### マイドライブで新しいファイルが要る場合

サービスアカウント(SA)は容量を持たないため、マイドライブでは、新規作成もコピーもできない(所有者が SA になるため)。拒否のエラーとサーバーの説明文で、エージェントに次を案内する。

- 人が空のファイルを作って SA に「編集者」で共有し、SA が中身を書く。Web で新規作成したドキュメント、スプレッドシート、スライドは、タイトルを変えるまでドライブに保存されない(保存されるまで、保存状態のアイコンも出ない。2026-12-26 確認)。
- 人が**予備の空ファイル**を種類ごとにいくつか用意しておけば、エージェントは、それを `drive_rename` と `drive_move` で目的の名前と場所にしてから編集できる(人の手を毎回は借りない)。予備のファイルは、SA に共有したフォルダの中に置く。移動、改名、編集の通しの実行は、実機で確認済み(スライドで確認、2026-12-26)。

## ドキュメント、スプレッドシート、スライドのツール(14 個)

読み取りと、よく使う単純な操作は個別のツール。書式、表、グラフ、スライドの追加などの細かい編集は、サービスごとに 1 つの `*_batch_update` ツールにする。このツールは、Google の `batchUpdate` のリクエストの配列を受け取り、**サーバーがリクエストの種類を許可リストで検査**してから送る。

| サービス | ツール | 内容 |
|---|---|---|
| ドキュメント | `docs_read` | 見出し、箇条書き、表の構造を保ったテキストで返す。`with_indexes` で位置も返す |
| | `docs_replace_text` | 文字列をすべて置換 |
| | `docs_batch_update` | 許可した種類のリクエストをまとめて適用 |
| | `docs_create` | 空のドキュメントを作る(共有ドライブの中だけ) |
| スプレッドシート | `sheets_info` | タブの名前、ID、大きさ |
| | `sheets_read` | 範囲の値を読む |
| | `sheets_write` | 範囲に値を書く(`RAW` か `USER_ENTERED`) |
| | `sheets_append` | 表の末尾に行を追加 |
| | `sheets_batch_update` | 許可した種類のリクエストをまとめて適用(ピボットテーブルは `updateCells`) |
| | `sheets_create` | 空のスプレッドシートを作る(共有ドライブの中だけ) |
| スライド | `slides_read` | スライドの一覧、各要素のテキストとオブジェクトの ID、発表者ノートの ID と本文、テーマを変えるためのマスター(配色、プレースホルダの ID)とレイアウトの ID |
| | `slides_replace_text` | 文字列をすべて置換 |
| | `slides_batch_update` | 許可した種類のリクエストをまとめて適用。発表者ノートは、ノートの ID への `insertText` / `deleteText` で書く |
| | `slides_create` | 空のプレゼンテーションを作る(共有ドライブの中だけ) |

## `*_batch_update` の検査

- 許可リストにある種類だけを通し、**リストにない種類はすべて拒否**する(Google が種類を増やしても、黙って通らない)。
- 許可リストはサーバーに組み込み、設定では変えられない。
- 1 件でも拒否があれば、全体を適用しない。理由と、許可されている種類の一覧を返す。

次は、**設計として拒否**する。

- タブ、シート、スライドそのものの削除(`deleteTab`、`deleteSheet`、スライドを対象にした `deleteObject`)。`deleteObject` は、対象がスライドかどうかを文書を読んで判定する。スライドを削除しようとした場合は、人が削除できるように、ページ番号とタイトルを返す。
- 画像と動画(Google が外部の URL を取りに行くため、情報を URL に載せて外へ出す経路になる)。
- 保護範囲の追加、変更、削除。外部のデータソースに関する操作。
- スプレッドシートの、外部の URL を取りに行く数式(`IMAGE`、`IMPORTDATA`、`IMPORTXML`、`IMPORTHTML`、`IMPORTFEED`、`IMPORTRANGE`)。`sheets_write`、`sheets_append`、`sheets_batch_update` の、どの深さの文字列も調べる。

### 許可リスト

**ドキュメント:** `insertText`、`replaceAllText`、`deleteContentRange`、`updateTextStyle`、`updateParagraphStyle`、`createParagraphBullets`、`deleteParagraphBullets`、`insertTable`、`insertTableRow`、`insertTableColumn`、`deleteTableRow`、`deleteTableColumn`、`mergeTableCells`、`unmergeTableCells`、`updateTableCellStyle`、`updateTableRowStyle`、`updateTableColumnProperties`、`pinTableHeaderRows`、`insertPageBreak`、`insertSectionBreak`、`updateSectionStyle`、`updateDocumentStyle`、`createHeader`、`createFooter`、`deleteHeader`、`deleteFooter`、`createFootnote`、`createNamedRange`、`deleteNamedRange`、`replaceNamedRangeContent`、`addDocumentTab`、`updateDocumentTabProperties`

**スプレッドシート:** `updateCells`、`repeatCell`、`appendCells`、`appendDimension`、`insertDimension`、`insertRange`、`deleteDimension`、`deleteRange`、`updateDimensionProperties`、`moveDimension`、`autoResizeDimensions`、`mergeCells`、`unmergeCells`、`updateBorders`、`setDataValidation`、`addConditionalFormatRule`、`updateConditionalFormatRule`、`deleteConditionalFormatRule`、`addNamedRange`、`updateNamedRange`、`deleteNamedRange`、`addSheet`、`updateSheetProperties`、`duplicateSheet`、`addChart`、`updateChartSpec`、`updateEmbeddedObjectPosition`、`updateEmbeddedObjectBorder`、`deleteEmbeddedObject`、`updateSpreadsheetProperties`、`sortRange`、`findReplace`、`copyPaste`、`cutPaste`、`pasteData`、`textToColumns`、`trimWhitespace`、`deleteDuplicates`、`addBanding`、`updateBanding`、`deleteBanding`、`setBasicFilter`、`clearBasicFilter`、`addFilterView`、`updateFilterView`、`deleteFilterView`、`addSlicer`、`updateSlicerSpec`、`addDimensionGroup`、`updateDimensionGroup`、`deleteDimensionGroup`

**スライド:** `createSlide`、`updateSlidesPosition`、`duplicateObject`、`createShape`、`createTable`、`createLine`、`createSheetsChart`、`replaceAllShapesWithSheetsChart`、`refreshSheetsChart`、`insertText`、`deleteText`、`replaceAllText`、`updateTextStyle`、`updateParagraphStyle`、`createParagraphBullets`、`deleteParagraphBullets`、`updateShapeProperties`、`updateLineProperties`、`updateLineCategory`、`rerouteLine`、`updatePageProperties`、`updateSlideProperties`、`updatePageElementTransform`、`updatePageElementAltText`、`updatePageElementsZOrder`、`groupObjects`、`ungroupObjects`、`insertTableRows`、`insertTableColumns`、`deleteTableRow`、`deleteTableColumn`、`mergeTableCells`、`unmergeTableCells`、`updateTableCellProperties`、`updateTableBorderProperties`、`updateTableColumnProperties`、`updateTableRowProperties`、`deleteObject`(ページ要素だけ)

`createSheetsChart` と `replaceAllShapesWithSheetsChart` は別のスプレッドシートの ID を取るが、SA が共有されている範囲しか読めないので許可する。

## ブリッジとの契約(agy-slack-bridge)

- ブリッジは、プロジェクトごとの MCP 登録に `--profile NAME` と `--workspace <プロジェクトの絶対パス>` を書く。
- 許可の単位は `mcp(サーバー名/ツール名)`。読み取りのツール(`drive_list`、`drive_search`、`drive_meta`、`drive_read`、`drive_download`、`drive_export_pdf`、`drive_comments_list`、`docs_read`、`sheets_info`、`sheets_read`、`slides_read`)は恒久許可にでき、書き込みのツールは都度の承認にできる。
- ツール名と引数名(`folder_id`、`file_id`、`local_path` など)は、ブリッジが承認のボタンの表示に使う。変えるときはブリッジ側に伝える。
- MCP の設定ディレクトリ、インストール先、プロジェクトの設定ファイルの保護は、ブリッジが行う。
