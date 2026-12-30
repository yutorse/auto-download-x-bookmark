import argparse
import os
import re
import sys
import time
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

import httpx
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from tqdm import tqdm

from utils import (
	ensure_dir,
	sanitize_filename,
	derive_filename_from_url,
	to_orig_image_url,
	extract_tweet_id_from_article_href,
	pick_best_video_m3u8,
	download_twitter_video_playlist,
)


ArticleMedia = Tuple[str, str, bool, str]  # (tweet_id, media_url, is_video, author_id)


essential_selectors = {
	"article": "article",
	"image": 'article img[src*="pbs.twimg.com/media"]',
	"status_link": 'a[href*="/status/"]',
}


def article_has_video(article) -> bool:
	if article.query_selector("video"):
		return True
	if article.query_selector('[data-testid="videoPlayer"]'):
		return True
	return article.query_selector('img[src*="amplify_video_thumb"]') is not None


def open_bookmarks(page) -> None:
	page.goto("https://x.com/i/bookmarks", wait_until="domcontentloaded")
	page.wait_for_timeout(3000)
	if "/bookmarks" not in page.url:
		print(f"注意: ブックマークではなく {page.url} を表示しています。", file=sys.stderr)


def capture_video_from_article(video_page, article, wait_ms: int) -> Optional[str]:
	"""一覧では再生済みだと URL を取り逃すため、投稿ページで MP4 を取得する。"""
	status_link = article.query_selector(essential_selectors["status_link"])
	if not status_link:
		return None
	href = status_link.get_attribute("href") or ""
	if "/status/" not in href:
		return None
	status_url = href if href.startswith("http") else f"https://x.com{href}"

	captured: List[str] = []

	def on_response(response) -> None:
		if "video.twimg.com" in response.url:
			captured.append(response.url)

	video_page.on("response", on_response)
	try:
		video_page.goto(status_url, wait_until="domcontentloaded", timeout=60000)
		video_page.wait_for_timeout(wait_ms)
		return pick_best_video_m3u8(captured)
	except Exception:
		return None
	finally:
		video_page.remove_listener("response", on_response)


def collect_media_from_view(
	page,
	video_page,
	capture_videos: bool,
	video_wait_ms: int,
	resolved_video_tweets: Set[str],
) -> List[ArticleMedia]:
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

		if article_has_video(article) and capture_videos and tweet_id not in resolved_video_tweets:
			video_url = capture_video_from_article(video_page, article, video_wait_ms)
			if video_url:
				resolved_video_tweets.add(tweet_id)
				media.append((tweet_id, video_url, True, author_id))
	return media


def download_media(grouped: Dict[str, List[Tuple[str, bool, str]]], out_dir: str) -> None:
	ensure_dir(out_dir)

	# 統計用
	total_media = sum(len(media_list) for media_list in grouped.values())
	successful_downloads = 0
	failed_downloads = 0
	failed_details = []

	# 直列でも十分だが、HTTP/2 + keep-alive である程度高速
	with httpx.Client(follow_redirects=True, timeout=120.0, headers={
		"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X)",
		"Referer": "https://x.com/",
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
					if is_video and ".m3u8" in url:
						download_twitter_video_playlist(client, url, path)
					else:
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
	parser.add_argument(
		"--headless",
		default="false",
		choices=["true", "false"],
		help="Run headless or not (X は headless を拒否することが多いので false 推奨)",
	)
	parser.add_argument("--max-scrolls", type=int, default=200, help="Max scroll iterations")
	parser.add_argument("--scroll-wait-ms", type=int, default=1200, help="Wait ms after each scroll")
	parser.add_argument(
		"--capture-videos",
		default="true",
		choices=["true", "false"],
		help="動画ツイートで再生を試みて MP4 を保存（時間がかかります）",
	)
	parser.add_argument("--video-wait-ms", type=int, default=8000, help="動画が画面内に入ったあと MP4 URL を待つ時間")
	args = parser.parse_args()

	headless = args.headless.lower() == "true"
	capture_videos = args.capture_videos.lower() == "true"

	if headless:
		print("注意: headless モードでは X がアクセスを拒否することがあります。", file=sys.stderr)
		print("      ERR_HTTP_RESPONSE_CODE_FAILURE のときは --headless false を試してください。", file=sys.stderr)

	with sync_playwright() as p:
		browser = p.chromium.launch(
			headless=headless,
			channel="chrome",
			ignore_default_args=["--enable-automation"],
		)
		context = browser.new_context(storage_state=args.storage, locale="ja-JP")
		page = context.new_page()
		video_page = context.new_page()
		page.set_default_timeout(15000)
		video_page.set_default_timeout(60000)
		try:
			open_bookmarks(page)
		except PlaywrightTimeout:
			pass
		except Exception as e:
			if "ERR_HTTP_RESPONSE_CODE_FAILURE" in str(e):
				sys.exit(
					"ブックマークを開けませんでした（X が headless を拒否している可能性があります）。\n"
					"  --headless false で再実行してください。"
				)

		# 最初の描画待ち（タイムラインが空の場合はそのまま続行）
		try:
			page.wait_for_selector(essential_selectors["article"], timeout=15000)
		except PlaywrightTimeout:
			pass

		seen: Set[str] = set()  # tweet_id|url の複合キー
		grouped: Dict[str, List[Tuple[str, bool, str]]] = defaultdict(list)
		resolved_video_tweets: Set[str] = set()

		def ingest(media_items: List[ArticleMedia]) -> None:
			for tweet_id, url, is_video, author_id in media_items:
				key = f"{tweet_id}|{url}"
				if key in seen:
					continue
				seen.add(key)
				grouped[tweet_id].append((url, is_video, author_id))

		ingest(
			collect_media_from_view(
				page, video_page, capture_videos, args.video_wait_ms, resolved_video_tweets
			)
		)

		for _ in tqdm(range(args.max_scrolls), desc="scroll"):
			page.evaluate(
				"""() => {
				  const article = document.querySelector('article');
				  const fallback = window.innerHeight * 0.28;
				  const step = article
				    ? Math.min(article.offsetHeight * 0.75, window.innerHeight * 0.35)
				    : fallback;
				  window.scrollBy(0, Math.max(step, 180));
				}"""
			)
			time.sleep(args.scroll_wait_ms / 1000.0)
			time.sleep(0.5)
			ingest(
				collect_media_from_view(
					page, video_page, capture_videos, args.video_wait_ms, resolved_video_tweets
				)
			)

		# ダウンロード
		download_media(grouped, args.out)
		video_page.close()
		browser.close()


if __name__ == "__main__":
	main()
