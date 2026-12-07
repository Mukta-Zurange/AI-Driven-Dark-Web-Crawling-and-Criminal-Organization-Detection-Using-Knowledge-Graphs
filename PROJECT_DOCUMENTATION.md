# AI-Driven Dark Web Crawling and Criminal Organization Detection Using Knowledge Graphs

## Project Documentation

**Department:** Information Technology  
**Institute:** Pune Vidyarthi Griha's College of Engineering and Technology, Pune  
**University:** Savitribai Phule Pune University  
**Academic Year:** 2025-2026

### Team Members
| Name | Role |
|------|------|
| Mukta Zurange | Team Member |
| Avyay Joshi | Team Member |
| Anushka Nilakh | Team Member |
| Sakshi Kapase | Team Member |

**Guide:** Prof. S.G. Kamble

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [System Architecture](#3-system-architecture)
4. [Module Documentation](#4-module-documentation)
5. [Data Flow](#5-data-flow)
6. [Installation & Setup](#6-installation--setup)
7. [Usage Guide](#7-usage-guide)
8. [Database Schema](#8-database-schema)
9. [Algorithms & Techniques](#9-algorithms--techniques)
10. [Configuration Reference](#10-configuration-reference)
11. [Testing](#11-testing)
12. [Results & Analysis](#12-results--analysis)
13. [Future Scope](#13-future-scope)

---

## 1. Project Overview

This project implements an end-to-end AI-driven pipeline for crawling dark web (.onion) sites, extracting criminal identifiers, classifying content by crime category, building knowledge graphs of criminal relationships, and detecting organized criminal networks using graph clustering and LLM-based verification.

### Key Features

- **BFS Tor Crawler**: Breadth-first crawling of .onion sites through Tor SOCKS5 proxy with simulation mode for development
- **7-Type Identifier Extraction**: Emails, Bitcoin addresses, Monero addresses, Telegram handles, Twitter/X handles, PGP keys, Tox IDs
- **Dual Classification System**: ML (TF-IDF + 4 models) and Agentic AI (LLM-based) classification across 9 crime categories
- **Knowledge Graph Analysis**: NetworkX graph with degree, betweenness, and PageRank centrality metrics
- **Organization Detection**: Union-Find clustering + Jaccard HTML similarity (threshold 0.77)
- **Agentic Verification**: LLM-based verification of detected organizations with rule-based fallback
- **Interactive Dashboard**: 6-page Streamlit dashboard with Plotly visualizations
- **No Tor Required**: Full synthetic data mode for development and demonstration

### Technology Stack

| Component | Technology |
|-----------|-----------|
| Language | Python 3.10+ |
| Crawling | requests + PySocks (SOCKS5 proxy) |
| HTML Parsing | BeautifulSoup4 + lxml |
| ML | scikit-learn (TF-IDF, RF, SVM, LR, NB) |
| LLM | Anthropic Claude / Groq API |
| Graph | NetworkX |
| Database | MongoDB (with in-memory fallback) |
| Dashboard | Streamlit + Plotly |
| Visualization | Plotly, NetworkX layouts |

---

## 2. Problem Statement

Criminal organizations operating on the dark web frequently reuse identifiers (email addresses, cryptocurrency wallets, communication handles) across multiple .onion domains. This project aims to:

1. Automatically crawl and collect dark web pages
2. Extract identifying information linking pages to operators
3. Classify page content by crime category
4. Build a knowledge graph revealing cross-domain relationships
5. Detect criminal organizations through graph-based clustering
6. Verify detections using AI-driven analysis

---

## 3. System Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        PIPELINE STAGES                           │
├──────────┬──────────┬──────────┬──────────┬──────────┬──────────┤
│  Stage 1 │  Stage 2 │  Stage 3 │  Stage 4 │  Stage 5 │  Stage 6 │
│   CRAWL  │ EXTRACT  │ CLASSIFY │  GRAPH   │ CLUSTER  │  VERIFY  │
│          │          │          │          │          │          │
│ Tor BFS  │ Regex    │ TF-IDF + │ NetworkX │ Union-   │ LLM      │
│ Crawler  │ Patterns │ ML + LLM │ Graph    │ Find +   │ Verifier │
│          │          │          │ Builder  │ Jaccard  │          │
├──────────┴──────────┴──────────┴──────────┴──────────┴──────────┤
│                        MongoDB / In-Memory                       │
│  crawled_pages │ identifiers │ classifications │ graph │ orgs   │
├──────────────────────────────────────────────────────────────────┤
│                     Streamlit Dashboard                          │
│  Overview │ Crawler │ Identifiers │ Classification │ Graph │Orgs│
└──────────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
dark_web_project/
├── config.py                     # Central configuration (350+ lines)
├── run_pipeline.py               # Main pipeline runner with CLI
├── requirements.txt              # Python dependencies
├── PROJECT_DOCUMENTATION.md      # This file
│
├── crawler/
│   ├── __init__.py
│   └── tor_crawler.py            # BFS Tor crawler (~490 lines)
│
├── extractor/
│   ├── __init__.py
│   └── identifier_extractor.py   # 7-type identifier extraction (~300 lines)
│
├── preprocessing/
│   ├── __init__.py
│   └── preprocessor.py           # Text preprocessing pipeline (~280 lines)
│
├── classifier/
│   ├── __init__.py
│   ├── ml_classifier.py          # ML classification: TF-IDF + 4 models (~380 lines)
│   └── agentic_classifier.py     # LLM-based classification (~310 lines)
│
├── knowledge_graph/
│   ├── __init__.py
│   └── graph_builder.py          # NetworkX graph construction (~340 lines)
│
├── clustering/
│   ├── __init__.py
│   ├── union_find.py             # Union-Find data structure (~150 lines)
│   └── organization_detector.py  # Organization detection (~340 lines)
│
├── verification/
│   ├── __init__.py
│   └── agentic_verifier.py       # LLM-based verification (~310 lines)
│
├── database/
│   ├── __init__.py
│   └── mongo_handler.py          # MongoDB handler with fallback (~500 lines)
│
├── dashboard/
│   ├── __init__.py
│   └── app.py                    # 6-page Streamlit dashboard (~400 lines)
│
├── utils/
│   ├── __init__.py
│   └── helpers.py                # Shared utility functions (~220 lines)
│
├── data/
│   ├── __init__.py
│   ├── output/                   # Pipeline output (JSON, CSV)
│   └── sample/
│       ├── __init__.py
│       └── generate_synthetic.py # Synthetic data generator (~350 lines)
│
└── tests/
    └── __init__.py
```

---

## 4. Module Documentation

### 4.1 `config.py` — Central Configuration

Contains all configurable parameters organized in 12 sections:

| Section | Key Constants |
|---------|--------------|
| Tor Settings | `USE_TOR`, `TOR_SOCKS_HOST`, `TOR_SOCKS_PORT` (9050) |
| MongoDB | `MONGO_URI`, `MONGO_DB_NAME`, 5 collection names |
| Crawl Params | `SEED_URLS`, `MAX_PAGES` (100), `MAX_CRAWL_DEPTH` (3), `CRAWL_DELAY` (2s) |
| Identifier Patterns | 7 compiled regex patterns for each identifier type |
| Crime Categories | 9 categories with keyword lists |
| ML Hyperparameters | Settings for RF, SVM, LR, NB |
| LLM Settings | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` |
| Prompt Templates | `CLASSIFICATION_PROMPT`, `VERIFICATION_PROMPT` |
| Jaccard | `JACCARD_THRESHOLD = 0.77` |
| Logging | `setup_logging()` function |

### 4.2 `crawler/tor_crawler.py` — BFS Tor Crawler

**Class:** `TorCrawler`

**Key Methods:**

| Method | Description |
|--------|-------------|
| `crawl()` | Main BFS loop — iterates through seed URLs using a deque queue |
| `crawl_single(url)` | Crawl a single URL and return results |
| `test_tor_connection()` | Verify Tor SOCKS5 proxy is reachable |
| `_fetch_page(url)` | HTTP GET through Tor proxy with retry logic |
| `_extract_onion_links(html, base)` | Extract .onion links from `<a>` tags + regex |
| `_is_valid_onion_url(url)` | Validate .onion URL format |
| `_normalize_url(url)` | Normalize for deduplication |

**BFS Algorithm:**
```
queue = deque(SEED_URLS)
visited = set()

while queue and len(visited) < MAX_PAGES:
    url = queue.popleft()
    if url in visited:
        continue
    visited.add(url)
    html = fetch_page(url)
    store_page(url, html)
    for link in extract_links(html):
        if link not in visited and depth < MAX_DEPTH:
            queue.append(link)
```

### 4.3 `extractor/identifier_extractor.py` — Identifier Extraction

**Class:** `IdentifierExtractor`

Extracts 7 identifier types using compiled regex patterns from `config.py`:

| Type | Regex Pattern Summary | Validation |
|------|----------------------|------------|
| Email | `[\w.+-]+@[\w-]+\.[\w.-]+` | Domain check |
| Bitcoin | `[13][a-km-zA-HJ-NP-Z1-9]{25,34}` or `bc1q...` | Base58 checksum |
| Monero | `4[0-9AB][1-9A-HJ-NP-Za-km-z]{93}` | Length + prefix |
| Telegram | `@[A-Za-z0-9_]{5,32}` or `t.me/...` | Min length |
| Twitter/X | `@[A-Za-z0-9_]{1,15}` | Max 15 chars |
| PGP Key | `-----BEGIN PGP PUBLIC KEY-----` block | Block format |
| Tox ID | `[0-9A-Fa-f]{76}` | Hex length |

**Additional extraction:** `_extract_href_identifiers()` parses `mailto:`, `bitcoin:`, and `t.me/` links from HTML `<a>` tags.

### 4.4 `preprocessing/preprocessor.py` — Text Preprocessing

**Class:** `Preprocessor`

**Pipeline:** `preprocess(text, is_html=True)`
1. `strip_html()` — Remove HTML tags via BeautifulSoup
2. `remove_urls()` — Strip URLs
3. `remove_special_chars()` — Keep alphanumeric + spaces
4. `tokenize()` — Split into tokens
5. Stopword removal — NLTK English + dark-web noise words (embedded, no dependency)
6. Optional stemming — Simple suffix stripping
7. Rejoin tokens with spaces

### 4.5 `classifier/ml_classifier.py` — ML Classification

**Class:** `MLClassifier`

**TF-IDF Vectorizer Configuration:**
- `max_features=10000`
- `sublinear_tf=True` (logarithmic TF scaling)
- `min_df=2`, `max_df=0.95`
- `ngram_range=(1, 2)` (unigrams + bigrams)

**4 ML Models:**

| Model | Implementation | Key Config |
|-------|---------------|------------|
| Random Forest | `RandomForestClassifier` | `n_estimators=100`, `max_depth=50` |
| SVM | `LinearSVC` + `CalibratedClassifierCV` | `C=1.0`, `max_iter=10000` |
| Logistic Regression | `LogisticRegression` | `C=1.0`, `max_iter=1000` |
| Naive Bayes | `MultinomialNB` | `alpha=0.1` |

**Training Flow:**
1. Preprocess all texts
2. Fit TF-IDF vectorizer
3. Train/test split (80/20)
4. Train all 4 models
5. Evaluate accuracy on test set
6. Select best-performing model
7. Fallback: `_keyword_classify()` using `CATEGORY_KEYWORDS`

### 4.6 `classifier/agentic_classifier.py` — Agentic AI Classification

**Class:** `AgenticClassifier`

Uses LLMs (Anthropic Claude or Groq) as intelligent classification agents:

1. Build structured prompt using `CLASSIFICATION_PROMPT` template
2. Send to LLM API with text truncated to 3000 chars
3. Parse response: try JSON first, then line-by-line extraction
4. Extract: category, confidence (0-1), reasoning, evidence
5. Fallback: keyword-based classification if no API key

### 4.7 `knowledge_graph/graph_builder.py` — Knowledge Graph

**Class:** `KnowledgeGraphBuilder`

**Graph Structure:**
- **Domain nodes** (type="domain"): `.onion` addresses
- **Identifier nodes** (type="identifier"): Keyed as `"type:value"`
- **Edges**: `"found_on"` relationship between identifiers and domains

**Centrality Metrics:**
- **Degree centrality**: How connected a node is
- **Betweenness centrality**: How much a node bridges different parts
- **PageRank**: Importance based on link structure

**Exports:** D3.js JSON format, GEXF (Gephi), GraphML

### 4.8 `clustering/union_find.py` — Disjoint Set Union

**Class:** `UnionFind`

**Operations:**
- `find(x)`: Path compression (iterative) — O(α(n))
- `union(x, y)`: Union by rank — O(α(n))
- `connected(x, y)`: Same-set check
- `get_clusters()`: Extract all clusters

### 4.9 `clustering/organization_detector.py` — Organization Detection

**Class:** `OrganizationDetector`

**Multi-Signal Detection Pipeline:**
1. **Cluster by shared identifiers** (primary signal): Union-Find merging when same identifier found on 2+ domains
2. **Cluster by HTML similarity** (secondary signal): Jaccard coefficient on k-shingles (k=5), threshold ≥ 0.77
3. **Annotate** with shared identifiers, crime categories
4. **Compute confidence**: 60% identifier count + 30% category consistency + 10% size factor

**Jaccard Similarity:**
```
J(A, B) = |A ∩ B| / |A ∪ B|

Where A, B are sets of character 5-shingles from preprocessed HTML.
Threshold: 0.77 (from survey paper — high enough to avoid false
positives from common dark web templates).
```

### 4.10 `verification/agentic_verifier.py` — LLM Verification

**Class:** `AgenticVerifier`

**Verdicts:** CONFIRMED, REJECTED, UNCERTAIN

**Rule-Based Fallback Logic:**
- ≥3 shared identifiers + ≤10 members → CONFIRMED
- 1-2 shared identifiers + ≤5 members → UNCERTAIN
- 0 shared identifiers or >20 members → REJECTED
- Penalties: diverse categories, Bitcoin-only links, large clusters

### 4.11 `database/mongo_handler.py` — Database Handler

**Class:** `MongoHandler`

5 collections with in-memory `dict` fallback when MongoDB is unavailable:

| Collection | Key Methods |
|-----------|-------------|
| `crawled_pages` | `store_page()`, `get_all_pages()` |
| `identifiers` | `store_identifier()`, `store_identifiers_bulk()`, `get_shared_identifiers()` |
| `classifications` | `store_classification()`, `get_category_distribution()` |
| `graph_data` | `store_edge()`, `store_edges_bulk()` |
| `organizations` | `store_organization()`, `get_all_organizations()` |

### 4.12 `dashboard/app.py` — Streamlit Dashboard

6 interactive pages:

| Page | Features |
|------|----------|
| Overview | Pipeline stats, architecture diagram, DB status |
| Crawler | Pages table, domain list, BFS depth distribution |
| Identifiers | Type distribution (pie/bar), cross-domain identifiers, filter |
| Classification | Category distribution, confidence histogram, model usage |
| Knowledge Graph | Interactive Plotly graph visualization, centrality metrics |
| Organizations | Organization cards with members/identifiers/verification, size distribution |

---

## 5. Data Flow

```
Seed URLs
    │
    ▼
[Tor BFS Crawler] ──→ crawled_pages (URL, HTML, domain, depth)
    │
    ▼
[Identifier Extractor] ──→ identifiers (type, value, source_domain)
    │
    ▼
[Preprocessor] ──→ clean text tokens
    │
    ▼
[ML Classifier + Agentic AI] ──→ classifications (category, confidence)
    │
    ▼
[Knowledge Graph Builder] ──→ graph_data (edges: identifier → domain)
    │
    ▼
[Union-Find + Jaccard] ──→ organizations (members, shared IDs, confidence)
    │
    ▼
[Agentic Verifier] ──→ verified organizations (verdict, reasoning)
    │
    ▼
[Dashboard] ──→ Interactive visualization
```

---

## 6. Installation & Setup

### Prerequisites
- Python 3.10+
- MongoDB (optional — falls back to in-memory)
- Tor (optional — `USE_TOR=false` by default)

### Installation

```bash
# Clone or extract the project
cd dark_web_project

# Install dependencies
pip install -r requirements.txt

# (Optional) Set up MongoDB
# sudo systemctl start mongod

# (Optional) Configure Tor
# sudo apt install tor
# sudo systemctl start tor
# export USE_TOR=true

# (Optional) Configure LLM for agentic classification
# export LLM_PROVIDER=anthropic
# export LLM_API_KEY=your_api_key
# export LLM_MODEL=claude-sonnet-4-20250514
```

### Quick Start

```bash
# Run with synthetic data (no Tor needed)
python run_pipeline.py --synthetic

# Launch dashboard
streamlit run dashboard/app.py

# Validate configuration
python run_pipeline.py --validate
```

---

## 7. Usage Guide

### Running the Pipeline

```bash
# Full pipeline with synthetic data
python run_pipeline.py --synthetic

# Full pipeline with Tor crawling
export USE_TOR=true
python run_pipeline.py

# Individual stages
python run_pipeline.py --stage crawl
python run_pipeline.py --stage extract
python run_pipeline.py --stage classify
python run_pipeline.py --stage graph
python run_pipeline.py --stage cluster
python run_pipeline.py --stage verify
python run_pipeline.py --stage export

# Clear database and re-run
python run_pipeline.py --clear --synthetic
```

### Generating Synthetic Data

```bash
python data/sample/generate_synthetic.py
```

This creates 30 pages across 15 domains with 3 embedded criminal organizations.

### Launching the Dashboard

```bash
streamlit run dashboard/app.py
# Opens at http://localhost:8501
```

### Testing Individual Modules

Each module has a `if __name__ == "__main__"` test block:

```bash
python crawler/tor_crawler.py
python extractor/identifier_extractor.py
python preprocessing/preprocessor.py
python classifier/ml_classifier.py
python knowledge_graph/graph_builder.py
python clustering/union_find.py
python clustering/organization_detector.py
python verification/agentic_verifier.py
```

---

## 8. Database Schema

### Collection: `crawled_pages`
```json
{
    "url": "http://market1.onion/",
    "domain": "market1.onion",
    "html": "<html>...</html>",
    "depth": 0,
    "status_code": 200,
    "links_found": ["http://market1.onion/products"],
    "crawled_at": "2025-01-01T00:00:00Z"
}
```

### Collection: `identifiers`
```json
{
    "type": "email",
    "value": "vendor@proton.me",
    "source_url": "http://market1.onion/",
    "source_domain": "market1.onion",
    "context": "vendor",
    "extracted_at": "2025-01-01T00:00:00Z"
}
```

### Collection: `classifications`
```json
{
    "url": "http://market1.onion/",
    "category": "Drugs",
    "confidence": 0.92,
    "model": "random_forest",
    "reasoning": "Keywords: drugs, shipping, escrow",
    "classified_at": "2025-01-01T00:00:00Z"
}
```

### Collection: `graph_data`
```json
{
    "source": "email:vendor@proton.me",
    "target": "market1.onion",
    "edge_type": "found_on",
    "source_url": "http://market1.onion/"
}
```

### Collection: `organizations`
```json
{
    "org_id": "ORG-0001",
    "member_domains": ["market1.onion", "market2.onion", "market3.onion"],
    "num_members": 3,
    "shared_identifiers": [
        {"type": "email", "value": "vendor@proton.me", "num_domains": 3}
    ],
    "num_shared_identifiers": 1,
    "crime_categories": ["Drugs"],
    "primary_category": "Drugs",
    "confidence": 0.85,
    "verification": {
        "verdict": "CONFIRMED",
        "adjusted_confidence": 0.90,
        "reasoning": "Strong identifier overlap across consistent category",
        "red_flags": [],
        "model": "rule_based_fallback"
    },
    "detected_at": "2025-01-01T00:00:00Z"
}
```

---

## 9. Algorithms & Techniques

### 9.1 BFS (Breadth-First Search) Crawling
- Uses `collections.deque` for FIFO queue
- Tracks visited URLs with `set` for O(1) lookup
- Respects `MAX_PAGES`, `MAX_CRAWL_DEPTH`, and `CRAWL_DELAY`
- Rate limiting between requests

### 9.2 TF-IDF Vectorization
- **Term Frequency**: Sublinear scaling `1 + log(tf)` reduces dominance of frequent terms
- **Inverse Document Frequency**: Downweights terms appearing in many documents
- **N-grams**: Unigrams + bigrams capture phrases like "credit card"

### 9.3 Union-Find (Disjoint Set Union)
- **Path compression**: Every node points directly to root after `find()`
- **Union by rank**: Shorter tree attaches under taller tree's root
- **Amortized complexity**: O(α(n)) per operation (inverse Ackermann — nearly constant)

### 9.4 Jaccard Similarity with Character Shingles
- **K-shingles (k=5)**: Overlapping 5-character substrings
- **Similarity**: `|A ∩ B| / |A ∪ B|`
- **Threshold**: 0.77 (high precision for template detection)

### 9.5 Graph Centrality Metrics
- **Degree centrality**: `C_D(v) = deg(v) / (n-1)`
- **Betweenness centrality**: Fraction of shortest paths through node
- **PageRank**: Iterative importance propagation (damping factor 0.85)

### 9.6 Confidence Scoring
```
confidence = id_confidence * 0.6 + category_consistency * 0.3 + size_factor * 0.1

Where:
  id_confidence:        Based on number of shared identifiers (0.30-0.95)
  category_consistency: 1/num_unique_categories (more consistent = higher)
  size_factor:          Penalty for clusters > 10 members (0.8-1.0)
```

---

## 10. Configuration Reference

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `USE_TOR` | `false` | Enable Tor SOCKS5 proxy |
| `TOR_SOCKS_HOST` | `127.0.0.1` | Tor SOCKS5 host |
| `TOR_SOCKS_PORT` | `9050` | Tor SOCKS5 port |
| `MONGO_URI` | `mongodb://localhost:27017` | MongoDB connection URI |
| `MONGO_DB_NAME` | `dark_web_analysis` | Database name |
| `LLM_PROVIDER` | `none` | LLM provider: `anthropic`, `groq`, or `none` |
| `LLM_API_KEY` | _(empty)_ | API key for LLM provider |
| `LLM_MODEL` | varies | Model identifier |

### Key Parameters

| Parameter | Value | Location |
|-----------|-------|----------|
| `MAX_PAGES` | 100 | `config.py` |
| `MAX_CRAWL_DEPTH` | 3 | `config.py` |
| `CRAWL_DELAY` | 2 seconds | `config.py` |
| `REQUEST_TIMEOUT` | 30 seconds | `config.py` |
| `MAX_RETRIES` | 3 | `config.py` |
| `JACCARD_THRESHOLD` | 0.77 | `config.py` |
| `TF-IDF max_features` | 10000 | `ml_classifier.py` |
| `Train/test split` | 80/20 | `ml_classifier.py` |

---

## 11. Testing

### Unit Tests

Each module includes a self-test block (`if __name__ == "__main__"`):

```bash
# Test all modules individually
python -c "
import subprocess, sys
modules = [
    'crawler/tor_crawler.py',
    'extractor/identifier_extractor.py',
    'preprocessing/preprocessor.py',
    'classifier/ml_classifier.py',
    'knowledge_graph/graph_builder.py',
    'clustering/union_find.py',
    'clustering/organization_detector.py',
    'verification/agentic_verifier.py',
    'utils/helpers.py',
]
for m in modules:
    result = subprocess.run([sys.executable, m], capture_output=True, text=True)
    status = 'PASS' if result.returncode == 0 else 'FAIL'
    print(f'  {status}: {m}')
"
```

### Integration Test

```bash
# Full pipeline test with synthetic data
python run_pipeline.py --synthetic --clear
```

---

## 12. Results & Analysis

### Expected Synthetic Data Results

With the synthetic dataset (15 domains, 30 pages):

| Metric | Expected Value |
|--------|---------------|
| Pages crawled | 20-30 |
| Unique identifiers | 25-40 |
| Cross-domain identifiers | 8-12 |
| Organizations detected | 3 |
| Org 1 (Drug network) | 3 domains, 3+ shared IDs |
| Org 2 (Hacker group) | 3 domains, 3+ shared IDs |
| Org 3 (Fraud ring) | 2 domains, 2+ shared IDs |
| Independent domains | 5 (not clustered) |

### Evaluation Metrics

- **Classification accuracy**: Measured via cross-validation on training data
- **Organization detection precision**: True organizations detected / total detected
- **Organization detection recall**: True organizations detected / actual organizations
- **Verification accuracy**: Agreement between LLM and rule-based verdicts

---

## 13. Future Scope

1. **Real-time crawling**: Scheduled Tor crawling with incremental database updates
2. **Advanced NLP**: Transformer-based classification (BERT/RoBERTa fine-tuned on dark web text)
3. **Temporal analysis**: Track organization evolution over time
4. **Image analysis**: Extract text from dark web images (OCR on product photos)
5. **Cryptocurrency tracing**: Follow Bitcoin transaction chains between wallets
6. **Multi-language support**: Classify non-English dark web content
7. **Alert system**: Real-time notifications when new organizations are detected
8. **API endpoint**: REST API for law enforcement integration
9. **Distributed crawling**: Multi-node Tor crawling for scalability
10. **Community detection**: Louvain/Leiden algorithms on the knowledge graph

---

## References

1. Ghosh, S., et al. "Automated Analysis of Dark Web Content." IEEE, 2023.
2. Celestini, A., et al. "Tor Dark Web classification." Applied Soft Computing, 2022.
3. Buntain, C., and Golbeck, J. "Identifying dark web communities." ACM, 2019.
4. Chen, H. "Dark Web: Exploring and Data Mining the Dark Side of the Web." Springer, 2011.
5. Survey Paper — "AI-Driven Dark Web Crawling and Criminal Organization Detection" (Team, 2025).

---

*This documentation was generated as part of the B.E. IT Final Year Project at PVGCOET, Pune.*
*Last updated: December 2026*
