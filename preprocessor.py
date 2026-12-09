"""
preprocessing/preprocessor.py — Text Preprocessing for ML Classification
==========================================================================

Cleans and normalizes crawled dark web page content for use in the
ML classification pipeline (TF-IDF vectorization → classifier).

Preprocessing Steps:
    1. HTML stripping (tags, scripts, styles removed)
    2. URL removal
    3. Special character removal
    4. Lowercasing
    5. Tokenization (word-level)
    6. Stopword removal (English)
    7. Minimum token length filtering
    8. Optional stemming/lemmatization

Why These Steps Matter:
    - Dark web pages contain heavy HTML/JS/CSS noise
    - URLs and special characters don't help classification
    - Stopwords dilute the TF-IDF signal
    - Stemming normalizes "drugs" / "drugging" → "drug"
    - Clean text produces much better ML classification accuracy

Usage:
    from preprocessing.preprocessor import Preprocessor
    pp = Preprocessor()
    cleaned = pp.preprocess("raw HTML or text here")
    tokens = pp.tokenize("some text to split")
"""

import sys
import os
import re
import string

from bs4 import BeautifulSoup

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import setup_logging

logger = setup_logging("preprocessor")

# ---- English Stopwords (embedded to avoid NLTK dependency) ----
# Standard NLTK English stopwords + dark-web-specific noise words
STOPWORDS = {
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you",
    "your", "yours", "yourself", "yourselves", "he", "him", "his",
    "himself", "she", "her", "hers", "herself", "it", "its", "itself",
    "they", "them", "their", "theirs", "themselves", "what", "which",
    "who", "whom", "this", "that", "these", "those", "am", "is", "are",
    "was", "were", "be", "been", "being", "have", "has", "had", "having",
    "do", "does", "did", "doing", "a", "an", "the", "and", "but", "if",
    "or", "because", "as", "until", "while", "of", "at", "by", "for",
    "with", "about", "against", "between", "through", "during", "before",
    "after", "above", "below", "to", "from", "up", "down", "in", "out",
    "on", "off", "over", "under", "again", "further", "then", "once",
    "here", "there", "when", "where", "why", "how", "all", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "s", "t",
    "can", "will", "just", "don", "should", "now", "d", "ll", "m", "o",
    "re", "ve", "y", "ain", "aren", "couldn", "didn", "doesn", "hadn",
    "hasn", "haven", "isn", "ma", "mightn", "mustn", "needn", "shan",
    "shouldn", "wasn", "weren", "won", "wouldn",
    # Dark-web noise words (common on every page, non-discriminative)
    "http", "https", "www", "onion", "html", "php", "com", "org", "net",
    "page", "site", "website", "click", "link", "menu", "home", "search",
    "javascript", "css", "div", "span", "class", "nbsp",
}


class Preprocessor:
    """
    Text preprocessor for dark web page content.

    Provides a full pipeline from raw HTML to clean, tokenized text
    ready for TF-IDF vectorization and ML classification.

    Attributes:
        stopwords: Set of words to remove
        min_token_length: Minimum characters for a token to be kept
        use_stemming: Whether to apply Porter stemming
    """

    def __init__(self, min_token_length: int = 2,
                 use_stemming: bool = False,
                 extra_stopwords: set[str] = None):
        """
        Initialize preprocessor.

        Args:
            min_token_length: Discard tokens shorter than this (default 2)
            use_stemming: Apply Porter stemming (default False —
                          we use full words for LLM classification readability)
            extra_stopwords: Additional domain-specific stopwords to add
        """
        self.min_token_length = min_token_length
        self.use_stemming = use_stemming
        self.stopwords = STOPWORDS.copy()
        if extra_stopwords:
            self.stopwords.update(extra_stopwords)

        # Pre-compile regex patterns
        self._url_pattern = re.compile(
            r"https?://\S+|www\.\S+|[a-z2-7]{16,56}\.onion\S*",
            re.IGNORECASE,
        )
        self._email_pattern = re.compile(r"\S+@\S+\.\S+")
        self._special_chars = re.compile(r"[^a-zA-Z\s]")
        self._multi_space = re.compile(r"\s+")

        # Simple Porter stemmer (avoids NLTK dependency)
        self._stemmer = None
        if self.use_stemming:
            self._init_stemmer()

    def _init_stemmer(self):
        """Initialize a simple suffix-stripping stemmer."""
        # Lightweight rules — not a full Porter implementation,
        # but sufficient for our crime-category classification
        self._stem_rules = [
            (r"ies$", "y"),
            (r"ies$", "i"),
            (r"sses$", "ss"),
            (r"ness$", ""),
            (r"ment$", ""),
            (r"ing$", ""),
            (r"tion$", ""),
            (r"ed$", ""),
            (r"er$", ""),
            (r"ly$", ""),
            (r"s$", ""),
        ]

    def _stem(self, word: str) -> str:
        """Apply simple suffix stripping to a word."""
        if not self.use_stemming or len(word) <= 4:
            return word
        for pattern, replacement in self._stem_rules:
            new_word = re.sub(pattern, replacement, word)
            if new_word != word and len(new_word) >= self.min_token_length:
                return new_word
        return word

    def strip_html(self, html: str) -> str:
        """
        Remove HTML tags and extract visible text.

        Removes <script>, <style>, and <noscript> elements entirely
        before extracting text content.

        Args:
            html: Raw HTML string

        Returns:
            Plain text with tags removed
        """
        try:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "noscript", "head"]):
                tag.decompose()
            return soup.get_text(separator=" ")
        except Exception as e:
            logger.warning(f"HTML stripping error: {e}")
            # Fallback: naive tag removal
            return re.sub(r"<[^>]+>", " ", html)

    def remove_urls(self, text: str) -> str:
        """Remove URLs and .onion addresses from text."""
        return self._url_pattern.sub(" ", text)

    def remove_emails(self, text: str) -> str:
        """Remove email addresses (they're extracted separately)."""
        return self._email_pattern.sub(" ", text)

    def remove_special_chars(self, text: str) -> str:
        """
        Remove non-alphabetic characters.

        Keeps only letters and spaces. Numbers are removed because
        they rarely help with crime category classification and add
        noise (prices, dates, quantities).
        """
        return self._special_chars.sub(" ", text)

    def normalize_whitespace(self, text: str) -> str:
        """Collapse multiple spaces/newlines into single space."""
        return self._multi_space.sub(" ", text).strip()

    def tokenize(self, text: str) -> list[str]:
        """
        Split text into tokens and apply filtering.

        Steps:
            1. Lowercase
            2. Split on whitespace
            3. Remove stopwords
            4. Remove short tokens
            5. Optionally stem

        Args:
            text: Cleaned text string

        Returns:
            List of filtered tokens
        """
        # Lowercase and split
        tokens = text.lower().split()

        # Filter
        filtered = []
        for token in tokens:
            # Skip stopwords
            if token in self.stopwords:
                continue
            # Skip short tokens
            if len(token) < self.min_token_length:
                continue
            # Optional stemming
            if self.use_stemming:
                token = self._stem(token)
            filtered.append(token)

        return filtered

    def preprocess(self, text: str, is_html: bool = True) -> str:
        """
        Full preprocessing pipeline: HTML → clean text string.

        This is the main method. For ML classification, we need a
        single clean text string (TF-IDF handles tokenization).

        Pipeline:
            1. Strip HTML (if input is HTML)
            2. Remove URLs
            3. Remove emails
            4. Remove special characters
            5. Normalize whitespace
            6. Lowercase

        Args:
            text: Raw HTML or plain text
            is_html: Whether to strip HTML tags (default True)

        Returns:
            Cleaned text string ready for TF-IDF
        """
        if is_html:
            text = self.strip_html(text)

        text = self.remove_urls(text)
        text = self.remove_emails(text)
        text = self.remove_special_chars(text)
        text = self.normalize_whitespace(text)
        text = text.lower()

        return text

    def preprocess_to_tokens(self, text: str,
                              is_html: bool = True) -> list[str]:
        """
        Full pipeline returning token list instead of string.

        Use this when you need the tokens directly (for word
        frequency analysis, vocabulary building, etc.).

        Args:
            text: Raw HTML or plain text
            is_html: Whether to strip HTML tags

        Returns:
            List of cleaned, filtered tokens
        """
        clean_text = self.preprocess(text, is_html)
        return self.tokenize(clean_text)

    def preprocess_batch(self, pages: list[dict],
                          text_key: str = "html") -> list[dict]:
        """
        Preprocess a batch of pages.

        Args:
            pages: List of dicts containing page data
            text_key: Key in each dict that holds the text/HTML

        Returns:
            Same list with added 'clean_text' and 'tokens' keys
        """
        for i, page in enumerate(pages):
            raw = page.get(text_key, "")
            if not raw:
                page["clean_text"] = ""
                page["tokens"] = []
                continue

            page["clean_text"] = self.preprocess(raw, is_html=True)
            page["tokens"] = self.tokenize(page["clean_text"])

            if (i + 1) % 100 == 0:
                logger.info(
                    f"Preprocessed {i + 1}/{len(pages)} pages"
                )

        logger.info(f"Batch preprocessing complete: {len(pages)} pages")
        return pages

    def get_vocabulary(self, texts: list[str],
                        min_freq: int = 2) -> dict[str, int]:
        """
        Build a vocabulary with word frequencies from multiple texts.

        Args:
            texts: List of preprocessed text strings
            min_freq: Minimum frequency to include a word

        Returns:
            Dict of {word: count} for words appearing >= min_freq times
        """
        word_counts: dict[str, int] = {}
        for text in texts:
            tokens = self.tokenize(text)
            for token in tokens:
                word_counts[token] = word_counts.get(token, 0) + 1

        # Filter by minimum frequency
        return {
            word: count
            for word, count in sorted(
                word_counts.items(), key=lambda x: -x[1]
            )
            if count >= min_freq
        }


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing Preprocessor...")
    pp = Preprocessor()

    test_html = """
    <html>
    <head><title>Dark Market</title></head>
    <body>
        <script>var x = 'noise';</script>
        <style>.hidden { display: none; }</style>
        <h1>Welcome to DarkMarket</h1>
        <p>We sell premium drugs and substances.</p>
        <p>Contact: vendor@protonmail.com</p>
        <p>Visit http://darklink.onion/shop for more</p>
        <p>Bitcoin: 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa</p>
        <p>Fast shipping!!! Best prices $$$</p>
    </body>
    </html>
    """

    # Test full pipeline
    clean = pp.preprocess(test_html)
    print(f"  Clean text: {clean[:100]}...")

    tokens = pp.preprocess_to_tokens(test_html)
    print(f"  Tokens ({len(tokens)}): {tokens[:15]}...")

    # Test individual steps
    text = pp.strip_html(test_html)
    print(f"  After strip_html: {text[:80]}...")

    text = pp.remove_urls(text)
    print(f"  After remove_urls: {text[:80]}...")

    # Test vocabulary
    vocab = pp.get_vocabulary([clean], min_freq=1)
    print(f"  Vocabulary size: {len(vocab)}")
    print(f"  Top words: {list(vocab.items())[:5]}")

    print("  Preprocessor OK!")
