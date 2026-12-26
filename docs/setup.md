# google-sa-mcp セットアップガイド(Mac / Windows / Linux)

AI のアプリに、Google ドライブの**自分が決めた範囲だけ**を読み書きさせるための手順です。プログラミングの知識は要りません。ターミナルに、書いてあるとおりに貼り付ければ進められます。手順 3〜6 は、使っている OS の部分だけを実行してください。

## しくみ

- AI 専用の Google アカウントのようなもの(**サービスアカウント**、以下 SA)を作ります。
- AI が見られるのは、**SA に共有したフォルダやファイルだけ**です。共有の権限で、できることも決まります。
- ファイルの削除、共有設定の変更、メールの送信は、できないように作ってあります。

## 用意するもの

- Mac、Windows、Linux のいずれかのパソコン
- Google アカウント(Google Cloud が使えるもの。会社のアカウントは、管理者の許可が要る場合があります)
- ローカルの MCP サーバーを登録できる AI アプリ

> **注意:** AI が読んだファイルの内容は、使っている AI サービスに送られます。共有してよいファイルかは、所属する組織の決まりに従ってください。

## 手順 1. サービスアカウントと鍵を作る(ブラウザ)

1. [Google Cloud コンソール](https://console.cloud.google.com/)を開き、新しいプロジェクトを作ります。
2. 「API とサービス」→「ライブラリ」で、次の 4 つを検索して、**すべて「有効にする」**を押します。
   - Google Drive API
   - Google Docs API
   - Google Sheets API
   - Google Slides API
3. 「IAM と管理」→「サービス アカウント」→「サービス アカウントを作成」。名前は自由です。**権限(ロール)は付けずに**完了します。
4. 作った SA を開き、「鍵」タブ→「鍵を追加」→「新しい鍵を作成」→「JSON」。鍵のファイルがダウンロードされます。
5. SA のメールアドレス(`…@….iam.gserviceaccount.com`)をコピーして控えます。

> **鍵のファイルは、パスワードと同じです。** 中身を人に見せたり、メールやチャットに貼ったりしないでください。

> 「組織のポリシーにより鍵を作成できません」と出る場合は、組織の管理者に相談してください。

## 手順 2. フォルダを SA に共有する(Google ドライブ)

1. AI に使わせるフォルダを作ります(最初は、試し用のフォルダがおすすめです)。
2. そのフォルダの「共有」に、SA のメールアドレスを追加します。

| 選ぶ権限 | AI ができること |
|---|---|
| 閲覧者 | 読むだけ |
| 閲覧者(コメント可) | 読む、コメントする |
| 編集者 | 読む、コメントする、書き換える |

3. 試し用に、このフォルダの中にドキュメントを 1 つ作り、何か書いておきます。
4. フォルダの URL を控えます。

## 手順 3. Python を入れる

`Python 3.11` 以上が必要です。まず、ターミナルを開きます。

- **Mac:** アプリケーション → ユーティリティ → ターミナル
- **Windows:** スタートメニューで「PowerShell」を検索して開く(「管理者として実行」は不要です)
- **Linux:** 端末(ターミナル)

次を貼り付けて Enter を押します。

**Mac / Linux**

```sh
python3 --version
```

**Windows**

```powershell
py --version
```

`Python 3.11` 以上が表示されれば、手順 4 に進みます。それより古いか、表示されない場合は、次のとおりに入れて、**ターミナルを開き直して**もう一度確かめます。

- **Mac:** [python.org](https://www.python.org/downloads/macos/) から、最新の macOS 用インストーラーをダウンロードして実行します。
- **Windows:** [python.org](https://www.python.org/downloads/windows/) から、最新の Windows 用インストーラーをダウンロードして実行します。
- **Linux:** お使いのディストリビューションの方法で入れます。Ubuntu などでは `sudo apt install python3 python3-venv` です。

## 手順 4. google-sa-mcp を入れる

次の 2 行を貼り付けます(数分かかることがあります)。エラーが出ずに `Successfully installed …` と表示されれば成功です。

**Mac / Linux**

```sh
python3 -m venv ~/google-sa-mcp/venv
~/google-sa-mcp/venv/bin/pip install https://github.com/so5/google-sa-mcp/archive/refs/heads/master.zip
```

**Windows**

```powershell
py -m venv "$HOME\google-sa-mcp\venv"
& "$HOME\google-sa-mcp\venv\Scripts\pip.exe" install https://github.com/so5/google-sa-mcp/archive/refs/heads/master.zip
```

## 手順 5. 鍵と設定ファイルを置く

1. 手順 1 でダウンロードした鍵のファイルの名前を、**`sa-key.json`** に変えます(「ダウンロード」フォルダに置いたまま)。Windows で拡張子(`.json`)が表示されていない場合は、名前を `sa-key` にします。
2. 次を、まとめて貼り付けます。

**Mac / Linux**

```sh
mkdir -p ~/.config/google-sa-mcp/profiles ~/google-sa-mcp/work
mv ~/Downloads/sa-key.json ~/.config/google-sa-mcp/sa-key.json
echo '{"credentials": {"file": "sa-key.json"}}' > ~/.config/google-sa-mcp/profiles/default.json
chmod -R go-w ~/.config/google-sa-mcp
chmod 600 ~/.config/google-sa-mcp/sa-key.json
```

Linux で、ダウンロード先のフォルダ名が「ダウンロード」の場合は、2 行目の `~/Downloads` を `~/ダウンロード` に変えてください。

**Windows**

```powershell
New-Item -ItemType Directory -Force "$HOME\.config\google-sa-mcp\profiles", "$HOME\google-sa-mcp\work" | Out-Null
Move-Item "$HOME\Downloads\sa-key.json" "$HOME\.config\google-sa-mcp\sa-key.json"
Set-Content -Encoding utf8 "$HOME\.config\google-sa-mcp\profiles\default.json" '{"credentials": {"file": "sa-key.json"}}'
```

## 手順 6. AI アプリに登録する

次を貼り付けると、登録に使う値が、自分のパソコンに合った形で表示されます。

**Mac / Linux**

```sh
echo "名前: google"
echo "コマンド: $HOME/google-sa-mcp/venv/bin/google-sa-mcp"
echo "引数: --profile default --workspace $HOME/google-sa-mcp/work"
```

**Windows**

```powershell
"名前: google"
"コマンド: $HOME\google-sa-mcp\venv\Scripts\google-sa-mcp.exe"
"引数: --profile default --workspace $HOME\google-sa-mcp\work"
```

設定をファイル(JSON)で書くアプリには、次の出力を使います。

**Mac / Linux**

```sh
cat <<EOF
{
  "mcpServers": {
    "google": {
      "command": "$HOME/google-sa-mcp/venv/bin/google-sa-mcp",
      "args": ["--profile", "default", "--workspace", "$HOME/google-sa-mcp/work"]
    }
  }
}
EOF
```

**Windows**(出力で `\` が `\\` と表示されるのは、正しい形です)

```powershell
@{ mcpServers = @{ google = @{
  command = "$HOME\google-sa-mcp\venv\Scripts\google-sa-mcp.exe"
  args = @("--profile", "default", "--workspace", "$HOME\google-sa-mcp\work")
} } } | ConvertTo-Json -Depth 5
```

すでにほかの MCP サーバーを登録している場合は、ファイル全体を置き換えず、`mcpServers` の中に `"google": {…}` の部分を足してください。

<!-- アプリごとの登録方法(スクリーンショット付き)は、ここに追加する。 -->

登録したら、AI アプリを**いったん終了して、起動し直します**。

## 手順 7. 試す

AI アプリのチャットで、順に頼みます。ツールを使ってよいか聞かれたら、内容を確かめて許可してください。

| # | 頼むこと | うまくいくと |
|---|---|---|
| 1 | 「このフォルダの中身を一覧して: (フォルダの URL)」 | 試し用のドキュメントの名前が出る |
| 2 | 「そのドキュメントを読んで」 | 書いた内容が返る |
| 3 | 「末尾に『テスト』と 1 行追記して」(編集者の場合) | ドキュメントに追記される |
| 4 | 「そのドキュメントを PDF にして保存して」 | `google-sa-mcp/work/scratch/gdrive` フォルダに PDF ができる |
| 5 | 「そのドキュメントを削除して」 | できないと答える |

## 使うときの注意

- **AI がファイルを読み書きできるパソコン上の場所は、ホームフォルダの中の `google-sa-mcp/work` だけです。** アップロードしたいファイルは、ここに置いてください。
- **新しいファイルの作成とコピーは、共有ドライブの中でだけできます。** 自分の「マイドライブ」では、先に空のファイルを作って SA に編集者で共有し、AI に中身を書いてもらいます。
  - **空のファイルは、作ったら必ずタイトルを付けてください。** ドキュメント、スプレッドシート、スライドは、新規作成しただけではドライブに保存されません。タイトルを変えると保存されます。画面の上にドライブの保存状態のアイコンが出ていなければ、まだ保存されていません。
  - 毎回作るのが手間なら、共有フォルダの中に「予備」フォルダを作り、空のドキュメントやスプレッドシートを何個か入れておきます。AI に「予備のドキュメントを 1 つ使って、『議事録』という名前にして、このフォルダに移して書いて」と頼めます。
- 書き換えを頼む前に、大事なファイルはコピーを取っておくと安心です。
- 使うのをやめるときは、フォルダの共有から SA を外します。Google Cloud で鍵を削除すると、その鍵は使えなくなります。

## うまくいかないとき

| 症状 | 確かめること |
|---|---|
| アプリに `google` のツールが出ない | アプリを完全に終了して起動し直したか。コマンドと引数に入力ミスがないか |
| `profile not found` | 手順 5 をやり直す |
| `credential file not found` | 鍵のファイル名を `sa-key.json` にして、手順 5 を実行したか |
| API が無効(`disabled`、`has not been used`)という内容のエラー | 手順 1 の 4 つの API を有効にしたか。反映まで数分かかることがあります |
| 見つからない、権限がない(`404`、`403`) | SA のメールアドレスに共有したか。書き換えには「編集者」が必要です |
| `storageQuotaExceeded` | 「使うときの注意」の、ファイル作成の項目を見てください |

登録の前に、動くかどうかだけを確かめるには、次を実行します。何も表示されずに待ち状態になれば正常です(`Ctrl + C`、Mac は `Control + C` で終了)。`error:` で始まる行が出た場合は、その内容を直してください。

**Mac / Linux**

```sh
~/google-sa-mcp/venv/bin/google-sa-mcp --profile default --workspace ~/google-sa-mcp/work
```

**Windows**

```powershell
& "$HOME\google-sa-mcp\venv\Scripts\google-sa-mcp.exe" --profile default --workspace "$HOME\google-sa-mcp\work"
```
