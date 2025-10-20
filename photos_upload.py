import os
import argparse
import mimetypes
import requests
from typing import Optional, Dict, Any
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


class GooglePhotosUploader:
	"""Google Photos API ファイルアップロードクラス"""
	
	def __init__(self, credentials_file: str = "credentials.json", token_file: str = "token.json"):
		self.credentials_file = credentials_file
		self.token_file = token_file
		self.service = None
		self._authenticate()
	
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
				creds.refresh(Request())
			else:
				print("❌ 認証が必要です。先に `mise run photos-auth` を実行してください。")
				return False
			
			# トークンをファイルに保存
			with open(self.token_file, 'w') as token:
				token.write(creds.to_json())
		
		# Google Photos API サービスを構築
		try:
			self.service = build('photoslibrary', 'v1', credentials=creds, static_discovery=False)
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
			# ファイルのMIMEタイプを取得
			mime_type, _ = mimetypes.guess_type(file_path)
			if not mime_type:
				mime_type = 'application/octet-stream'
			
			print(f"📤 アップロード中: {os.path.basename(file_path)}")
			
			# 認証トークンを取得
			creds = self.service._http.credentials
			creds.refresh(Request())
			access_token = creds.token
			
			# ファイルを読み込み
			with open(file_path, 'rb') as f:
				file_data = f.read()
			
			# アップロードリクエスト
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
	
	def create_album(self, album_title: str) -> Optional[str]:
		"""アルバムを作成"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return None
		
		try:
			album_body = {
				'album': {
					'title': album_title
				}
			}
			
			response = self.service.albums().create(body=album_body).execute()
			album_id = response.get('id')
			print(f"✅ アルバム作成完了: {album_title} (ID: {album_id})")
			return album_id
			
		except HttpError as e:
			print(f"❌ アルバム作成エラー: {e}")
			return None
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return None
	
	def add_to_album(self, media_item_id: str, album_id: str) -> bool:
		"""メディアアイテムをアルバムに追加"""
		if not self.service:
			print("❌ サービスが初期化されていません")
			return False
		
		try:
			body = {
				'mediaItemIds': [media_item_id]
			}
			
			self.service.albums().batchAddMediaItems(
				albumId=album_id,
				body=body
			).execute()
			
			print(f"✅ アルバムに追加完了: {media_item_id}")
			return True
			
		except HttpError as e:
			print(f"❌ アルバム追加エラー: {e}")
			return False
		except Exception as e:
			print(f"❌ 予期しないエラー: {e}")
			return False


def main():
	parser = argparse.ArgumentParser(description="Google Photos 単一ファイルアップロード")
	parser.add_argument("file", help="アップロードするファイルのパス")
	parser.add_argument("--description", default="", help="ファイルの説明")
	parser.add_argument("--album", help="アルバム名（指定した場合、アルバムを作成して追加）")
	parser.add_argument("--credentials", default="credentials.json", help="認証ファイル")
	parser.add_argument("--token", default="token.json", help="トークンファイル")
	args = parser.parse_args()
	
	uploader = GooglePhotosUploader(args.credentials, args.token)
	
	if not uploader.service:
		print("❌ 認証に失敗しました")
		return 1
	
	# ファイルをアップロード
	media_item_id = uploader.upload_single_file(args.file, args.description)
	
	if not media_item_id:
		print("❌ アップロードに失敗しました")
		return 1
	
	# アルバムが指定されている場合
	if args.album:
		album_id = uploader.create_album(args.album)
		if album_id:
			uploader.add_to_album(media_item_id, album_id)
	
	print("🎉 アップロード処理が完了しました！")
	return 0


if __name__ == "__main__":
	exit(main())
