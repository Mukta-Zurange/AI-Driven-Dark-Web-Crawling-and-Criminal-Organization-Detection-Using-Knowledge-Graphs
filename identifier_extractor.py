"""
extractor/identifier_extractor.py — Dark Web Identifier Extraction
===================================================================

Extracts 7 types of identifiers from crawled dark web HTML pages:
    1. Email addresses (RFC 5322 compliant)
    2. Bitcoin addresses (Base58Check, P2SH, Bech32)
    3. Monero addresses (95-char base58)
    4. Telegram handles (@username and t.me/username)
    5. Twitter/X handles (@username)
    6. PGP public key blocks
    7. Tox IDs (76-character hex strings)

Why These Identifiers Matter:
    - Shared identifiers across dark web pages indicate that the SAME
      actor or organization operates on multiple domains
    - Cross-domain identifier links form the edges of our knowledge graph
    - These 7 types cover the most common communication and payment
      channels used on the dark web

Design Decisions:
    - All patterns are compiled once at import time (from config.py)
    - BeautifulSoup strips HTML tags before regex matching
    - Deduplication per page — each identifier stored once per URL
    - Bulk insert for performance on large crawl datasets

Usage:
    from extractor.identifier_extractor import IdentifierExtractor
    extractor = IdentifierExtractor()
    identifiers = extractor.extract_from_html(html, url, domain)
"""

import sys
import os
import re
from typing import Any

from bs4 import BeautifulSoup

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import IDENTIFIER_PATTERNS, setup_logging
from database.mongo_handler import MongoHandler

logger = setup_logging("extractor")


class IdentifierExtractor:
    """
    Extracts structured identifiers from dark web page HTML.

    Uses regex patterns from config.py to find emails, crypto addresses,
    social media handles, PGP keys, and Tox IDs. Each identifier is
    tagged with its type, the source URL, and the domain it was found on.

    Attributes:
        db: MongoHandler instance for storing extracted identifiers
        patterns: Dict of compiled regex patterns from config.py
        stats: Running counts of identifiers found by type
    """

    def __init__(self, db: MongoHandler = None):
        """
        Initialize the identifier extractor.

        Args:
            db: MongoHandler instance (creates one if not provided)
        """
        self.db = db or MongoHandler()
        self.patterns = IDENTIFIER_PATTERNS  # Pre-compiled in config.py
        self.stats: dict[str, int] = {id_type: 0 for id_type in self.patterns}
        self.stats["total_pages_processed"] = 0

    def _clean_html(self, html: str) -> str:
        """
        Strip HTML tags and normalize whitespace for text extraction.

        We extract identifiers from the visible text content, not from
        HTML attributes. This ensures we don't accidentally pick up
        email-like strings from CSS class names or JavaScript variables.

        However, we also check href attributes separately for links
        that contain identifiers (like mailto: or telegram links).

        Args:
            html: Raw HTML string

        Returns:
            Cleaned text with HTML tags removed
        """
        try:
            soup = BeautifulSoup(html, "html.parser")

            # Remove script and style elements entirely
            for element in soup(["script", "style", "noscript"]):
                element.decompose()

            # Get visible text
            text = soup.get_text(separator=" ")

            # Normalize whitespace
            text = re.sub(r"\s+", " ", text)

            return text

        except Exception as e:
            logger.warning(f"HTML cleaning error: {e}")
            return html

    def _extract_href_identifiers(self, html: str) -> list[dict]:
        """
        Extract identifiers from <a href="..."> attributes.

        Some identifiers only appear in links, not in visible text:
            - mailto:user@example.com
            - https://t.me/username
            - bitcoin:1A1zP1...

        Args:
            html: Raw HTML string

        Returns:
            List of identifier dicts found in href attributes
        """
        identifiers = []
        try:
            soup = BeautifulSoup(html, "html.parser")
            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"].strip()

                # mailto: links → email
                if href.lower().startswith("mailto:"):
                    email = href[7:].split("?")[0]  # Strip ?subject=...
                    if re.match(self.patterns["email"], email):
                        identifiers.append({
                            "type": "email",
                            "value": email.lower(),
                            "context": "mailto_link",
                        })

                # t.me links → telegram
                telegram_match = re.search(
                    r"(?:https?://)?t\.me/([a-zA-Z_]\w{3,30})", href
                )
                if telegram_match:
                    handle = telegram_match.group(1)
                    if handle.lower() not in ("joinchat", "addstickers",
                                               "share", "proxy", "socks"):
                        identifiers.append({
                            "type": "telegram",
                            "value": f"@{handle}",
                            "context": "tme_link",
                        })

                # bitcoin: URI → bitcoin address
                if href.lower().startswith("bitcoin:"):
                    addr = href[8:].split("?")[0]
                    if re.match(self.patterns["bitcoin"], addr):
                        identifiers.append({
                            "type": "bitcoin",
                            "value": addr,
                            "context": "bitcoin_uri",
                        })

        except Exception as e:
            logger.warning(f"Href extraction error: {e}")

        return identifiers

    def _validate_bitcoin(self, address: str) -> bool:
        """
        Additional validation for Bitcoin addresses beyond regex.

        Bitcoin addresses have specific length and character constraints:
            - Legacy (1...): 25-34 chars, Base58
            - P2SH (3...): 25-34 chars, Base58
            - Bech32 (bc1...): 42 or 62 chars

        Args:
            address: Potential Bitcoin address string

        Returns:
            True if address passes validation
        """
        if address.startswith("bc1"):
            return len(address) in (42, 62)
        elif address.startswith(("1", "3")):
            return 25 <= len(address) <= 34
        return False

    def _validate_monero(self, address: str) -> bool:
        """
        Additional validation for Monero addresses.

        Standard Monero addresses are exactly 95 characters starting with 4.
        Subaddresses start with 8.

        Args:
            address: Potential Monero address string

        Returns:
            True if address passes validation
        """
        if len(address) != 95:
            return False
        if not address.startswith(("4", "8")):
            return False
        # Check character set (Base58 alphabet)
        base58_chars = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")
        return all(c in base58_chars for c in address)

    def extract_from_text(self, text: str) -> list[dict]:
        """
        Extract all identifier types from a cleaned text string.

        Applies each regex pattern from config.py and validates matches.
        Results are deduplicated by (type, value) within a single page.

        Args:
            text: Cleaned text to search

        Returns:
            List of dicts: [{"type": str, "value": str, "context": str}, ...]
        """
        identifiers = []
        seen = set()  # Deduplicate within this page

        for id_type, pattern in self.patterns.items():
            matches = pattern.findall(text)

            for match in matches:
                # findall returns groups if pattern has groups
                value = match if isinstance(match, str) else match[0]
                value = value.strip()

                # Skip empty values
                if not value:
                    continue

                # Additional validation per type
                if id_type == "bitcoin" and not self._validate_bitcoin(value):
                    continue
                if id_type == "monero" and not self._validate_monero(value):
                    continue

                # Normalize
                if id_type == "email":
                    value = value.lower()
                elif id_type in ("telegram", "twitter"):
                    if not value.startswith("@"):
                        value = f"@{value}"
                    value = value.lower()
                elif id_type == "tox_id":
                    value = value.upper()

                # Deduplicate
                key = (id_type, value)
                if key not in seen:
                    seen.add(key)
                    identifiers.append({
                        "type": id_type,
                        "value": value,
                        "context": "text_content",
                    })

        return identifiers

    def extract_from_html(self, html: str, url: str = "",
                          domain: str = "") -> list[dict]:
        """
        Full extraction pipeline: clean HTML → extract from text + hrefs.

        This is the main entry point. It:
            1. Strips HTML tags to get visible text
            2. Runs all regex patterns on the text
            3. Also checks href attributes for identifiers
            4. Deduplicates across both sources
            5. Stores results in MongoDB

        Args:
            html: Raw HTML content of the page
            url: Source URL where the page was crawled
            domain: .onion domain of the page

        Returns:
            List of identifier dicts found on this page
        """
        # Step 1: Extract from cleaned text
        clean_text = self._clean_html(html)
        text_identifiers = self.extract_from_text(clean_text)

        # Step 2: Extract from href attributes
        href_identifiers = self._extract_href_identifiers(html)

        # Step 3: Merge and deduplicate
        seen = set()
        all_identifiers = []

        for ident in text_identifiers + href_identifiers:
            key = (ident["type"], ident["value"])
            if key not in seen:
                seen.add(key)
                # Add source metadata
                ident["source_url"] = url
                ident["source_domain"] = domain
                # Add aliases expected by mongo_handler
                ident["page_url"] = url
                ident["domain"] = domain
                ident["normalized"] = ident["value"].lower().strip()
                all_identifiers.append(ident)

        # Step 4: Update stats
        for ident in all_identifiers:
            self.stats[ident["type"]] = self.stats.get(ident["type"], 0) + 1
        self.stats["total_pages_processed"] += 1

        # Step 5: Store in database
        if all_identifiers and self.db:
            self.db.store_identifiers_bulk(all_identifiers)

        if all_identifiers:
            logger.info(
                f"Extracted {len(all_identifiers)} identifiers from "
                f"{domain or url[:50]}: "
                + ", ".join(
                    f"{t}={sum(1 for i in all_identifiers if i['type'] == t)}"
                    for t in set(i["type"] for i in all_identifiers)
                )
            )

        return all_identifiers

    def extract_from_pages(self, pages: list[dict]) -> list[dict]:
        """
        Batch extraction from multiple crawled pages.

        Args:
            pages: List of dicts with keys: url, html, domain

        Returns:
            List of all identifiers found across all pages
        """
        all_identifiers = []

        for i, page in enumerate(pages):
            url = page.get("url", "")
            html = page.get("html", "")
            domain = page.get("domain", "")

            if not html:
                continue

            logger.info(
                f"[{i + 1}/{len(pages)}] Extracting identifiers: "
                f"{domain or url[:50]}"
            )

            identifiers = self.extract_from_html(html, url, domain)
            all_identifiers.extend(identifiers)

        logger.info(
            f"Batch extraction complete: {len(all_identifiers)} identifiers "
            f"from {len(pages)} pages"
        )
        return all_identifiers

    def get_stats(self) -> dict:
        """Get extraction statistics."""
        return dict(self.stats)

    def get_cross_domain_links(self, identifiers=None) -> list[dict]:
        """
        Find identifiers that appear on multiple domains.

        These cross-domain links are the KEY evidence for criminal
        organization detection — if the same Bitcoin address appears
        on a drug marketplace AND a weapons forum, those sites may
        be run by the same organization.

        Returns:
            List of dicts with shared identifier info
        """
        return self.db.get_shared_identifiers()


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing IdentifierExtractor...")
    extractor = IdentifierExtractor()

    # Test HTML with embedded identifiers
    test_html = """
    <html><body>
        <h1>Dark Market</h1>
        <p>Contact us at darkmarket@protonmail.com</p>
        <p>Bitcoin: 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa</p>
        <p>Monero: 44AFFq5kSiGBoZ4NMDwYtN18obc8AemS33DBLWs3H7otXft3XjrpDtQGv7SqSsaBYBb98uNbr2VBBEt7f2wfn3RVGQBEP3A</p>
        <p>Telegram: <a href="https://t.me/darkvendor">@darkvendor</a></p>
        <p>Twitter: @darkmarket_x</p>
        <p>Tox ID: A1B2C3D4E5F6A1B2C3D4E5F6A1B2C3D4E5F6A1B2C3D4E5F6A1B2C3D4E5F6A1B2C3D4E5F6A1B2</p>
        <p>-----BEGIN PGP PUBLIC KEY BLOCK-----
        mQENBF...
        -----END PGP PUBLIC KEY BLOCK-----</p>
    </body></html>
    """

    identifiers = extractor.extract_from_html(
        test_html,
        url="http://darkmarket.onion/",
        domain="darkmarket.onion",
    )

    print(f"  Found {len(identifiers)} identifiers:")
    for ident in identifiers:
        print(f"    {ident['type']:12s} {ident['value'][:50]}")

    print(f"  Stats: {extractor.get_stats()}")
    print("  IdentifierExtractor OK!")
