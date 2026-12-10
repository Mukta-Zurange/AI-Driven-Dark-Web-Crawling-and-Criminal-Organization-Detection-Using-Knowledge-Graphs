from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
from bs4 import BeautifulSoup
from urllib.parse import urljoin,urlparse, unquote
from collections import deque
from pathlib import Path
import json
import re
import time
from pathlib import Path
from database import save_pages


BASE_DIR=Path(__file__).resolve().parent
SEED_FILE=BASE_DIR / "seed.txt"
OUTPUT_FILE=BASE_DIR / "crawl_results.json"
MAX_PAGES=1000
DELAY=2
PAGE_WAIT_MS=2000

TOR_PROXY="socks5://127.0.0.1:9150"

def load_seeds():
	if not SEED_FILE.is_file():
		raise FileNotFoundError(
			f"Seed file not found: {SEED_FILE}"
		)

	seeds=[]

	with SEED_FILE.open(
		"r", encoding="utf-8-sig"
	) as file:
		for line in file:
			url =line.strip().strip('"').strip("'")

			if not url or url.startswith("#"):
				continue

			parsed = urlparse(url)

			if parsed.scheme in ("http", "https") and parsed.hostname:
				seeds.append(url)
	seed=list(dict.fromkeys(seeds))

	if not seeds:
		raise ValueError("No valid URLs found in seed.txt")

	domains={
		urlparse(url).hostname.lower()
		for url in seeds
		if urlparse(url).hostname
	}

	return seeds, domains

def normalize_url(url, allowed_domains):

	try:
		parsed=urlparse(url)

		if parsed.scheme not in ["http", "https"]:
			return None

		if not parsed.hostname:
			return None

		if parsed.hostname.lower() not in allowed_domains:
			return None

		return parsed._replace(fragment="").geturl()

	except (ValueError, TypeError):
		return None


def extract_identifiers(text, html=""):

	content = unquote(text+"\n"+html)

	emails=re.findall(
		r"(?i)\b[A-Za-z0-9._%+-]+@[a-z0-9.-]+\.[A-Za-z]{2,}\b",
		content,
	)

	telegram_links=re.findall(
		r"(?i)(?:https?://)?(?:www\.)?t\.me/[A-Za-z0-9_]+",
		content,
		re.IGNORECASE,
	)

	telegram_usernames=re.findall(
		r"telegram\s+(?:username|user|contact|id)\s*[:=]\s*@?([a-z0-9_]{4,})",
		content,
		re.IGNORECASE,
	)

	telegram_links={
		item.rstrip(".,;:!?)\"]'")
		for item in telegram_links
	}

	telegram_links.update(
		"https://t.me/" + name
		for name in telegram_usernames
	)

	twitter_links=re.findall(
		r"(?:https?://)?(?:www\.)?(?:twitter\.com|x\.com)/[A-Za-z0-9_]{1,15}",
		content,
		re.IGNORECASE,
	)

	twitter_usernames=re.findall(
		r"twitter\s+username\s*:\s*@?([A-Za-z0-9_]{1,15})",
		content,
		re.IGNORECASE,
	)

	twitter_links={
		item.rstrip(".,;:!?)\"]'")
		for item in twitter_links
	}

	twitter_links.update(
		"https://x.com/" + name
		for name in twitter_usernames
	)

	phone_pattern=re.compile(
		r"(?<![A-Za-z0-9])"
		r"\+?[0-9][0-9\s().-]{6,22}[0-9]"
		r"(?![A-Za-z0-9])"
	)

	phone_numbers = set()

	for phone in phone_pattern.findall(content):
		digits=re.sub(r"\D", "", phone)

		if len(digits)<=15:
			phone_numbers.add(
				("+" if phone.strip().startswith("+") else "")
				+ digits
			)


	bitcoin_pattern=re.compile(
		r"(?<![A-Za-z0-9])"
		r"(?:"
		r"[13][a-km-zA-HJ-NP-Z1-9]{25,34}"
		r"|bc1[ac-hj-np-z02-9]{11,71}"
		r")"
		r"(?![A-Za-z0-9])",

	)

	bitcoin_wallets=bitcoin_pattern.findall(content)

	monero_alphabet=(
		"123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
		"abcdefghijklmnopqrstuvwxyz"
	)

	monero_pattern= re.compile(
		r"(?<![A-Za-z0-9])"
		r"(?:"
		r"4[" + monero_alphabet + r"]{94}"
		r"|4[" + monero_alphabet + r"]{105}"
		r"|8[" + monero_alphabet + r"]{94}"
		r")"
		r"(?![A-Za-z0-9])"
	)

	monero_wallets=monero_pattern.findall(content)

	return{
		"emails":sorted(set(emails)),
		"telegram":sorted(telegram_links),
		"twitter_x":sorted(twitter_links),
		"phone_numbers": sorted(phone_numbers),
		"bitcoin_wallets": sorted(set(bitcoin_wallets)),
		"monero_wallets":sorted(set(monero_wallets)),
	}

def main():

	seeds, allowed_domains=load_seeds()

	queue=deque(seeds)
	queued=set(seeds)
	visited=set()
	results=[]

	print("Seed URLs loaded:", len(seeds))
	print("Allowed domains:", len(allowed_domains))
	print("Maximum pages:", MAX_PAGES)

	with sync_playwright() as playwright:
		browser=playwright.firefox.launch(
			headless=True,
			proxy={"server": TOR_PROXY},
		)

		context=browser.new_context(
			ignore_https_errors=True
		)

		page = context.new_page()

		try:
			while queue and len(visited)<MAX_PAGES:
				current_url=queue.popleft()

				if current_url in visited:
					continue

				visited.add(current_url)

				print(
					f"\nBFS PAGE: {len(visited)}"
					f"\nCrawling: {current_url}"
				)

				try:
					response=page.goto(
						current_url,
						wait_until="domcontentloaded",
						timeout=60000,
					)

					status=response.status if response else None
					content_type=(
						response.headers.get("content-type", "")
						if response else ""
					)

					page.wait_for_timeout(PAGE_WAIT_MS)

					html=page.content()
					soup=BeautifulSoup(html, "html.parser")

					title=(
						soup.title.get_text(" ",strip=True)
						if soup.title else ""
					)

					text= soup.get_text(" ", strip=True)
					identifiers=extract_identifiers(text, html)

					internal_links=set()

					for tag in soup.find_all("a", href=True):
						absolute=urljoin(
							current_url, tag["href"]
						)

						normalized=normalize_url(
							absolute, allowed_domains
						)

						if normalized:
							internal_links.add(normalized)

					page_data={
						"url":current_url,
						"title":title,
						"status":status,
						"content_type":content_type,
						"identifiers":identifiers,
						"internal_links":sorted(internal_links),
					}

					results.append(page_data)

					print("Title:", title)
					print("Status:", status)
					print("Internal links:", len(internal_links))

					for key, label in [
						("emails", "Emails"),
						("telegram", "Telegram"),
						("twitter_x", "X/Twitter"),
						("phone_numbers", "Phone numbers"),
						("bitcoin_wallets", "Bitcoin wallets"),
						("monero_wallets", "Monero Wallets"),
					]:
						print(
							f"{label}:{len(identifiers[key])}"
						)
					for link in sorted(internal_links):
						if link not in visited and link not in queued:
							queue.append(link)
							queued.add(link)

				except PlaywrightTimeoutError:
					print("TIMEOUT:", current_url)

				except Exception as error:
					import traceback
					print("PAGE ERROR:", repr(error))
					traceback.print_exc()

				with OUTPUT_FILE.open(
					"w", encoding="utf-8"
				) as file:
					json.dump(
						results,
						file,
						indent=4,
						ensure_ascii=False,
					)
				time.sleep(DELAY)

		finally:
			browser.close()

		print("\nCrawling finished.")
		print("Pages with extracted results:", len(results))
		print("JSON saved to:", OUTPUT_FILE)

		print("\nSending crawl results to MongoDB...")

		try:
			save_pages(results)
		except Exception as error:
			print("DATABASE SAVE FAILED:", repr(error))
			print(
				"Your crawl_results.json is preserved."
				"You can retry with: python3 database.py"
			)

if __name__=="__main__":
	try:
		main()
	except Exception as error:
		print("CRAWLER FAILED:", repr(error))
