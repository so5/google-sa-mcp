# 実機での動作確認手順(AI エージェント向け)

対象: Windows、macOS、Linux 上の AI エージェント。自分の OS の欄を、上から順に実行してください。Windows は PowerShell、macOS と Linux は bash か zsh を使います。
起動、設定の読み込み、ツールの一覧は CI(Windows / macOS / Linux)で確認しています。ここでは、**実機の手順と、実際の Google へのアクセス**を確認します。

## 守ること

- 鍵の JSON の中身を、画面やログ、報告に出さないこと。
- 触るのは、テスト用の共有フォルダと、手順 1 で作る `google-sa-mcp-test` フォルダだけにすること。ふだん使っている `~/.config/google-sa-mcp` は変えないこと。
- 失敗したら、直そうとせず、コマンドと出力をそのまま報告すること。

## 事前に人が用意するもの

1. サービスアカウント(SA)の鍵の JSON。Drive、Docs、Sheets、Slides の API は有効にしておく。
2. SA に**編集者**で共有したテスト用フォルダと、その中の、本文のある Google ドキュメント 1 つ。
3. 次の 3 つの値: 鍵のファイルのパス、フォルダの URL、ドキュメントの URL。

Python 3.11 以上が必要です。無ければ、人に依頼してください。

## 1. インストール

**Windows**

```powershell
py --version
$base = "$HOME\google-sa-mcp-test"
py -m venv "$base\venv"
& "$base\venv\Scripts\pip.exe" install https://github.com/so5/google-sa-mcp/archive/refs/heads/master.zip
& "$base\venv\Scripts\google-sa-mcp.exe" --help
```

**macOS / Linux**

```sh
python3 --version
base="$HOME/google-sa-mcp-test"
python3 -m venv "$base/venv"
"$base/venv/bin/pip" install https://github.com/so5/google-sa-mcp/archive/refs/heads/master.zip
"$base/venv/bin/google-sa-mcp" --help
```

期待: `--profile` と `--workspace` の説明が表示される。

## 2. 設定(テスト専用の設定ディレクトリを使う)

ここで設定する `GOOGLE_SA_MCP_CONFIG_DIR` と `base` は、手順 3 でも使います。シェルを開き直した場合は、設定し直してください。

**Windows**

```powershell
$env:GOOGLE_SA_MCP_CONFIG_DIR = "$base\config"
New-Item -ItemType Directory -Force "$base\config\profiles", "$base\work" | Out-Null
Copy-Item "<鍵のファイルのパス>" "$base\config\sa-key.json"
Set-Content -Encoding utf8 "$base\config\profiles\default.json" '{"credentials": {"file": "sa-key.json"}}'
```

(`Set-Content -Encoding utf8` は、Windows PowerShell 5 では BOM 付きになります。BOM があっても読めることも、この確認の対象です。)

**macOS / Linux**

```sh
export GOOGLE_SA_MCP_CONFIG_DIR="$base/config"
mkdir -p "$base/config/profiles" "$base/work"
cp "<鍵のファイルのパス>" "$base/config/sa-key.json"
echo '{"credentials": {"file": "sa-key.json"}}' > "$base/config/profiles/default.json"
chmod -R go-w "$base/config"
chmod 600 "$base/config/sa-key.json"
```

## 3. 実際のアクセスを確認する

次の内容を、`google-sa-mcp-test` フォルダの `check.py` に保存します(UTF-8。全 OS 共通)。

```python
import asyncio, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

base, folder, doc = sys.argv[1:4]
exe = ("venv", "Scripts", "google-sa-mcp.exe") if os.name == "nt" else ("venv", "bin", "google-sa-mcp")
params = StdioServerParameters(
    command=os.path.join(base, *exe),
    args=["--profile", "default", "--workspace", os.path.join(base, "work")],
    env=dict(os.environ))

# upload_deny のフォルダは、大文字小文字を変えても拒否されること
os.makedirs(os.path.join(base, "work", ".SSH"), exist_ok=True)
with open(os.path.join(base, "work", ".SSH", "dummy.txt"), "w") as f:
    f.write("dummy")

CALLS = [
    ("drive_list", {"folder_id": folder}),
    ("docs_read", {"document_id": doc}),
    ("docs_batch_update", {"document_id": doc, "requests": [
        {"insertText": {"endOfSegmentLocation": {}, "text": "\n動作確認の追記"}}]}),
    ("docs_read", {"document_id": doc}),
    ("drive_export_pdf", {"file_id": doc}),
    ("drive_upload", {"folder_id": folder, "local_path": os.path.join(base, "check.py")}),
    ("drive_upload", {"folder_id": folder, "local_path": ".SSH/dummy.txt"}),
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

**Windows**

```powershell
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
& "$base\venv\Scripts\python.exe" "$base\check.py" "$base" "<フォルダの URL>" "<ドキュメントの URL>"
Get-ChildItem "$base\work\scratch\gdrive"
```

**macOS / Linux**

```sh
"$base/venv/bin/python" "$base/check.py" "$base" "<フォルダの URL>" "<ドキュメントの URL>"
ls -l "$base/work/scratch/gdrive"
```

| 出力 | 期待 |
|---|---|
| `tools:` | 30 |
| `drive_list` | テスト用のドキュメントが出る(日本語の名前が文字化けしない) |
| 1 回目の `docs_read` | 本文が返る |
| `docs_batch_update` | `applied 1 request(s)` |
| 2 回目の `docs_read` | 末尾に「動作確認の追記」がある |
| `drive_export_pdf` | 保存先のパスが返り、一覧で PDF が見える |
| 1 回目の `drive_upload` | **失敗する**のが正しい。`outside the workspace` という内容 |
| 2 回目の `drive_upload` | **失敗する**のが正しい。`upload_deny` という内容 |

## 4. AI アプリから使う(任意)

使っている AI アプリに、stdio の MCP サーバーとして登録して、フォルダの一覧とドキュメントの読み取りを頼みます。パスは、すべて実際の絶対パスにします。

| 項目 | 値 |
|---|---|
| コマンド | `google-sa-mcp-test` の中の `venv\Scripts\google-sa-mcp.exe`(Windows)、`venv/bin/google-sa-mcp`(macOS / Linux) |
| 引数 | `--profile default --workspace <work の絶対パス>` |
| 環境変数 | `GOOGLE_SA_MCP_CONFIG_DIR` = `<config の絶対パス>` |

## 5. 報告と後片付け

報告すること: OS と Python のバージョン、各項目の成否、失敗した出力、手順書の分かりにくかった点。
後片付け: 人に確認してから、アプリの登録を消し、`google-sa-mcp-test` フォルダを削除する(鍵のコピーが入っています)。
