import argparse
from playwright.sync_api import sync_playwright


def main() -> None:
	parser = argparse.ArgumentParser(description="X login to save storage state")
	parser.add_argument("--storage", default="storage_state.json", help="Path to storage state json")
	parser.add_argument("--headless", default="false", choices=["true", "false"], help="Run headless or not")
	args = parser.parse_args()

	headless = args.headless.lower() == "true"

	with sync_playwright() as p:
		# 永続ユーザーデータを利用して、できるだけ実ブラウザに近い挙動にする
		context = p.chromium.launch_persistent_context(
			user_data_dir=".user-data",
			headless=headless,
			channel="chrome",
			locale="ja-JP",
			args=[
				"--lang=ja-JP,ja",
				"--disable-features=Translate",
				"--disable-blink-features=AutomationControlled",
			],
			user_agent=(
				"Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
				"(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
			),
		)
		page = context.new_page()
		# ログインページへ直接遷移（言語パラメータ付き）
		page.goto("https://x.com/login?lang=ja", wait_until="load")
		print("ブラウザが起動しました。X にログインしてブックマークを閲覧できる状態にしてください。")
		print("ログインが完了したら、ターミナルで Enter を押して保存します...")
		try:
			input()
		except EOFError:
			pass
		context.storage_state(path=args.storage)
		print(f"保存しました: {args.storage}")
		context.close()


if __name__ == "__main__":
	main()
