"""Cookie-Editor 等でエクスポートした JSON を Playwright の storage_state に変換する."""

import argparse
import json
import sys
from typing import Any

AUTH_COOKIE_NAMES = frozenset({"auth_token", "ct0"})

SAMESITE_MAP = {
	"no_restriction": "None",
	"none": "None",
	"lax": "Lax",
	"strict": "Strict",
	"unspecified": "Lax",
}


def is_x_cookie(domain: str) -> bool:
	d = domain.lstrip(".")
	return d in ("x.com", "twitter.com") or d.endswith(".x.com") or d.endswith(".twitter.com")


def normalize_same_site(raw: Any) -> str:
	if raw is None:
		return "Lax"
	key = str(raw).lower().replace("-", "_")
	return SAMESITE_MAP.get(key, "Lax")


def to_playwright_cookie(raw: dict[str, Any]) -> dict[str, Any] | None:
	name = raw.get("name")
	value = raw.get("value")
	domain = raw.get("domain")
	if not name or value is None or not domain:
		return None
	if not is_x_cookie(str(domain)):
		return None

	expires = raw.get("expires", raw.get("expirationDate", -1))
	if expires in (None, "", 0):
		expires = -1
	try:
		expires = float(expires)
	except (TypeError, ValueError):
		expires = -1
	if raw.get("session") is True:
		expires = -1

	cookie: dict[str, Any] = {
		"name": str(name),
		"value": str(value),
		"domain": str(domain),
		"path": raw.get("path") or "/",
		"expires": expires,
		"httpOnly": bool(raw.get("httpOnly", False)),
		"secure": bool(raw.get("secure", True)),
		"sameSite": normalize_same_site(raw.get("sameSite")),
	}
	return cookie


def load_export(path: str) -> list[dict[str, Any]]:
	with open(path, encoding="utf-8") as f:
		data = json.load(f)

	if isinstance(data, list):
		return data
	if isinstance(data, dict):
		if "cookies" in data and isinstance(data["cookies"], list):
			return data["cookies"]
		if "data" in data and isinstance(data["data"], list):
			return data["data"]
	raise ValueError("未対応の JSON 形式です（配列、または cookies キーを含むオブジェクトを想定）")


def build_storage_state(export_path: str) -> dict[str, Any]:
	rows = load_export(export_path)
	seen: set[tuple[str, str, str]] = set()
	cookies: list[dict[str, Any]] = []
	for row in rows:
		if not isinstance(row, dict):
			continue
		c = to_playwright_cookie(row)
		if not c:
			continue
		key = (c["name"], c["domain"], c["path"])
		if key in seen:
			continue
		seen.add(key)
		cookies.append(c)

	names = {c["name"] for c in cookies}
	if not AUTH_COOKIE_NAMES.issubset(names):
		missing = ", ".join(sorted(AUTH_COOKIE_NAMES - names))
		print(f"エラー: エクスポートに X のログイン用クッキーがありません: {missing}")
		print("       普段の Chrome で x.com にログインした状態で、x.com のクッキーをエクスポートしてください。")
		sys.exit(1)

	return {"cookies": cookies, "origins": []}


def main() -> None:
	parser = argparse.ArgumentParser(
		description="Chrome 拡張でエクスポートしたクッキーから storage_state.json を作成",
	)
	parser.add_argument(
		"export",
		help="Cookie-Editor の Export JSON（例: x_cookies.json）",
	)
	parser.add_argument("--storage", default="storage_state.json", help="出力先")
	args = parser.parse_args()

	state = build_storage_state(args.export)
	with open(args.storage, "w", encoding="utf-8") as f:
		json.dump(state, f, ensure_ascii=False, indent=2)

	print(f"保存しました: {args.storage}（クッキー {len(state['cookies'])} 件）")
	print("確認: mise run scrape-test")


if __name__ == "__main__":
	main()