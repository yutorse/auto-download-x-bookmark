import argparse
import os
import re
import time
from collections import defaultdict
from typing import Dict, List, Set, Tuple

import httpx
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from tqdm import tqdm

from utils import ensure_dir, sanitize_filename, derive_filename_from_url, to_orig_image_url, extract_tweet_id_from_article_href


ArticleMedia = Tuple[str, str, bool, str]  # (tweet_id, media_url, is_video, author_id)


essential_selectors = {
	"article": "article",
	"image": 'article img[src*="pbs.twimg.com/media"]',
	"status_link": 'a[href*="/status/"]',
}


def collect_media_from_view(page, video_tweet_ids: Set[str]) -> List[ArticleMedia]:
	media: List[ArticleMedia] = []
	# 各 article ごとに、status リンクから tweet_id を引き、その配下のメディアを取得
	articles = page.query_selector_all(essential_selectors["article"])
	for article in articles:
		# 最初に見つかったステータスリンクを tweet_id 抽出に使用
		status_link = article.query_selector(essential_selectors["status_link"]) if article else None
		tweet_id = None
		if status_link:
			href = status_link.get_attribute("href") or ""
			tweet_id = extract_tweet_id_from_article_href(href)
		if not tweet_id:
			continue

		# ツイート作成者のIDを取得
		author_id = "unknown"
		
		# 方法1: ユーザー名リンクから取得
		user_link = article.query_selector('a[href^="/"][href$="/"]')
		if user_link:
			author_href = user_link.get_attribute("href") or ""
			if author_href.startswith("/") and author_href.endswith("/"):
				author_id = author_href.strip("/")
		
		# 方法2: @マーク付きのテキストから取得（フォールバック）
		if author_id == "unknown":
			user_name_element = article.query_selector('[data-testid="User-Name"]')
			if user_name_element:
				user_text = user_name_element.text_content() or ""
				# "@username" の形式を探す
				match = re.search(r'@(\w+)', user_text)
				if match:
					author_id = match.group(1)
		
		# 方法3: リンク内の@マーク付きテキストから取得（最後のフォールバック）
		if author_id == "unknown":
			at_elements = article.query_selector_all('a[href*="/"]')
			for elem in at_elements:
				text = elem.text_content() or ""
				if text.startswith("@"):
					author_id = text[1:]  # @を除く
					break

		# 画像を収集
		for img in article.query_selector_all('img[src*="pbs.twimg.com/media"]'):
			src = img.get_attribute("src")
			if not src:
				continue
			media.append((tweet_id, to_orig_image_url(src), False, author_id))

		# 動画プレイヤーを検出してツイートIDを記録
		video_player = article.query_selector('[data-testid="videoPlayer"]')
		if video_player:
			video_tweet_ids.add(tweet_id)
	return media


def download_media(grouped: Dict[str, List[Tuple[str, bool, str]]], out_dir: str) -> None:
	ensure_dir(out_dir)

	# 統計用
	total_media = sum(len(media_list) for media_list in grouped.values())
	successful_downloads = 0
	failed_downloads = 0
	failed_details = []

	# 直列でも十分だが、HTTP/2 + keep-alive である程度高速
	with httpx.Client(follow_redirects=True, timeout=30.0, headers={
		"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X)"
	}) as client:
		for tweet_id, media_list in tqdm(grouped.items(), desc="tweets"):
			tweet_dir = f"{out_dir}/{sanitize_filename(tweet_id)}"
			ensure_dir(tweet_dir)
			for idx, (url, is_video, author_id) in enumerate(media_list, start=1):
				filename = derive_filename_from_url(url, idx, is_video)
				# author_idをファイル名に含める
				if author_id != "unknown":
					name, ext = os.path.splitext(filename)
					filename = f"{name}_{author_id}{ext}"
				path = f"{tweet_dir}/{filename}"
				try:
					r = client.get(url)
					r.raise_for_status()
					with open(path, "wb") as f:
						f.write(r.content)
					successful_downloads += 1
				except Exception as e:
					failed_downloads += 1
					media_type = "動画" if is_video else "画像"
					failed_details.append({
						"tweet_id": tweet_id,
						"author_id": author_id,
						"media_type": media_type,
						"url": url,
						"filename": filename,
						"error": str(e)
					})
					print(f"❌ ダウンロード失敗 [{media_type}] tweet_id={tweet_id}, author={author_id}, filename={filename}")
					print(f"   URL: {url}")
					print(f"   エラー: {e}")

	# 最終統計を表示
	print(f"\n📊 ダウンロード結果:")
	print(f"   成功: {successful_downloads}/{total_media}")
	print(f"   失敗: {failed_downloads}/{total_media}")
	
	if failed_details:
		print(f"\n❌ 失敗したメディア詳細:")
		for detail in failed_details:
			print(f"   tweet_id={detail['tweet_id']} author={detail['author_id']} [{detail['media_type']}] {detail['filename']}")
			print(f"   URL: {detail['url']}")
			print(f"   エラー: {detail['error']}")
			print()


def main() -> None:
	parser = argparse.ArgumentParser(description="Scrape X bookmarks media (images and videos) without API")
	parser.add_argument("--storage", default="storage_state.json", help="Path to storage state json")
	parser.add_argument("--out", default="downloads", help="Output directory")
	parser.add_argument("--headless", default="true", choices=["true", "false"], help="Run headless or not")
	parser.add_argument("--max-scrolls", type=int, default=200, help="Max scroll iterations")
	parser.add_argument("--scroll-wait-ms", type=int, default=1200, help="Wait ms after each scroll")
	args = parser.parse_args()

	headless = args.headless.lower() == "true"

	# ネットワークリクエストから動画URLをキャプチャ
	video_urls_captured: Set[str] = set()
	
	def capture_video_urls(response):
		"""ネットワークレスポンスから動画URLをキャプチャ"""
		url = response.url
		# 動画ファイルのURLをキャプチャ
		if "video.twimg.com" in url and (".mp4" in url or ".mov" in url or ".webm" in url):
			video_urls_captured.add(url)
	
	with sync_playwright() as p:
		browser = p.chromium.launch(headless=headless)
		context = browser.new_context(storage_state=args.storage)
		page = context.new_page()
		
		# ネットワークレスポンスを監視
		page.on("response", capture_video_urls)
		
		page.set_default_timeout(15000)
		try:
			page.goto("https://x.com/i/bookmarks", wait_until="domcontentloaded")
		except PlaywrightTimeout:
			# DOM が遅い場合もあるので継続
			pass

		# 最初の描画待ち（タイムラインが空の場合はそのまま続行）
		try:
			page.wait_for_selector(essential_selectors["article"], timeout=15000)
		except PlaywrightTimeout:
			pass

		seen: Set[str] = set()  # tweet_id|url の複合キー
		grouped: Dict[str, List[Tuple[str, bool, str]]] = defaultdict(list)
		video_tweet_ids: Set[str] = set()  # 動画プレイヤーがあるツイートのID

		# 初回収集
		for tweet_id, url, is_video, author_id in collect_media_from_view(page, video_tweet_ids):
			key = f"{tweet_id}|{url}"
			if key in seen:
				continue
			seen.add(key)
			grouped[tweet_id].append((url, is_video, author_id))

		# スクロールしながら収集
		for _ in tqdm(range(args.max_scrolls), desc="scroll"):
			# より小さなスクロール幅で確実にツイートを取得
			page.evaluate("window.scrollBy(0, window.innerHeight * 0.5)")
			time.sleep(args.scroll_wait_ms / 1000.0)
			
			# 新しいコンテンツの読み込みを待つ
			time.sleep(0.5)
			
			for tweet_id, url, is_video, author_id in collect_media_from_view(page, video_tweet_ids):
				key = f"{tweet_id}|{url}"
				if key in seen:
					continue
				seen.add(key)
				grouped[tweet_id].append((url, is_video, author_id))

		# キャプチャした動画URLを動画プレイヤーがあるツイートに追加
		if video_urls_captured and video_tweet_ids:
			# 動画プレイヤーがあるツイートに対してのみ動画URLを追加
			video_url_list = list(video_urls_captured)
			for idx, tweet_id in enumerate(video_tweet_ids):
				# このツイートに動画URLを追加
				if idx < len(video_url_list):
					video_url = video_url_list[idx]
					key = f"{tweet_id}|{video_url}"
					if key not in seen:
						# ツイートがgroupedにない場合は作成
						if tweet_id not in grouped:
							grouped[tweet_id] = []
						grouped[tweet_id].append((video_url, True, "unknown"))
						seen.add(key)
		
		# ダウンロード
		download_media(grouped, args.out)
		browser.close()


if __name__ == "__main__":
	main()
