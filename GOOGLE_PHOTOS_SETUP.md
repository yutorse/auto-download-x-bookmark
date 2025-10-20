# Google Photos API セットアップガイド

## 1. Google Cloud Console での設定

### プロジェクト作成

1. [Google Cloud Console](https://console.cloud.google.com/) にアクセス
2. 新しいプロジェクトを作成（例: `x-bookmark-photos`）

### Google Photos Library API の有効化

1. 「API とサービス」→「ライブラリ」
2. 「Google Photos Library API」を検索して有効化

### OAuth 2.0 クライアント ID の作成

1. 「API とサービス」→「認証情報」
2. 「認証情報を作成」→「OAuth クライアント ID」
3. アプリケーションの種類: 「デスクトップアプリケーション」
4. 名前: `X Bookmark Photos Uploader`
5. 「作成」をクリック

### 認証ファイルのダウンロード

1. 作成された OAuth 2.0 クライアント ID をクリック
2. 「JSON をダウンロード」をクリック
3. ダウンロードしたファイルを `credentials.json` としてプロジェクトルートに配置

## 2. 認証の実行

```bash
# 依存関係のインストール
mise run setup

# Google Photos API認証
mise run photos-auth
```

## 3. 認証フロー

1. ブラウザが自動で開きます
2. Google アカウントでログイン
3. 「このアプリは確認されていません」→「詳細」→「安全ではないページに移動」
4. 「アクセスを許可」をクリック
5. 認証完了後、`token.json`が保存されます

## 4. ファイル構成

```
auto-download-x-bookmark/
├── credentials.json  # OAuth 2.0認証ファイル（手動配置）
├── token.json        # 認証トークン（自動生成）
└── photos_auth.py    # 認証スクリプト
```

## 5. トラブルシューティング

### 「このアプリは確認されていません」エラー

- Google Cloud Console で OAuth 同意画面を設定
- テストユーザーに自分のアカウントを追加

### 認証ファイルが見つからない

- `credentials.json`がプロジェクトルートにあるか確認
- ファイル名が正確か確認

### API 接続エラー

- Google Photos Library API が有効化されているか確認
- プロジェクトの課金設定を確認

### スコープエラー（403: Request had insufficient authentication scopes）

**重要**: このエラーは認証自体は成功しているが、Google Cloud Console での設定に問題がある可能性があります。

**解決方法**:

1. **OAuth 同意画面の設定確認**:

   - 「API とサービス」→「OAuth 同意画面」
   - 「スコープ」タブで `https://www.googleapis.com/auth/photoslibrary` が追加されているか確認
   - 追加されていない場合は「スコープを追加」で追加

2. **テストユーザーの確認**:

   - 「テストユーザー」タブで自分のメールアドレスが追加されているか確認
   - 追加されていない場合は「+ ユーザーを追加」で追加

3. **プロジェクトの課金設定**:

   - Google Photos Library API は課金が必要な API です
   - 「課金」→「アカウントをリンク」で課金アカウントを設定

4. **API の有効化確認**:
   - 「API とサービス」→「ライブラリ」
   - 「Google Photos Library API」が有効になっているか確認

### 認証は成功するが接続テストでエラー

- 認証自体は成功している場合、実際のアップロード機能では正常に動作する可能性があります
- 接続テストのエラーは無視して、次のステップ（ファイルアップロード）に進むことを推奨

### よくある設定ミス

1. **OAuth 同意画面の設定不備**:

   - スコープが追加されていない
   - テストユーザーが追加されていない

2. **課金設定の未設定**:

   - Google Photos Library API は課金が必要
   - 無料枠でも課金アカウントの設定が必要

3. **API の有効化忘れ**:

   - Google Photos Library API が有効化されていない

4. **プロジェクトの選択間違い**:
   - 正しいプロジェクトが選択されていない
   - 複数のプロジェクトがある場合に間違ったプロジェクトを選択
