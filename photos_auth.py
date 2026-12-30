import os
import json
import argparse
from typing import Optional, Dict, Any
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


# Google Photos API のスコープ
SCOPES = ['https://www.googleapis.com/auth/photoslibrary.appendonly']


class GooglePhotosAuth:
	"""Google Photos API認証管理クラス"""
	
	def __init__(self, credentials_file: str = "credentials.json", token_file: str = "token.json"):
		self.credentials_file = credentials_file
		self.token_file = token_file
		self.service = None
	
	def authenticate(self) -> bool:
		"""OAuth 2.0認証を実行"""
		creds = None
		
		# 既存のトークンファイルを確認
		if os.path.exists(self.token_file):
			creds = Credentials.from_authorized_user_file(self.token_file, SCOPES)
		
		# トークンが無効または存在しない場合
		if not creds or not creds.valid:
			if creds and creds.expired and creds.refresh_token:
				print("🔄 トークンを更新中...")
				try:
					creds.refresh(Request())
				except RefreshError:
					print("⚠️ トークン更新に失敗しました。ブラウザで再認証します...")
					creds = None
			if not creds or not creds.valid:
				if not os.path.exists(self.credentials_file):
					print(f"❌ 認証ファイルが見つかりません: {self.credentials_file}")
					print("Google Cloud ConsoleでOAuth 2.0クライアントIDを作成し、")
					print("credentials.jsonファイルをダウンロードしてプロジェクトルートに配置してください。")
					return False
				
				print("🔐 Google Photos API認証を開始...")
				flow = InstalledAppFlow.from_client_secrets_file(
					self.credentials_file, SCOPES
				)
				creds = flow.run_local_server(port=0)
			
			# トークンをファイルに保存
			with open(self.token_file, 'w') as token:
				token.write(creds.to_json())
			print(f"✅ 認証完了。トークンを保存しました: {self.token_file}")
		
		# Google Photos API サービスを構築
		try:
			self.service = build('photoslibrary', 'v1', credentials=creds, static_discovery=False)
			print("✅ Google Photos API サービスが利用可能です")
			return True
		except Exception as e:
			print(f"❌ Google Photos API サービスの構築に失敗: {e}")
			return False
	
	def test_connection(self) -> bool:
		"""API接続をテスト"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return False
		
		try:
			# メディアアイテム一覧を取得してテスト（より基本的なAPI）
			response = self.service.mediaItems().list(pageSize=1).execute()
			print("✅ Google Photos API接続テスト成功")
			return True
		except HttpError as e:
			print(f"❌ Google Photos API接続テスト失敗: {e}")
			return False
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return False
	
	def get_service(self):
		"""認証済みサービスを取得"""
		return self.service


def main():
	parser = argparse.ArgumentParser(description="Google Photos API認証")
	parser.add_argument("--credentials", default="credentials.json", help="OAuth 2.0認証ファイル")
	parser.add_argument("--token", default="token.json", help="トークン保存ファイル")
	parser.add_argument("--test", action="store_true", help="認証後に接続テストを実行")
	args = parser.parse_args()
	
	auth = GooglePhotosAuth(args.credentials, args.token)
	
	if auth.authenticate():
		print("🎉 Google Photos API認証が完了しました！")
		
		if args.test:
			auth.test_connection()
	else:
		print("❌ Google Photos API認証に失敗しました")
		return 1
	
	return 0


if __name__ == "__main__":
	exit(main())
