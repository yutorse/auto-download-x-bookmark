import os
import re
from typing import Optional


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


def extract_tweet_id_from_article_href(href: str) -> Optional[str]:
	# 例: https://x.com/username/status/1234567890123456789
	m = re.search(r"/status/(\d+)", href)
	return m.group(1) if m else None
