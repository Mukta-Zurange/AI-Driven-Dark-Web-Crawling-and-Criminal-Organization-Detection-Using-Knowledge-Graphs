"""
crawler/tor_crawler.py — BFS Dark Web Crawler over Tor SOCKS5 Proxy
====================================================================

Implements a Breadth-First Search (BFS) crawler that:
    1. Starts from seed URLs (dark web search engines)
    2. Fetches pages through Tor's SOCKS5 proxy (port 9050)
    3. Extracts .onion links from each page
    4. Adds discovered links to the BFS queue
    5. Stores raw HTML in MongoDB via MongoHandler
    6. Respects crawl depth limit, page limit, and rate limiting

Key Design Decisions:
    - BFS (not DFS) ensures we explore broadly before going deep
    - Static HTML only — no JavaScript rendering (dark web rarely needs it)
    - socks5h:// protocol ensures DNS resolution goes through Tor
    - Crawl delay between requests to avoid overloading Tor circuits
    - Graceful handling of Tor circuit failures and timeouts

Modes:
    - LIVE mode (USE_TOR=True): Crawls real .onion sites through Tor
    - SIMULATION mode (USE_TOR=False): Uses sample data for testing

Usage:
    from crawler.tor_crawler import TorCrawler
    crawler = TorCrawler()
    results = crawler.crawl()  # Returns list of crawled page dicts
"""

import sys
import os
import re
import time
from collections import deque
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone
from typing import Generator

import requests
from bs4 import BeautifulSoup

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    USE_TOR, TOR_PROXIES, TOR_HEADERS,
    MAX_CRAWL_DEPTH, MAX_PAGES, REQUEST_TIMEOUT,
    CRAWL_DELAY, MAX_RETRIES, RETRY_DELAY,
    MAX_PAGE_SIZE, SEED_URLS, SKIP_EXTENSIONS,
    setup_logging
)
from database.mongo_handler import MongoHandler

logger = setup_logging("crawler")


class TorCrawler:
    """
    BFS crawler for .onion dark web sites operating through Tor's SOCKS5 proxy.

    The crawler maintains a BFS queue of URLs to visit, tracks visited URLs
    to avoid duplicates, and stores results in MongoDB.

    Attributes:
        db: MongoHandler instance for database operations
        session: requests.Session configured with Tor proxy
        visited: Set of already-crawled URLs
        queue: BFS deque of (url, depth) tuples
        stats: Dictionary tracking crawl statistics
    """

    def __init__(self, db: MongoHandler = None,
                 seed_urls: list[str] = None,
                 max_depth: int = None,
                 max_pages: int = None):
        """
        Initialize the Tor crawler.

        Args:
            db: MongoHandler instance (creates one if not provided)
            seed_urls: Starting URLs (default: from config.py)
            max_depth: Maximum BFS depth (default: from config.py)
            max_pages: Maximum pages to crawl (default: from config.py)
        """
        self.db = db or MongoHandler()
        self.seed_urls = seed_urls or SEED_URLS
        self.max_depth = max_depth or MAX_CRAWL_DEPTH
        self.max_pages = max_pages or MAX_PAGES

        # BFS data structures
        self.visited: set[str] = set()
        self.queue: deque[tuple[str, int]] = deque()  # (url, depth)

        # HTTP session with Tor proxy
        self.session = requests.Session()
        if USE_TOR:
            self.session.proxies = TOR_PROXIES
            logger.info("Tor proxy configured: SOCKS5 on 127.0.0.1:9050")
        else:
            logger.info("Running WITHOUT Tor (simulation mode)")
        self.session.headers.update(TOR_HEADERS)

        # Crawl statistics
        self.stats = {
            "pages_crawled": 0,
            "pages_failed": 0,
            "links_discovered": 0,
            "start_time": None,
            "end_time": None,
        }

    def _normalize_url(self, url: str) -> str:
        """
        Normalize a URL for deduplication.

        Strips trailing slashes, fragments, and lowercases the domain.

        Args:
            url: Raw URL string

        Returns:
            Normalized URL string
        """
        parsed = urlparse(url)
        # Lowercase the domain
        netloc = parsed.netloc.lower()
        # Remove fragment
        path = parsed.path.rstrip("/") or "/"
        # Reconstruct
        return f"{parsed.scheme}://{netloc}{path}"

    def _extract_domain(self, url: str) -> str:
        """
        Extract the base .onion domain from a URL.

        Args:
            url: Full URL (e.g., http://abc123.onion/page/subpage)

        Returns:
            Domain string (e.g., abc123.onion)
        """
        parsed = urlparse(url)
        return parsed.netloc.lower()

    def _is_valid_onion_url(self, url: str) -> bool:
        """
        Check if a URL is a valid .onion URL worth crawling.

        Validates:
            - Has http/https scheme
            - Domain ends with .onion
            - Not a file we want to skip (images, PDFs, etc.)
            - Not already visited

        Args:
            url: URL to validate

        Returns:
            True if URL should be crawled
        """
        try:
            parsed = urlparse(url)

            # Must have a scheme
            if parsed.scheme not in ("http", "https"):
                return False

            # Must be .onion
            if not parsed.netloc.lower().endswith(".onion"):
                return False

            # Skip unwanted file types
            path_lower = parsed.path.lower()
            if any(path_lower.endswith(ext) for ext in SKIP_EXTENSIONS):
                return False

            # Skip if already visited
            normalized = self._normalize_url(url)
            if normalized in self.visited:
                return False

            return True

        except Exception:
            return False

    def _extract_onion_links(self, html: str, base_url: str) -> list[str]:
        """
        Extract all .onion links from an HTML page.

        Finds links in:
            - <a href="..."> tags
            - Plain text URLs matching .onion pattern

        Args:
            html: Raw HTML content
            base_url: Base URL for resolving relative links

        Returns:
            List of discovered .onion URLs
        """
        links = set()

        try:
            soup = BeautifulSoup(html, "html.parser")

            # Extract from <a> tags
            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"].strip()
                # Resolve relative URLs
                full_url = urljoin(base_url, href)
                if self._is_valid_onion_url(full_url):
                    links.add(self._normalize_url(full_url))

            # Also search for .onion URLs in plain text
            onion_pattern = re.compile(
                r"https?://[a-z2-7]{16,56}\.onion[/\w\-\.~:/?#\[\]@!$&\'()*+,;=%]*",
                re.IGNORECASE,
            )
            for match in onion_pattern.finditer(html):
                url = match.group(0)
                if self._is_valid_onion_url(url):
                    links.add(self._normalize_url(url))

        except Exception as e:
            logger.warning(f"Link extraction error on {base_url}: {e}")

        return list(links)

    def _fetch_page(self, url: str) -> tuple[str | None, int]:
        """
        Fetch a single page through Tor with retry logic.

        Args:
            url: URL to fetch

        Returns:
            Tuple of (html_content, status_code)
            Returns (None, 0) on failure
        """
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self.session.get(
                    url,
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=True,
                    verify=False,  # .onion sites often lack valid certs
                )

                # Check response size
                if len(response.content) > MAX_PAGE_SIZE:
                    logger.warning(
                        f"Page too large ({len(response.content)} bytes): {url}"
                    )
                    return None, response.status_code

                # Decode content
                response.encoding = response.apparent_encoding or "utf-8"
                return response.text, response.status_code

            except requests.exceptions.Timeout:
                logger.warning(
                    f"Timeout on {url} (attempt {attempt}/{MAX_RETRIES})"
                )
            except requests.exceptions.ConnectionError as e:
                logger.warning(
                    f"Connection error on {url} (attempt {attempt}): {e}"
                )
            except requests.exceptions.RequestException as e:
                logger.error(f"Request failed for {url}: {e}")
                return None, 0

            # Wait before retry
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)

        logger.error(f"All {MAX_RETRIES} attempts failed for {url}")
        return None, 0

    def crawl(self) -> list[dict]:
        """
        Execute the BFS crawl starting from seed URLs.

        This is the main crawl method. It:
            1. Initializes the BFS queue with seed URLs (depth=0)
            2. Pops URLs from the front of the queue (FIFO = BFS)
            3. Fetches each page through Tor
            4. Extracts .onion links and adds them to the queue
            5. Stores results in MongoDB
            6. Stops when max_pages or max_depth is reached

        Returns:
            List of dicts with crawl results for each page
        """
        logger.info("=" * 60)
        logger.info("STARTING BFS CRAWL")
        logger.info(f"  Seed URLs: {len(self.seed_urls)}")
        logger.info(f"  Max Depth: {self.max_depth}")
        logger.info(f"  Max Pages: {self.max_pages}")
        logger.info(f"  Tor Enabled: {USE_TOR}")
        logger.info("=" * 60)

        self.stats["start_time"] = datetime.now(timezone.utc)
        results = []

        # Initialize BFS queue with seed URLs
        for seed in self.seed_urls:
            normalized = self._normalize_url(seed)
            if normalized not in self.visited:
                self.queue.append((normalized, 0))

        # BFS loop
        while self.queue and self.stats["pages_crawled"] < self.max_pages:
            url, depth = self.queue.popleft()

            # Skip if already visited
            if url in self.visited:
                continue

            # Skip if beyond max depth
            if depth > self.max_depth:
                continue

            # Mark as visited
            self.visited.add(url)

            logger.info(
                f"[{self.stats['pages_crawled'] + 1}/{self.max_pages}] "
                f"Depth={depth} Crawling: {url[:70]}..."
            )

            # Fetch the page
            html, status_code = self._fetch_page(url)

            if html is None:
                self.stats["pages_failed"] += 1
                continue

            # Extract domain
            domain = self._extract_domain(url)

            # Extract .onion links for BFS expansion
            discovered_links = self._extract_onion_links(html, url)
            self.stats["links_discovered"] += len(discovered_links)

            # Add discovered links to BFS queue (at depth + 1)
            for link in discovered_links:
                if link not in self.visited and depth + 1 <= self.max_depth:
                    self.queue.append((link, depth + 1))

            # Store in database
            self.db.store_page(
                url=url,
                html=html,
                domain=domain,
                depth=depth,
                links_found=discovered_links,
                status_code=status_code,
            )

            # Build result dict
            result = {
                "url": url,
                "domain": domain,
                "depth": depth,
                "status_code": status_code,
                "page_size": len(html),
                "links_found": len(discovered_links),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            results.append(result)
            self.stats["pages_crawled"] += 1

            # Rate limiting — be polite, don't overload Tor
            time.sleep(CRAWL_DELAY)

        # Crawl complete
        self.stats["end_time"] = datetime.now(timezone.utc)
        duration = (
            self.stats["end_time"] - self.stats["start_time"]
        ).total_seconds()

        logger.info("=" * 60)
        logger.info("CRAWL COMPLETE")
        logger.info(f"  Pages Crawled:    {self.stats['pages_crawled']}")
        logger.info(f"  Pages Failed:     {self.stats['pages_failed']}")
        logger.info(f"  Links Discovered: {self.stats['links_discovered']}")
        logger.info(f"  Duration:         {duration:.1f}s")
        logger.info(f"  Queue Remaining:  {len(self.queue)}")
        logger.info("=" * 60)

        return results

    def crawl_single(self, url: str) -> dict | None:
        """
        Crawl a single URL (not BFS, just one page).
        Useful for re-crawling specific pages or agentic verification.

        Args:
            url: URL to crawl

        Returns:
            Dict with page data, or None on failure
        """
        html, status_code = self._fetch_page(url)
        if html is None:
            return None

        domain = self._extract_domain(url)
        self.db.store_page(url=url, html=html, domain=domain,
                           depth=0, status_code=status_code)

        return {
            "url": url,
            "domain": domain,
            "html": html,
            "status_code": status_code,
            "page_size": len(html),
        }

    def test_tor_connection(self) -> bool:
        """
        Test if Tor proxy is working by checking torproject.org.

        Returns:
            True if connection is routed through Tor
        """
        if not USE_TOR:
            logger.info("Tor is disabled (USE_TOR=False)")
            return False

        try:
            response = self.session.get(
                "https://check.torproject.org/api/ip",
                timeout=30,
            )
            data = response.json()
            is_tor = data.get("IsTor", False)
            ip = data.get("IP", "unknown")

            if is_tor:
                logger.info(f"Tor connection verified! Exit IP: {ip}")
            else:
                logger.error(f"NOT routing through Tor! IP: {ip}")

            return is_tor

        except Exception as e:
            logger.error(f"Tor connection test failed: {e}")
            return False

    def get_stats(self) -> dict:
        """Get current crawl statistics."""
        return {
            **self.stats,
            "visited_count": len(self.visited),
            "queue_size": len(self.queue),
        }


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing TorCrawler...")
    crawler = TorCrawler()

    # Test Tor connection
    if USE_TOR:
        connected = crawler.test_tor_connection()
        print(f"  Tor connected: {connected}")
    else:
        print("  Tor disabled — simulation mode")

    # Test URL validation
    test_urls = [
        "http://abc123def456.onion/",
        "http://abc123def456.onion/page.html",
        "http://abc123def456.onion/image.jpg",  # Should be skipped
        "https://google.com/",                   # Not .onion
        "ftp://abc123.onion/",                   # Wrong scheme
    ]
    for url in test_urls:
        valid = crawler._is_valid_onion_url(url)
        print(f"  {url[:50]:50s} valid={valid}")

    print("  TorCrawler OK!")
