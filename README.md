# auto-download-x-bookmark

X（旧 Twitter）の「ブックマーク」に保存したポストに添付されている画像・動画を、X API を使わずに（=有料プラン不要）Playwright によるブラウザ自動操作で収集・ダウンロードするツールです。

注意:

- 本ツールはブラウザにログイン済みのユーザーセッション（`storage_state.json`）を利用します。最初に手動ログインが必要です。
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

- `uv`が自動で仮想環境を作成・利用します（`python.uv_venv_auto=true`）。参考: [mise + uv](https://mise.jdx.dev/mise-cookbook/python.html#mise-uv)

3. 一度だけログイン用ブラウザを起動してセッション保存

```bash
mise run login
```

- ブラウザが開いたら X にログインしてください。
- ブックマークページ（`https://x.com/i/bookmarks`）が表示され、ブックマークが読める状態になったら、ターミナルの指示に従って保存を完了します。

4. 画像・動画のダウンロード実行

```bash
mise run scrape
```

## オプション（必要に応じて）

- `mise.toml` の `scrape` タスク引数を編集してください。
- 主な引数:
  - `--storage`: ログイン状態を保存/読み込みする JSON（デフォルト: `storage_state.json`）
  - `--out`: 画像・動画の保存先ディレクトリ（デフォルト: `downloads`）
  - `--headless`: ヘッドレス実行（`true`/`false`、デフォルト: `true`）
  - `--max-scrolls`: スクロール回数上限（デフォルト: 200）
  - `--scroll-wait-ms`: スクロール後の待機時間ミリ秒（デフォルト: 1200）
  - `--download-workers`: メディアダウンロード並列数（デフォルト: 8）

## 保存される構成

- `downloads/<tweet_id>/img_<index>_<author_id>.<ext>` のようにツイート ID ごとにフォルダ分けします。
- 画像ファイルには `img_<index>_<author_id>.<ext>` の形式で Twitter ID が含まれます。
- 動画ファイルは `vid_<index>.<ext>` の形式で保存されます。
- 画像・動画 URL は `name=orig`（可能な限り原寸）に置き換えて保存を試みます。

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

- MIT
