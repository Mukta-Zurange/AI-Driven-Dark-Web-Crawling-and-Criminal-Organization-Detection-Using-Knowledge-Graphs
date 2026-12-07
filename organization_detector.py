"""
clustering/organization_detector.py — Criminal Organization Detection
=======================================================================

Detects criminal organizations by clustering dark web domains using:
    1. Shared identifiers (via Union-Find) — primary signal
    2. HTML similarity (Jaccard coefficient ≥ 0.77) — secondary signal
    3. Shared crime categories — supporting evidence

The core insight: if two .onion domains share the same Bitcoin address
AND have similar page templates, they are almost certainly operated by
the same criminal organization.

Jaccard Similarity:
    J(A, B) = |A ∩ B| / |A ∪ B|
    Where A and B are sets of HTML tokens (shingles) from two pages.
    Threshold: 0.77 (from the survey paper — high enough to avoid
    false positives from common dark web templates).

Output:
    Organizations are stored as clusters with:
        - member_domains: list of .onion domains
        - shared_identifiers: identifiers linking them
        - crime_categories: ML classifications of member pages
        - confidence: overall confidence score
        - html_similarity: pairwise Jaccard scores

Usage:
    from clustering.organization_detector import OrganizationDetector
    detector = OrganizationDetector()
    orgs = detector.detect_organizations(identifiers, pages)
"""

import sys
import os
import hashlib
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import JACCARD_THRESHOLD, setup_logging
from database.mongo_handler import MongoHandler
from clustering.union_find import UnionFind
from preprocessing.preprocessor import Preprocessor

logger = setup_logging("org_detector")


class OrganizationDetector:
    """
    Detects criminal organizations from dark web crawl data.

    Uses a multi-signal approach:
        1. Identifier overlap (strongest signal)
        2. HTML template similarity (supporting signal)
        3. Category consistency (validation)

    Attributes:
        db: MongoHandler for database operations
        uf: UnionFind for domain clustering
        preprocessor: Text preprocessor
        threshold: Jaccard similarity threshold
        organizations: Detected organization list
    """

    def __init__(self, db: MongoHandler = None,
                 jaccard_threshold: float = None):
        """
        Initialize the organization detector.

        Args:
            db: MongoHandler instance
            jaccard_threshold: Similarity threshold (default from config)
        """
        self.db = db or MongoHandler()
        self.uf = UnionFind()
        self.preprocessor = Preprocessor()
        self.threshold = jaccard_threshold or JACCARD_THRESHOLD
        self.organizations: list[dict] = []

    def _compute_shingles(self, text: str, k: int = 5) -> set[str]:
        """
        Compute k-shingles (character n-grams) from text.

        Shingles are overlapping substrings of length k. They capture
        the structure of text better than bag-of-words for detecting
        template similarity.

        Args:
            text: Input text string
            k: Shingle size (default 5)

        Returns:
            Set of k-character shingles
        """
        text = text.lower().strip()
        if len(text) < k:
            return set()
        return {text[i:i + k] for i in range(len(text) - k + 1)}

    def compute_jaccard_similarity(self, text_a: str,
                                     text_b: str,
                                     k: int = 5) -> float:
        """
        Compute Jaccard similarity between two texts using shingles.

        J(A, B) = |A ∩ B| / |A ∪ B|

        Args:
            text_a: First text
            text_b: Second text
            k: Shingle size

        Returns:
            Jaccard coefficient (0.0 to 1.0)
        """
        shingles_a = self._compute_shingles(text_a, k)
        shingles_b = self._compute_shingles(text_b, k)

        if not shingles_a or not shingles_b:
            return 0.0

        intersection = len(shingles_a & shingles_b)
        union = len(shingles_a | shingles_b)

        return intersection / union if union > 0 else 0.0

    def cluster_by_identifiers(self, identifiers: list[dict]) -> dict:
        """
        Cluster domains based on shared identifiers using Union-Find.

        When the same identifier appears on multiple domains:
            union(domain_a, domain_b)

        Args:
            identifiers: List of identifier dicts with source_domain

        Returns:
            Dict mapping domain → cluster members
        """
        # Group identifiers by their value
        id_to_domains: dict[str, set[str]] = defaultdict(set)

        for ident in identifiers:
            key = f"{ident['type']}:{ident['value']}"
            domain = ident.get("source_domain", "")
            if domain:
                id_to_domains[key].add(domain)

        # Union domains that share identifiers
        merge_count = 0
        for id_key, domains in id_to_domains.items():
            domain_list = list(domains)
            for i in range(len(domain_list)):
                for j in range(i + 1, len(domain_list)):
                    if self.uf.union(domain_list[i], domain_list[j]):
                        merge_count += 1
                        logger.debug(
                            f"Merged {domain_list[i]} ↔ {domain_list[j]} "
                            f"via {id_key}"
                        )

        logger.info(
            f"Identifier clustering: {merge_count} merges, "
            f"{self.uf.num_clusters()} clusters"
        )

        return self.uf.get_stats()

    def cluster_by_html_similarity(self, pages: list[dict]) -> int:
        """
        Further cluster domains based on HTML template similarity.

        Compares preprocessed page content between domains using
        Jaccard similarity on character shingles. Domains with
        similarity ≥ threshold are merged.

        This catches organizations that use different identifiers
        but the same website template.

        Args:
            pages: List of page dicts with 'domain' and 'html' keys

        Returns:
            Number of additional merges performed
        """
        # Get one representative page per domain
        domain_pages: dict[str, str] = {}
        for page in pages:
            domain = page.get("domain", "")
            html = page.get("html", "")
            if domain and html and domain not in domain_pages:
                clean = self.preprocessor.preprocess(html, is_html=True)
                domain_pages[domain] = clean

        # Compare all pairs
        domains = list(domain_pages.keys())
        merge_count = 0

        for i in range(len(domains)):
            for j in range(i + 1, len(domains)):
                # Skip if already in the same cluster
                if self.uf.connected(domains[i], domains[j]):
                    continue

                similarity = self.compute_jaccard_similarity(
                    domain_pages[domains[i]],
                    domain_pages[domains[j]],
                )

                if similarity >= self.threshold:
                    self.uf.union(domains[i], domains[j])
                    merge_count += 1
                    logger.info(
                        f"HTML similarity merge: {domains[i]} ↔ "
                        f"{domains[j]} (J={similarity:.3f})"
                    )

        logger.info(
            f"HTML similarity clustering: {merge_count} additional merges"
        )
        return merge_count

    def detect_organizations(self, identifiers: list[dict],
                               pages: list[dict] = None,
                               classifications: dict = None) -> list[dict]:
        """
        Full organization detection pipeline.

        Steps:
            1. Cluster by shared identifiers (primary)
            2. Cluster by HTML similarity (secondary)
            3. Annotate clusters with shared identifiers
            4. Add crime category info from classifications
            5. Compute confidence scores
            6. Store results in database

        Args:
            identifiers: Extracted identifiers from all pages
            pages: Crawled pages (for HTML similarity)
            classifications: Dict of {url: classification_result}

        Returns:
            List of detected organization dicts
        """
        logger.info("=" * 60)
        logger.info("DETECTING CRIMINAL ORGANIZATIONS")
        logger.info(f"  Identifiers: {len(identifiers)}")
        logger.info(f"  Pages: {len(pages) if pages else 0}")
        logger.info(f"  Jaccard threshold: {self.threshold}")
        logger.info("=" * 60)

        # Step 1: Cluster by shared identifiers
        self.cluster_by_identifiers(identifiers)

        # Step 2: Cluster by HTML similarity
        if pages:
            self.cluster_by_html_similarity(pages)

        # Step 3: Build organization objects
        clusters = self.uf.get_clusters_sorted()

        # Group identifiers by domain for quick lookup
        domain_identifiers: dict[str, list[dict]] = defaultdict(list)
        for ident in identifiers:
            domain = ident.get("source_domain", "")
            if domain:
                domain_identifiers[domain].append(ident)

        self.organizations = []
        org_id = 0

        for cluster in clusters:
            # Skip singletons (not an organization)
            if len(cluster) < 2:
                continue

            org_id += 1
            members = sorted(cluster)

            # Find shared identifiers between members
            shared = self._find_shared_identifiers(
                members, domain_identifiers
            )

            # Get crime categories
            categories = []
            if classifications:
                for domain in members:
                    for url, clf_result in classifications.items():
                        if domain in url:
                            categories.append(
                                clf_result.get("category", "Unknown")
                            )

            # Compute confidence
            confidence = self._compute_confidence(
                len(members), len(shared), categories
            )

            org = {
                "org_id": f"ORG-{org_id:04d}",
                "member_domains": members,
                "num_members": len(members),
                "shared_identifiers": shared,
                "num_shared_identifiers": len(shared),
                "crime_categories": list(set(categories)) if categories else [],
                "primary_category": (
                    max(set(categories), key=categories.count)
                    if categories else "Unknown"
                ),
                "confidence": round(confidence, 4),
                "detected_at": datetime.now(timezone.utc).isoformat(),
            }

            self.organizations.append(org)

            # Store in database
            self.db.store_organization(
                cluster_id=org["org_id"],
                domains=org["member_domains"],
                shared_identifiers=org["shared_identifiers"],
                confidence=org["confidence"],
                crime_categories=org["crime_categories"],
            )

            logger.info(
                f"  {org['org_id']}: {len(members)} domains, "
                f"{len(shared)} shared IDs, "
                f"confidence={confidence:.2f}"
            )

        logger.info("=" * 60)
        logger.info(f"DETECTED {len(self.organizations)} ORGANIZATIONS")
        logger.info("=" * 60)

        return self.organizations

    def _find_shared_identifiers(self, domains: list[str],
                                   domain_identifiers: dict) -> list[dict]:
        """
        Find identifiers shared between domains in a cluster.

        Args:
            domains: List of domain strings
            domain_identifiers: Dict mapping domain → identifier list

        Returns:
            List of shared identifier dicts
        """
        # Count identifier appearances across domains
        id_domains: dict[str, set[str]] = defaultdict(set)
        id_info: dict[str, dict] = {}

        for domain in domains:
            for ident in domain_identifiers.get(domain, []):
                key = f"{ident['type']}:{ident['value']}"
                id_domains[key].add(domain)
                id_info[key] = {
                    "type": ident["type"],
                    "value": ident["value"],
                }

        # Only return identifiers found on 2+ domains
        shared = []
        for key, domains_found in id_domains.items():
            if len(domains_found) >= 2:
                info = id_info[key]
                shared.append({
                    "type": info["type"],
                    "value": info["value"],
                    "found_on_domains": sorted(domains_found),
                    "num_domains": len(domains_found),
                })

        return shared

    def _compute_confidence(self, num_members: int,
                              num_shared: int,
                              categories: list[str]) -> float:
        """
        Compute confidence score for an organization detection.

        Factors:
            - Number of shared identifiers (more = higher confidence)
            - Category consistency (same category = higher confidence)
            - Organization size (very large clusters may be false positives)

        Args:
            num_members: Number of member domains
            num_shared: Number of shared identifiers
            categories: Crime category labels

        Returns:
            Confidence score (0.0 to 1.0)
        """
        # Base confidence from shared identifiers
        if num_shared >= 5:
            id_confidence = 0.95
        elif num_shared >= 3:
            id_confidence = 0.85
        elif num_shared >= 2:
            id_confidence = 0.70
        elif num_shared >= 1:
            id_confidence = 0.55
        else:
            id_confidence = 0.30

        # Category consistency bonus
        if categories:
            unique_cats = set(categories)
            consistency = 1.0 / len(unique_cats)
        else:
            consistency = 0.5

        # Size penalty for very large clusters (may be false positives)
        if num_members > 20:
            size_factor = 0.8
        elif num_members > 10:
            size_factor = 0.9
        else:
            size_factor = 1.0

        confidence = id_confidence * 0.6 + consistency * 0.3 + size_factor * 0.1
        return min(1.0, confidence)

    def get_stats(self) -> dict:
        """Get organization detection statistics."""
        return {
            "num_organizations": len(self.organizations),
            "total_members": sum(
                o["num_members"] for o in self.organizations
            ),
            "avg_org_size": round(
                sum(o["num_members"] for o in self.organizations) /
                max(len(self.organizations), 1), 2
            ),
            "union_find_stats": self.uf.get_stats(),
        }


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing OrganizationDetector...")
    detector = OrganizationDetector()

    # Test Jaccard similarity
    text_a = "welcome to the dark market buy drugs here secure shipping"
    text_b = "welcome to the dark market buy weapons here secure shipping"
    text_c = "completely different forum about hacking tutorials"

    j_ab = detector.compute_jaccard_similarity(text_a, text_b)
    j_ac = detector.compute_jaccard_similarity(text_a, text_c)
    print(f"  Jaccard(market_a, market_b): {j_ab:.3f}")
    print(f"  Jaccard(market_a, forum_c):  {j_ac:.3f}")

    # Test organization detection
    test_identifiers = [
        {"type": "email", "value": "boss@proton.me",
         "source_domain": "market1.onion"},
        {"type": "email", "value": "boss@proton.me",
         "source_domain": "market2.onion"},
        {"type": "bitcoin", "value": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
         "source_domain": "market1.onion"},
        {"type": "bitcoin", "value": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
         "source_domain": "market3.onion"},
        {"type": "telegram", "value": "@separate_vendor",
         "source_domain": "forum1.onion"},
    ]

    orgs = detector.detect_organizations(test_identifiers)
    print(f"  Detected {len(orgs)} organizations:")
    for org in orgs:
        print(f"    {org['org_id']}: {org['member_domains']} "
              f"(confidence={org['confidence']:.2f})")

    print("  OrganizationDetector OK!")
