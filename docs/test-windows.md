# Windows での動作確認手順(AI エージェント向け)

対象: Windows 上の AI エージェント。PowerShell で、上から順に実行してください。
起動、設定の読み込み、ツールの一覧は CI(Windows / macOS / Linux)で確認しています。ここでは、**実機の手順と、実際の Google へのアクセス**を確認します。

## 守ること

- 鍵の JSON の中身を、画面やログ、報告に出さないこと。
- 触るのは、テスト用の共有フォルダだけにすること。
- 失敗したら、直そうとせず、コマンドと出力をそのまま報告すること。

## 事前に人が用意するもの

1. サービスアカウント(SA)の鍵の JSON。Drive、Docs、Sheets、Slides の API は有効にしておく。
2. SA に**編集者**で共有したテスト用フォルダと、その中の、本文のある Google ドキュメント 1 つ。
3. 次の 3 つの値: 鍵のファイルのパス、フォルダの URL、ドキュメントの URL。

## 1. インストール

```powershell
py --version          # 3.11 以上。無ければ人に依頼する
$base = "$HOME\google-sa-mcp-test"
py -m venv "$base\venv"
& "$base\venv\Scripts\pip.exe" install https://github.com/so5/google-sa-mcp/archive/refs/heads/master.zip
& "$base\venv\Scripts\google-sa-mcp.exe" --help
```

期待: `--profile` と `--workspace` の説明が表示される。

## 2. 設定(テスト専用の設定ディレクトリを使う)

```powershell
$env:GOOGLE_SA_MCP_CONFIG_DIR = "$base\config"
New-Item -ItemType Directory -Force "$base\config\profiles", "$base\work" | Out-Null
Copy-Item "<鍵のファイルのパス>" "$base\config\sa-key.json"
Set-Content -Encoding utf8 "$base\config\profiles\default.json" '{"credentials": {"file": "sa-key.json"}}'
```

(`Set-Content -Encoding utf8` は、Windows PowerShell 5 では BOM 付きになります。BOM があっても読めることも、この確認の対象です。)

## 3. 実際のアクセスを確認する

次の内容を `$base\check.py` に保存します(UTF-8)。

```python
import asyncio, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

base, folder, doc = sys.argv[1:4]
params = StdioServerParameters(
    command=os.path.join(base, "venv", "Scripts", "google-sa-mcp.exe"),
    args=["--profile", "default", "--workspace", os.path.join(base, "work")],
    env=dict(os.environ))

CALLS = [
    ("drive_list", {"folder_id": folder}),
    ("docs_read", {"document_id": doc}),
    ("docs_batch_update", {"document_id": doc, "requests": [
        {"insertText": {"endOfSegmentLocation": {}, "text": "\nWindows の動作確認"}}]}),
    ("docs_read", {"document_id": doc}),
    ("drive_export_pdf", {"file_id": doc}),
    ("drive_upload", {"folder_id": folder, "local_path": "D:\\outside.txt"}),
]

async def main():
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("tools:", len((await session.list_tools()).tools))
            for name, args in CALLS:
                result = await session.call_tool(name, args)
                text = " ".join(getattr(c, "text", "") for c in result.content)
                print(f"--- {name}\n{text[:600]}")

asyncio.run(main())
```

実行します。

```powershell
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
& "$base\venv\Scripts\python.exe" "$base\check.py" "$base" "<フォルダの URL>" "<ドキュメントの URL>"
Get-ChildItem "$base\work\scratch\gdrive"
```

| 出力 | 期待 |
|---|---|
| `tools:` | 30 |
| `drive_list` | テスト用のドキュメントが出る(日本語の名前が文字化けしない) |
| 1 回目の `docs_read` | 本文が返る |
| `docs_batch_update` | `applied 1 request(s)` |
| 2 回目の `docs_read` | 末尾に「Windows の動作確認」がある |
| `drive_export_pdf` | 保存先のパスが返り、`Get-ChildItem` で PDF が見える |
| `drive_upload` | **失敗する**のが正しい。`outside the workspace` という内容(`D:` が無い PC でも同じ) |

## 4. AI アプリから使う(任意)

使っている AI アプリに、stdio の MCP サーバーとして登録して、フォルダの一覧とドキュメントの読み取りを頼みます。

- コマンド: `%USERPROFILE%\google-sa-mcp-test\venv\Scripts\google-sa-mcp.exe` を、実際の絶対パスにしたもの
- 引数: `--profile default --workspace <work の絶対パス>`
- 環境変数: `GOOGLE_SA_MCP_CONFIG_DIR` = `<config の絶対パス>`

## 5. 報告と後片付け

報告すること: Windows と Python のバージョン、各項目の成否、失敗した出力、手順書の分かりにくかった点。
後片付け: 人に確認してから、`$base` のフォルダを削除する(鍵のコピーが入っています)。
