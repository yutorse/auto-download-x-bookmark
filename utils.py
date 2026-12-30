import os
import re
import shutil
import subprocess
import sys
from typing import List, Optional


def ensure_dir(path: str) -> None:
	os.makedirs(path, exist_ok=True)


def sanitize_filename(name: str) -> str:
	# ざっくりファイル名に使えない文字を置換
	return re.sub(r"[\\/:*?\"<>|]+", "_", name)


def derive_filename_from_url(url: str, index: int, is_video: bool = False) -> str:
	# 例: https://pbs.twimg.com/media/AbcdEFG?format=jpg&name=orig
	# -> basename: AbcdEFG, ext: jpg
	base = url.split("/")[-1]
	if "?" in base:
		base, query = base.split("?", 1)
		params = dict(param.split("=", 1) for param in query.split("&") if "=" in param)
		ext = params.get("format")
	else:
		ext = None
	if not ext:
		# 末尾の拡張子らしきものがあれば使う
		m = re.search(r"\.(jpg|jpeg|png|webp|mp4|mov)$", base, re.IGNORECASE)
		ext = m.group(1) if m else ("mp4" if is_video else "jpg")
	ext = ext.lower()
	prefix = "vid" if is_video else "img"
	return f"{prefix}_{index:02d}.{ext}"


def to_orig_image_url(url: str) -> str:
	# name=orig に置換（なければ付与）、format はそのまま
	if "pbs.twimg.com/media" not in url:
		return url
	if "?" in url:
		path, query = url.split("?", 1)
		params = dict(param.split("=", 1) for param in query.split("&") if "=" in param)
		params["name"] = "orig"
		q = "&".join([f"{k}={v}" for k, v in params.items()])
		return f"{path}?{q}"
	return f"{url}?name=orig"


TWITTER_VIDEO_ORIGIN = "https://video.twimg.com"


def pick_best_video_m3u8(urls: List[str]) -> Optional[str]:
	"""最高解像度の映像プレイリスト（/pl/avc1/）を選ぶ。"""
	candidates = [u for u in dict.fromkeys(urls) if ".m3u8" in u and "/pl/avc1/" in u]
	if not candidates:
		return None

	def resolution_score(url: str) -> int:
		m = re.search(r"/avc1/(\d+)x(\d+)/", url)
		if m:
			return int(m.group(1)) * int(m.group(2))
		return 0

	return max(candidates, key=resolution_score)


def absolutize_twitter_video_url(playlist_url: str, ref: str) -> str:
	ref = ref.strip()
	if ref.startswith("http"):
		return ref
	if ref.startswith("/"):
		return f"{TWITTER_VIDEO_ORIGIN}{ref}"
	base = playlist_url.rsplit("/", 1)[0]
	return f"{base}/{ref}"


def download_twitter_video_playlist(client, playlist_url: str, path: str) -> None:
	"""HLS プレイリスト（映像トラック）から init + 全 .m4s を連結して保存。"""
	response = client.get(playlist_url)
	response.raise_for_status()
	init_rel: Optional[str] = None
	segments: List[str] = []
	for line in response.text.splitlines():
		line = line.strip()
		if line.startswith("#EXT-X-MAP"):
			match = re.search(r'URI="([^"]+)"', line)
			if match:
				init_rel = match.group(1)
		elif line and not line.startswith("#"):
			segments.append(line)
	if not init_rel or not segments:
		raise ValueError("プレイリストに映像セグメントがありません")

	init_url = absolutize_twitter_video_url(playlist_url, init_rel)
	with open(path, "wb") as out:
		init_resp = client.get(init_url)
		init_resp.raise_for_status()
		out.write(init_resp.content)
		for seg in segments:
			seg_url = absolutize_twitter_video_url(playlist_url, seg)
			seg_resp = client.get(seg_url)
			seg_resp.raise_for_status()
			out.write(seg_resp.content)

	remux_mp4_for_players(path)


def remux_mp4_for_players(path: str) -> None:
	"""fMP4 の連結ファイルをプレイヤー向けに remux（ffmpeg がある場合）。"""
	ffmpeg = shutil.which("ffmpeg")
	if not ffmpeg:
		print(
			"注意: ffmpeg が無いため動画は QuickTime 等で再生できない場合があります。"
			" mise install で ffmpeg を入れてください。",
			file=sys.stderr,
		)
		return
	tmp = f"{path}.remux.mp4"
	result = subprocess.run(
		[ffmpeg, "-y", "-i", path, "-c", "copy", "-movflags", "+faststart", tmp],
		capture_output=True,
		text=True,
	)
	if result.returncode != 0:
		print(f"ffmpeg remux に失敗しました: {result.stderr[-500:]}", file=sys.stderr)
		if os.path.exists(tmp):
			os.remove(tmp)
		return
	os.replace(tmp, path)


def extract_tweet_id_from_article_href(href: str) -> Optional[str]:
	# 例: https://x.com/username/status/1234567890123456789
	m = re.search(r"/status/(\d+)", href)
	return m.group(1) if m else None
