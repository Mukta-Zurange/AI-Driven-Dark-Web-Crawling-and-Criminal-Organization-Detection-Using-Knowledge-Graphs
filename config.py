"""
config.py — Central Configuration for Dark Web Criminal Network Detection System
=================================================================================

This file contains ALL configurable settings for the entire pipeline.
Every other module imports from here — no hardcoded values anywhere else.

Sections:
    1. Tor & Network Settings
    2. MongoDB Settings
    3. Crawler Settings
    4. Identifier Regex Patterns
    5. Crime Categories
    6. ML Classifier Settings
    7. Agentic AI (LLM) Settings
    8. Knowledge Graph Settings
    9. Clustering Settings
    10. Dashboard Settings
    11. Export & Reporting Settings
    12. Logging Settings
"""

import os
import re
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# =============================================================================
# PROJECT PATHS
# =============================================================================
PROJECT_ROOT = Path(__file__).parent.resolve()
DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_DATA_DIR = DATA_DIR / "sample"
EXPORT_DIR = PROJECT_ROOT / "exports"
LOG_DIR = PROJECT_ROOT / "logs"
MODEL_DIR = PROJECT_ROOT / "models"

# Create directories if they don't exist
for d in [DATA_DIR, SAMPLE_DATA_DIR, EXPORT_DIR, LOG_DIR, MODEL_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# =============================================================================
# 1. TOR & NETWORK SETTINGS
# =============================================================================
# SOCKS5 proxy provided by the Tor service (default: port 9050)
# The 'h' in socks5h means DNS resolution also goes through Tor
# — critical for resolving .onion addresses
TOR_SOCKS_PROXY = "socks5h://127.0.0.1:9050"

TOR_PROXIES = {
    "http":  TOR_SOCKS_PROXY,
    "https": TOR_SOCKS_PROXY,
}

# Whether to use Tor proxy. Set to False for testing without Tor.
USE_TOR = os.getenv("USE_TOR", "false").lower() == "true"

# Request headers to mimic a real Tor Browser
TOR_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; rv:109.0) "
        "Gecko/20100101 Firefox/115.0"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

# =============================================================================
# 2. MONGODB SETTINGS
# =============================================================================
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "dark_web_db")

# Collection names (5 collections as per architecture)
COLLECTIONS = {
    "pages":           "crawled_pages",       # Raw crawled HTML content
    "identifiers":     "identifiers",         # Extracted identifiers (7 types)
    "classifications": "classifications",     # ML + Agentic AI labels
    "graph_data":      "graph_data",          # Knowledge graph edges
    "organizations":   "organizations",       # Detected criminal organizations
}

# MongoDB indexes for performance
MONGO_INDEXES = {
    "crawled_pages": [
        ("url", 1),          # Unique index on URL
        ("domain", 1),       # For grouping by domain
        ("crawl_depth", 1),  # For depth-based queries
        ("timestamp", -1),   # For recent-first ordering
    ],
    "identifiers": [
        ("value", 1),        # For identifier lookups
        ("type", 1),         # For type-based filtering
        ("page_url", 1),     # For page-to-identifier mapping
    ],
    "classifications": [
        ("page_url", 1),     # Unique per page
        ("ml_label", 1),     # For category filtering
        ("agentic_label", 1),
    ],
    "graph_data": [
        ("source", 1),
        ("target", 1),
    ],
    "organizations": [
        ("cluster_id", 1),
        ("confidence", -1),
    ],
}

# =============================================================================
# 3. CRAWLER SETTINGS
# =============================================================================
# BFS crawler parameters
MAX_CRAWL_DEPTH = 2             # How many link-hops deep to follow
MAX_PAGES = 500                 # Maximum pages to crawl in one session
REQUEST_TIMEOUT = 60            # Seconds before a single request times out
CRAWL_DELAY = 2.0               # Seconds to wait between requests (politeness)
MAX_RETRIES = 3                 # Retry count for failed requests
RETRY_DELAY = 5.0               # Seconds between retries
MAX_PAGE_SIZE = 5 * 1024 * 1024 # 5 MB max page size to store

# Seed URLs — dark web search engines to start BFS from
# These are well-known .onion search engines / directories
SEED_URLS = [
    # Add your seed URLs here when you have Tor running
    # Example format:
    # "http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/",  # Torch
    # "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion/",   # Ahmia
]

# URL patterns to skip during crawling
SKIP_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".ico",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx",
    ".mp3", ".mp4", ".avi", ".mov", ".wmv",
    ".zip", ".rar", ".7z", ".tar", ".gz",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot",
}

# =============================================================================
# 4. IDENTIFIER REGEX PATTERNS
# =============================================================================
# Each pattern is a compiled regex with a descriptive name
# These are the 7 identifier types from the survey paper

IDENTIFIER_PATTERNS = {
    "email": re.compile(
        r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
        re.IGNORECASE
    ),

    "bitcoin": re.compile(
        # Bitcoin addresses: start with 1, 3, or bc1
        # Legacy (P2PKH): 1 + 25-33 base58 chars
        # P2SH: 3 + 25-33 base58 chars
        # Bech32 (SegWit): bc1 + 39-59 alphanumeric chars
        r"\b(?:[13][a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[a-zA-HJ-NP-Za-km-z0-9]{39,59})\b"
    ),

    "monero": re.compile(
        # Monero addresses: start with 4 or 8, 95 characters long
        r"\b[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b"
    ),

    "telegram": re.compile(
        # Telegram links: t.me/username or telegram.me/username
        # Also @username mentions
        r"(?:https?://)?(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{5,32})"
        r"|@([a-zA-Z0-9_]{5,32})",
        re.IGNORECASE
    ),

    "twitter": re.compile(
        # Twitter/X handles and profile URLs
        r"(?:https?://)?(?:twitter\.com|x\.com)/([a-zA-Z0-9_]{1,15})"
        r"|(?<!\w)@([a-zA-Z0-9_]{1,15})(?!\w)",
        re.IGNORECASE
    ),

    "pgp_key": re.compile(
        # PGP public key blocks
        r"-----BEGIN PGP PUBLIC KEY BLOCK-----"
        r"[\s\S]*?"
        r"-----END PGP PUBLIC KEY BLOCK-----",
        re.MULTILINE
    ),

    "tox_id": re.compile(
        # Tox IDs: 76-character hex string
        r"\b[A-Fa-f0-9]{76}\b"
    ),
}

# Identifiers to filter out (generic/bot accounts, not useful for linking)
GENERIC_IDENTIFIERS = {
    "admin@example.com", "noreply@example.com", "support@example.com",
    "info@example.com", "admin", "support", "noreply", "bot",
    "telegram", "twitter", "contact", "help",
}

# =============================================================================
# 5. CRIME CATEGORIES
# =============================================================================
# 9 categories for page classification
CRIME_CATEGORIES = [
    "Drugs",           # Drug marketplaces and listings
    "Hacking",         # Hacking tools, services, tutorials
    "Fraud",           # Financial fraud, carding, scams
    "Weapons",         # Arms trading and sales
    "Counterfeit",     # Fake documents, currency, goods
    "Violence",        # Hired violence, threats, extremism
    "Leaked Data",     # Data dumps, credential leaks, doxing
    "Other Illegal",   # Miscellaneous illegal activity
    "Legitimate",      # Legal content (forums, privacy tools, blogs)
]

# Keywords for each category (used as training signal when labels are sparse)
CATEGORY_KEYWORDS = {
    "Drugs": [
        "cocaine", "heroin", "marijuana", "cannabis", "mdma", "ecstasy",
        "meth", "amphetamine", "lsd", "mushroom", "psilocybin", "fentanyl",
        "opioid", "xanax", "benzodiazepine", "steroid", "prescription",
        "vendor", "shipping", "discreet", "gram", "ounce", "bulk",
    ],
    "Hacking": [
        "exploit", "vulnerability", "0day", "zero-day", "rootkit", "botnet",
        "ddos", "ransomware", "malware", "phishing", "keylogger", "rat",
        "remote access", "shell", "backdoor", "brute force", "sql injection",
        "password", "crack", "hack", "dump", "breach", "pentest",
    ],
    "Fraud": [
        "carding", "fullz", "cvv", "credit card", "bank account", "paypal",
        "western union", "money transfer", "cashout", "clone", "skimmer",
        "atm", "identity theft", "social engineering", "phishing kit",
        "bank drop", "money laundering", "fake invoice",
    ],
    "Weapons": [
        "gun", "pistol", "rifle", "firearm", "ammunition", "ammo",
        "explosive", "grenade", "silencer", "suppressor", "ar-15",
        "glock", "weapon", "arms", "military", "tactical",
    ],
    "Counterfeit": [
        "counterfeit", "fake id", "passport", "driver license", "diploma",
        "fake currency", "replica", "forgery", "document", "hologram",
        "template", "scan", "novelty id",
    ],
    "Violence": [
        "hitman", "assassination", "murder", "kidnap", "torture",
        "extremism", "terrorism", "threat", "intimidation",
    ],
    "Leaked Data": [
        "leak", "dump", "breach", "database", "combo list", "credential",
        "dox", "personal data", "ssn", "social security", "medical record",
        "login", "password list", "email list",
    ],
    "Other Illegal": [
        "illegal", "underground", "black market", "darknet market",
        "escrow", "pgp", "vendor bond", "multisig",
    ],
    "Legitimate": [
        "privacy", "anonymous", "whistleblow", "journalism", "press",
        "free speech", "censorship", "secure email", "protonmail",
        "forum", "community", "discussion", "blog", "wiki",
    ],
}

# =============================================================================
# 6. ML CLASSIFIER SETTINGS
# =============================================================================
# TF-IDF parameters
TFIDF_MAX_FEATURES = 10000      # Max vocabulary size
TFIDF_NGRAM_RANGE = (1, 2)      # Unigrams and bigrams
TFIDF_MIN_DF = 2                # Minimum document frequency
TFIDF_MAX_DF = 0.95             # Maximum document frequency

# Train/test split
TEST_SIZE = 0.2
RANDOM_STATE = 42

# Models to train and compare
ML_MODELS = {
    "Random Forest": {
        "n_estimators": 200,
        "max_depth": None,
        "min_samples_split": 5,
        "class_weight": "balanced",
        "random_state": RANDOM_STATE,
    },
    "SVM": {
        "kernel": "linear",
        "C": 1.0,
        "class_weight": "balanced",
        "random_state": RANDOM_STATE,
    },
    "Logistic Regression": {
        "max_iter": 1000,
        "C": 1.0,
        "class_weight": "balanced",
        "random_state": RANDOM_STATE,
        "solver": "lbfgs",
        "multi_class": "multinomial",
    },
    "Naive Bayes": {
        "alpha": 1.0,  # Laplace smoothing
    },
}

# Model save path
BEST_MODEL_PATH = MODEL_DIR / "best_ml_model.joblib"
TFIDF_PATH = MODEL_DIR / "tfidf_vectorizer.joblib"

# =============================================================================
# 7. AGENTIC AI (LLM) SETTINGS
# =============================================================================
# API keys loaded from environment variables
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# Which LLM provider to use: "anthropic" or "groq"
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq")

# Model names
ANTHROPIC_MODEL = "claude-sonnet-4-20250514"
GROQ_MODEL = "llama-3.1-70b-versatile"

# Generic LLM settings (derived from provider choice)
if LLM_PROVIDER == "anthropic":
    LLM_API_KEY = ANTHROPIC_API_KEY
    LLM_MODEL = ANTHROPIC_MODEL
else:
    LLM_API_KEY = GROQ_API_KEY
    LLM_MODEL = GROQ_MODEL

# LLM classification prompt template
CLASSIFICATION_PROMPT = """You are a cybersecurity analyst classifying dark web pages.

Analyze the following web page content and classify it into EXACTLY ONE category.

Categories:
{categories}

Page Content (first 2000 characters):
---
{content}
---

Respond in this exact JSON format only, no other text:
{{
    "category": "<one of the categories listed above>",
    "confidence": <float between 0.0 and 1.0>,
    "reasoning": "<one sentence explaining your classification>"
}}"""

# Verification prompt for agentic verifier
VERIFICATION_PROMPT = """You are a cybersecurity analyst verifying whether a cluster of dark web domains
belongs to the same criminal organization.

Cluster Information:
- Domains: {domains}
- Shared Identifiers: {shared_identifiers}
- Identifier Types: {identifier_types}
- HTML Similarity Score: {similarity_score}
- Crime Categories Found: {categories}

Evidence from pages:
{evidence}

Analyze whether these domains are likely operated by the same entity/organization.
Consider:
1. Are the shared identifiers specific enough to indicate common ownership?
2. Could the shared identifiers be generic (bots, public emails)?
3. Do the page contents suggest coordinated operation?
4. Does the HTML similarity support or contradict common authorship?

Respond in this exact JSON format only:
{{
    "verdict": "<CONFIRMED|REJECTED|UNCERTAIN>",
    "confidence": <float between 0.0 and 1.0>,
    "reasoning": "<2-3 sentences explaining your decision>",
    "evidence_strength": "<STRONG|MODERATE|WEAK>"
}}"""

# Rate limiting for LLM API calls
LLM_RATE_LIMIT_DELAY = 1.0     # Seconds between API calls
LLM_MAX_RETRIES = 3
LLM_TIMEOUT = 30               # Seconds

# =============================================================================
# 8. KNOWLEDGE GRAPH SETTINGS
# =============================================================================
# Node types in the graph
NODE_TYPES = {
    "domain":     {"color": "#e74c3c", "size": 30},   # Red, large
    "identifier": {"color": "#3498db", "size": 15},    # Blue, medium
    "category":   {"color": "#2ecc71", "size": 20},    # Green, medium
}

# Edge types
EDGE_TYPES = {
    "has_identifier":   {"color": "#95a5a6", "weight": 1.0},
    "shares_identifier": {"color": "#e67e22", "weight": 2.0},  # Cross-domain link
    "classified_as":    {"color": "#9b59b6", "weight": 0.5},
}

# Centrality metrics to compute
CENTRALITY_METRICS = ["degree", "betweenness", "closeness", "pagerank"]

# =============================================================================
# 9. CLUSTERING SETTINGS
# =============================================================================
# Jaccard HTML similarity threshold for confirming clusters
JACCARD_THRESHOLD = 0.77

# Minimum shared identifiers to form a cluster
MIN_SHARED_IDENTIFIERS = 1

# Minimum cluster size to report
MIN_CLUSTER_SIZE = 2

# Confidence score thresholds
CONFIDENCE_HIGH = 0.8      # Automatic confirmation
CONFIDENCE_LOW = 0.4       # Send to agentic verification
# Between LOW and HIGH: confirmed with moderate confidence

# =============================================================================
# 10. DASHBOARD SETTINGS
# =============================================================================
STREAMLIT_PORT = 8501
STREAMLIT_TITLE = "Dark Web Criminal Network Detection"
STREAMLIT_ICON = "🕸️"

# Dashboard pages
DASHBOARD_PAGES = [
    "Overview",
    "Knowledge Graph",
    "Organizations",
    "Search & Investigate",
    "Threat Alerts",
    "Reports",
]

# Graph visualization limits (for performance)
MAX_GRAPH_NODES = 500
MAX_GRAPH_EDGES = 2000

# =============================================================================
# 11. EXPORT & REPORTING SETTINGS
# =============================================================================
EXPORT_FORMATS = ["csv", "json", "pdf"]

# Report template fields
REPORT_FIELDS = {
    "investigation": [
        "cluster_id", "domains", "shared_identifiers",
        "crime_categories", "confidence", "evidence",
        "timestamp", "analyst_notes",
    ],
    "statistics": [
        "total_pages", "total_identifiers", "total_organizations",
        "category_distribution", "top_identifiers",
    ],
}

# =============================================================================
# 12. LOGGING SETTINGS
# =============================================================================
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s | %(name)-20s | %(levelname)-8s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
LOG_FILE = LOG_DIR / "pipeline.log"

def setup_logging(name: str = "dark_web") -> logging.Logger:
    """
    Configure and return a logger for the given module name.

    Args:
        name: Module name for the logger (e.g., "crawler", "classifier")

    Returns:
        Configured logger instance

    Usage:
        from config import setup_logging
        logger = setup_logging("crawler")
        logger.info("Starting crawl...")
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    console_handler.setFormatter(console_formatter)

    # File handler
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    file_handler.setFormatter(file_formatter)

    # Avoid adding duplicate handlers
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger


# =============================================================================
# CONFIGURATION SUMMARY (printed when this file is run directly)
# =============================================================================
if __name__ == "__main__":
    print("=" * 60)
    print("DARK WEB CRIMINAL NETWORK DETECTION — CONFIGURATION")
    print("=" * 60)
    print(f"  Project Root:      {PROJECT_ROOT}")
    print(f"  Use Tor:           {USE_TOR}")
    print(f"  Tor Proxy:         {TOR_SOCKS_PROXY}")
    print(f"  MongoDB URI:       {MONGO_URI}")
    print(f"  Database:          {MONGO_DB_NAME}")
    print(f"  Max Crawl Depth:   {MAX_CRAWL_DEPTH}")
    print(f"  Max Pages:         {MAX_PAGES}")
    print(f"  Crawl Delay:       {CRAWL_DELAY}s")
    print(f"  LLM Provider:      {LLM_PROVIDER}")
    print(f"  Jaccard Threshold: {JACCARD_THRESHOLD}")
    print(f"  Crime Categories:  {len(CRIME_CATEGORIES)}")
    print(f"  Identifier Types:  {len(IDENTIFIER_PATTERNS)}")
    print(f"  ML Models:         {list(ML_MODELS.keys())}")
    print(f"  Log Level:         {LOG_LEVEL}")
    print("=" * 60)
