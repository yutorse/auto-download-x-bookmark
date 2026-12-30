# auto-download-x-bookmark

X（旧 Twitter）の「ブックマーク」に保存したポストに添付されている画像・動画を、X API を使わずに（=有料プラン不要）Playwright によるブラウザ自動操作で収集・ダウンロードするツールです。

注意:

- 本ツールは `storage_state.json` に保存したログインセッションを利用します。普段の Chrome からクッキーを取り込んで作成します。
- X の仕様変更により動作が変わる可能性があります。
- 利用は自己責任でお願いします。

## セットアップ（mise + uv）

1. ランタイムの用意（mise）

```bash
mise install
```

2. 依存関係と Playwright ブラウザのインストール（uv）

```bash
mise run setup
```

`uv` が自動で仮想環境を作成・利用します（`python.uv_venv_auto=true`）。参考: [mise + uv](https://mise.jdx.dev/mise-cookbook/python.html#mise-uv)

3. ログイン状態を `storage_state.json` に保存

普段の Chrome で x.com にログインできる状態にし、クッキーをエクスポートします。

1. [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm) などをインストール
2. `https://x.com` を開き、拡張機能で **Export**（JSON）→ プロジェクトに `x_cookies.json` として保存
3. 次を実行:

```bash
mise run import-cookies -- x_cookies.json
```

セッションの有効期限が切れたら、同じ手順で `x_cookies.json` を更新して `import-cookies` を再実行してください。

4. 画像・動画のダウンロード

```bash
mise run scrape-test   # 少数件の動作確認
mise run scrape        # 本番（downloads/ に保存）
```

`scrape` 実行時は Chrome ウィンドウが表示されます（X は headless を拒否しやすいため、デフォルトは `--headless false`）。

## オプション（必要に応じて）

`mise.toml` の `scrape` / `scrape-test` タスク引数を編集するか、直接 `uv run scrape_bookmarks.py` を実行してください。

主な引数:

- `--storage`: ログイン状態 JSON（デフォルト: `storage_state.json`）
- `--out`: 保存先ディレクトリ（デフォルト: `downloads`）
- `--headless`: `true` / `false`（デフォルト: `false`）
- `--max-scrolls`: スクロール回数上限（デフォルト: 200）
- `--scroll-wait-ms`: スクロール後の待機ミリ秒（デフォルト: 1200）

## 保存される構成

- `downloads/<tweet_id>/img_<index>_<author_id>.<ext>` のようにツイート ID ごとにフォルダ分けします。
- 画像ファイルには `img_<index>_<author_id>.<ext>` の形式で Twitter ID が含まれます。
- 動画ファイルは `vid_<index>_<author_id>.mp4` の形式で保存します（HLS プレイリストから全セグメントを結合。`mise.toml` の `ffmpeg` で再生しやすい形式に remux します）。
- 画像 URL は `name=orig`（可能な限り原寸）に置き換えて保存を試みます。
- 動画だけ止めたい場合: `--capture-videos false`

## Google Photos へのアップロード（オプション）

ダウンロードした画像・動画を Google Photos にアップロードできます。

### 事前準備

1. Google Cloud Console でプロジェクトを作成
2. Google Photos Library API を有効化
3. OAuth 2.0 クライアント ID（デスクトップアプリケーション）を作成
4. `credentials.json` ファイルをダウンロードしてプロジェクトルートに配置

詳細な手順は `GOOGLE_PHOTOS_SETUP.md` を参照してください。

### 認証

```bash
mise run photos-auth
```

初回実行時にブラウザが開き、Google アカウントでの認証が求められます。

### バッチアップロード

```bash
mise run photos-batch downloads
```

- `downloads` ディレクトリ内のすべての画像・動画を Google Photos にアップロード
- 各ファイルの説明にはツイート作成者の ID（`@username`）が設定されます
- アップロード結果の統計が表示されます

## 参考

- mise Python ガイド: https://mise.jdx.dev/lang/python.html
- mise + uv: https://mise.jdx.dev/mise-cookbook/python.html#mise-uv

## ライセンス

MIT