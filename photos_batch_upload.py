#!/usr/bin/env python3
"""
Google Photos バッチアップロードツール
Xのブックマークからダウンロードした画像・動画をGoogle Photosに一括アップロード
"""

import os
import argparse
import mimetypes
import requests
from typing import Optional, Dict, Any, List
from pathlib import Path
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


class GooglePhotosBatchUploader:
	"""Google Photos バッチアップロードクラス"""
	
	def __init__(self, credentials_file: str = 'credentials.json', token_file: str = 'token.json'):
		self.credentials_file = credentials_file
		self.token_file = token_file
		self.service = None
		self.creds = None

	def _authenticate(self) -> bool:
		"""認証を実行"""
		creds = None
		
		# 既存のトークンファイルを確認
		if os.path.exists(self.token_file):
			creds = Credentials.from_authorized_user_file(self.token_file, ['https://www.googleapis.com/auth/photoslibrary.appendonly'])
		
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
					print(f"{self.credentials_file}ファイルをダウンロードしてプロジェクトルートに配置してください。")
					return False
				
				print("🔐 Google Photos API認証を開始...")
				flow = InstalledAppFlow.from_client_secrets_file(self.credentials_file, ['https://www.googleapis.com/auth/photoslibrary.appendonly'])
				creds = flow.run_local_server(port=0)
			
			# トークンを保存
			with open(self.token_file, 'w') as token:
				token.write(creds.to_json())
			print(f"✅ 認証完了。トークンを保存しました: {self.token_file}")
		
		try:
			self.service = build('photoslibrary', 'v1', credentials=creds, static_discovery=False)
			self.creds = creds
			print("✅ Google Photos API サービスが利用可能です")
			return True
		except Exception as e:
			print(f"❌ Google Photos API サービスの構築に失敗: {e}")
			return False

	def upload_single_file(self, file_path: str, description: str = "") -> Optional[str]:
		"""単一ファイルをアップロード"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return None
		
		if not os.path.exists(file_path):
			print(f"❌ ファイルが見つかりません: {file_path}")
			return None
		
		try:
			mime_type, _ = mimetypes.guess_type(file_path)
			if not mime_type:
				mime_type = 'application/octet-stream'
			
			print(f"📤 アップロード中: {os.path.basename(file_path)}")
			
			# アクセストークンを更新
			self.creds.refresh(Request())
			access_token = self.creds.token
			
			# ファイルを読み込み
			with open(file_path, 'rb') as f:
				file_data = f.read()
			
			# アップロードURLにファイルを送信
			upload_url = 'https://photoslibrary.googleapis.com/v1/uploads'
			headers = {
				'Authorization': f'Bearer {access_token}',
				'Content-Type': 'application/octet-stream',
				'X-Goog-Upload-Protocol': 'raw',
				'X-Goog-Upload-File-Name': os.path.basename(file_path)
			}
			
			upload_response = requests.post(upload_url, data=file_data, headers=headers)
			upload_response.raise_for_status()
			
			# アップロードトークンを取得
			upload_token = upload_response.text
			if not upload_token:
				print("❌ アップロードトークンの取得に失敗")
				return None
			
			# メディアアイテムを作成
			media_item_body = {
				'newMediaItems': [{
					'description': description,
					'simpleMediaItem': {
						'uploadToken': upload_token
					}
				}]
			}
			
			create_response = self.service.mediaItems().batchCreate(
				body=media_item_body
			).execute()
			
			# 作成されたメディアアイテムのIDを取得
			new_media_items = create_response.get('newMediaItemResults', [])
			if new_media_items:
				media_item_id = new_media_items[0].get('mediaItem', {}).get('id')
				print(f"✅ アップロード完了: {os.path.basename(file_path)} (ID: {media_item_id})")
				return media_item_id
			else:
				print("❌ メディアアイテムの作成に失敗")
				print(f"レスポンス: {create_response}")
				return None
				
		except HttpError as e:
			print(f"❌ アップロードエラー: {e}")
			return None
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return None

	def batch_upload_from_directory(self, downloads_dir: str) -> Dict[str, Any]:
		"""ダウンロードディレクトリから一括アップロード"""
		if not self._authenticate():
			print("❌ 認証に失敗したため、アップロードを中止します。")
			return {"success": False, "uploaded": 0, "failed": 0, "errors": []}
		
		downloads_path = Path(downloads_dir)
		if not downloads_path.exists():
			print(f"❌ ダウンロードディレクトリが見つかりません: {downloads_dir}")
			return {"success": False, "uploaded": 0, "failed": 0, "errors": []}
		
		uploaded_items = []
		failed_items = []
		
		# 各ツイートディレクトリを処理
		for tweet_dir in downloads_path.iterdir():
			if not tweet_dir.is_dir():
				continue
			
			tweet_id = tweet_dir.name
			print(f"\n📁 ツイートディレクトリを処理中: {tweet_id}")
			
			# ディレクトリ内のファイルを処理
			for file_path in tweet_dir.iterdir():
				if not file_path.is_file():
					continue
				if file_path.name.startswith("."):
					continue
				
				# ファイル名からauthor_idを抽出
				filename = file_path.name
				author_id = "unknown"
				
				# ファイル名にauthor_idが含まれている場合（例: img_01_username.jpg）
				if "_" in filename:
					parts = filename.split("_")
					if len(parts) >= 3:  # prefix_index_authorid.ext
						author_id = parts[-1].split(".")[0]  # 拡張子を除く
				
				# descriptionを作成（Twitter IDのみ）
				description = f"@{author_id}" if author_id != "unknown" else ""
				
				# ファイルをアップロード
				media_item_id = self.upload_single_file(str(file_path), description)
				
				if media_item_id:
					uploaded_items.append({
						"file": str(file_path),
						"media_item_id": media_item_id,
						"tweet_id": tweet_id,
						"author_id": author_id
					})
				else:
					failed_items.append({
						"file": str(file_path),
						"tweet_id": tweet_id,
						"author_id": author_id
					})
		
		# 結果を返す
		result = {
			"success": len(failed_items) == 0,
			"uploaded": len(uploaded_items),
			"failed": len(failed_items),
			"uploaded_items": uploaded_items,
			"failed_items": failed_items
		}
		
		print(f"\n📊 バッチアップロード結果:")
		print(f"   成功: {len(uploaded_items)}")
		print(f"   失敗: {len(failed_items)}")
		
		return result

	def create_album(self, album_title: str) -> Optional[str]:
		"""アルバムを作成"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return None
		
		try:
			response = self.service.albums().create(body={'album': {'title': album_title}}).execute()
			album_id = response.get('id')
			print(f"✅ アルバム作成完了: {album_title} (ID: {album_id})")
			return album_id
		except HttpError as e:
			print(f"❌ アルバム作成エラー: {e}")
			return None
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return None

	def add_to_album(self, album_id: str, media_item_ids: List[str]) -> bool:
		"""メディアアイテムをアルバムに追加"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return False
		
		try:
			self.service.albums().batchAddMediaItems(
				albumId=album_id,
				body={'mediaItemIds': media_item_ids}
			).execute()
			print(f"✅ メディアアイテムをアルバム {album_id} に追加しました")
			return True
		except HttpError as e:
			print(f"❌ アルバム追加エラー: {e}")
			return False
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return False


def main():
	parser = argparse.ArgumentParser(description="Google Photos バッチアップロードツール")
	parser.add_argument("downloads_dir", help="ダウンロードディレクトリのパス")
	args = parser.parse_args()

	uploader = GooglePhotosBatchUploader()
	result = uploader.batch_upload_from_directory(args.downloads_dir)
	
	if result["success"]:
		print("🎉 バッチアップロードが完了しました！")
		return 0
	else:
		print("❌ 一部のアップロードに失敗しました")
		return 1


if __name__ == "__main__":
	exit(main())
