"""
database/mongo_handler.py — MongoDB Database Handler
=====================================================

Manages ALL database operations for the 5 MongoDB collections:
    1. crawled_pages    — Raw HTML from crawled .onion sites
    2. identifiers      — Extracted identifiers (7 types)
    3. classifications  — ML + Agentic AI classification results
    4. graph_data       — Knowledge graph edges
    5. organizations    — Detected criminal organizations

Every other module uses this handler for data persistence.
No other module talks to MongoDB directly.

Usage:
    from database.mongo_handler import MongoHandler
    db = MongoHandler()
    db.store_page(url, html, domain, depth)
    pages = db.get_all_pages()
"""

import sys
import os
from datetime import datetime, timezone
from typing import Any

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    MONGO_URI, MONGO_DB_NAME, COLLECTIONS, MONGO_INDEXES, setup_logging
)

logger = setup_logging("database")


class MongoHandler:
    """
    Central database handler for all MongoDB operations.

    Attributes:
        client: PyMongo client connection
        db: Database instance
        pages: crawled_pages collection
        identifiers: identifiers collection
        classifications: classifications collection
        graph_data: graph_data collection
        organizations: organizations collection
    """

    def __init__(self, uri: str = None, db_name: str = None):
        """
        Initialize MongoDB connection and collections.

        Args:
            uri: MongoDB connection string (default: from config)
            db_name: Database name (default: from config)
        """
        try:
            from pymongo import MongoClient
            self.client = MongoClient(uri or MONGO_URI, serverSelectionTimeoutMS=5000)
            # Test connection
            self.client.admin.command("ping")
            self.db = self.client[db_name or MONGO_DB_NAME]
            logger.info(f"Connected to MongoDB: {db_name or MONGO_DB_NAME}")
        except ImportError:
            logger.warning("pymongo not installed. Using in-memory fallback.")
            self.client = None
            self.db = None
        except Exception as e:
            logger.warning(f"MongoDB connection failed: {e}. Using in-memory fallback.")
            self.client = None
            self.db = None

        # Set up collections (or in-memory dicts as fallback)
        if self.db is not None:
            self.pages = self.db[COLLECTIONS["pages"]]
            self.identifiers = self.db[COLLECTIONS["identifiers"]]
            self.classifications = self.db[COLLECTIONS["classifications"]]
            self.graph_data = self.db[COLLECTIONS["graph_data"]]
            self.organizations = self.db[COLLECTIONS["organizations"]]
            self._create_indexes()
        else:
            # In-memory fallback for testing without MongoDB
            self._memory_store = {
                "pages": [],
                "identifiers": [],
                "classifications": [],
                "graph_data": [],
                "organizations": [],
            }
            self.pages = None
            self.identifiers = None
            self.classifications = None
            self.graph_data = None
            self.organizations = None
            logger.info("Using in-memory storage (no MongoDB)")

    def _create_indexes(self):
        """Create MongoDB indexes for query performance."""
        try:
            for coll_name, indexes in MONGO_INDEXES.items():
                collection = self.db[coll_name]
                for field, direction in indexes:
                    collection.create_index([(field, direction)])
            logger.debug("MongoDB indexes created/verified")
        except Exception as e:
            logger.warning(f"Index creation failed: {e}")

    @property
    def is_connected(self) -> bool:
        """Check if MongoDB is connected."""
        return self.db is not None

    # =========================================================================
    # CRAWLED PAGES OPERATIONS
    # =========================================================================

    def store_page(self, url: str, html: str, domain: str,
                   depth: int, links_found: list = None,
                   status_code: int = 200) -> str:
        """
        Store a crawled page in the database.

        Args:
            url: Full URL of the crawled page
            html: Raw HTML content
            domain: Base .onion domain
            depth: BFS depth at which this page was found
            links_found: List of outbound .onion links discovered
            status_code: HTTP status code

        Returns:
            Inserted document ID as string
        """
        doc = {
            "url": url,
            "html": html,
            "domain": domain,
            "crawl_depth": depth,
            "links_found": links_found or [],
            "status_code": status_code,
            "page_size": len(html),
            "timestamp": datetime.now(timezone.utc),
        }

        if self.is_connected:
            # Upsert: update if URL exists, insert if not
            result = self.pages.update_one(
                {"url": url}, {"$set": doc}, upsert=True
            )
            doc_id = str(result.upserted_id or "updated")
            logger.debug(f"Stored page: {url[:60]}... (depth={depth})")
            return doc_id
        else:
            # In-memory fallback
            # Remove existing entry with same URL
            self._memory_store["pages"] = [
                p for p in self._memory_store["pages"] if p["url"] != url
            ]
            self._memory_store["pages"].append(doc)
            return "memory"

    def get_page(self, url: str) -> dict | None:
        """Get a single page by URL."""
        if self.is_connected:
            return self.pages.find_one({"url": url}, {"_id": 0})
        else:
            for p in self._memory_store["pages"]:
                if p["url"] == url:
                    return p
            return None

    def get_all_pages(self, limit: int = 0) -> list[dict]:
        """
        Get all crawled pages.

        Args:
            limit: Maximum pages to return (0 = all)

        Returns:
            List of page documents
        """
        if self.is_connected:
            cursor = self.pages.find({}, {"_id": 0})
            if limit > 0:
                cursor = cursor.limit(limit)
            return list(cursor)
        else:
            data = self._memory_store["pages"]
            return data[:limit] if limit > 0 else data

    def get_uncrawled_urls(self, urls: list[str]) -> list[str]:
        """Return URLs from the list that haven't been crawled yet."""
        if self.is_connected:
            existing = set(
                doc["url"] for doc in self.pages.find(
                    {"url": {"$in": urls}}, {"url": 1}
                )
            )
        else:
            existing = {p["url"] for p in self._memory_store["pages"]}
        return [u for u in urls if u not in existing]

    def page_exists(self, url: str) -> bool:
        """Check if a URL has already been crawled."""
        if self.is_connected:
            return self.pages.count_documents({"url": url}) > 0
        else:
            return any(p["url"] == url for p in self._memory_store["pages"])

    def get_page_count(self) -> int:
        """Get total number of crawled pages."""
        if self.is_connected:
            return self.pages.count_documents({})
        return len(self._memory_store["pages"])

    def get_pages_by_domain(self, domain: str) -> list[dict]:
        """Get all pages belonging to a specific domain."""
        if self.is_connected:
            return list(self.pages.find({"domain": domain}, {"_id": 0}))
        return [p for p in self._memory_store["pages"] if p["domain"] == domain]

    # =========================================================================
    # IDENTIFIERS OPERATIONS
    # =========================================================================

    def store_identifier(self, page_url: str, id_type: str,
                         value: str, normalized: str,
                         domain: str) -> str:
        """
        Store an extracted identifier.

        Args:
            page_url: URL of the page where identifier was found
            id_type: Type of identifier (email, bitcoin, telegram, etc.)
            value: Raw extracted value
            normalized: Normalized value (lowercase, trimmed)
            domain: Domain the page belongs to

        Returns:
            Inserted document ID
        """
        doc = {
            "page_url": page_url,
            "type": id_type,
            "value": value,
            "normalized": normalized,
            "domain": domain,
            "timestamp": datetime.now(timezone.utc),
        }

        if self.is_connected:
            # Avoid duplicates: same identifier on same page
            result = self.identifiers.update_one(
                {"page_url": page_url, "type": id_type, "normalized": normalized},
                {"$set": doc},
                upsert=True,
            )
            return str(result.upserted_id or "updated")
        else:
            # Check for duplicates in memory
            exists = any(
                i["page_url"] == page_url and i["type"] == id_type
                and i["normalized"] == normalized
                for i in self._memory_store["identifiers"]
            )
            if not exists:
                self._memory_store["identifiers"].append(doc)
            return "memory"

    def store_identifiers_bulk(self, identifiers: list[dict]) -> int:
        """
        Store multiple identifiers at once.

        Args:
            identifiers: List of identifier dicts with keys:
                page_url, type, value, normalized, domain

        Returns:
            Number of identifiers stored
        """
        if not identifiers:
            return 0

        for ident in identifiers:
            ident["timestamp"] = datetime.now(timezone.utc)

        if self.is_connected:
            from pymongo import UpdateOne
            ops = [
                UpdateOne(
                    {
                        "page_url": i.get("page_url", i.get("source_url", "")),
                        "type": i["type"],
                        "normalized": i.get("normalized", i["value"].lower().strip()),
                    },
                    {"$set": i},
                    upsert=True,
                )
                for i in identifiers
            ]
            result = self.identifiers.bulk_write(ops)
            count = result.upserted_count + result.modified_count
            logger.info(f"Stored {count} identifiers (bulk)")
            return count
        else:
            count = 0
            for i in identifiers:
                page = i.get("page_url", i.get("source_url", ""))
                norm = i.get("normalized", i["value"].lower().strip())
                exists = any(
                    x.get("page_url", x.get("source_url", "")) == page
                    and x["type"] == i["type"]
                    and x.get("normalized", x["value"].lower().strip()) == norm
                    for x in self._memory_store["identifiers"]
                )
                if not exists:
                    self._memory_store["identifiers"].append(i)
                    count += 1
            return count

    def get_identifiers_by_page(self, page_url: str) -> list[dict]:
        """Get all identifiers found on a specific page."""
        if self.is_connected:
            return list(self.identifiers.find(
                {"page_url": page_url}, {"_id": 0}
            ))
        return [
            i for i in self._memory_store["identifiers"]
            if i["page_url"] == page_url
        ]

    def get_identifiers_by_type(self, id_type: str) -> list[dict]:
        """Get all identifiers of a specific type."""
        if self.is_connected:
            return list(self.identifiers.find({"type": id_type}, {"_id": 0}))
        return [
            i for i in self._memory_store["identifiers"] if i["type"] == id_type
        ]

    def get_identifiers_by_value(self, value: str) -> list[dict]:
        """Find all pages sharing a specific identifier value."""
        if self.is_connected:
            return list(self.identifiers.find(
                {"normalized": value.lower().strip()}, {"_id": 0}
            ))
        norm = value.lower().strip()
        return [
            i for i in self._memory_store["identifiers"]
            if i["normalized"] == norm
        ]

    def get_all_identifiers(self) -> list[dict]:
        """Get all identifiers."""
        if self.is_connected:
            return list(self.identifiers.find({}, {"_id": 0}))
        return self._memory_store["identifiers"]

    def get_identifier_count(self) -> int:
        """Get total number of identifiers."""
        if self.is_connected:
            return self.identifiers.count_documents({})
        return len(self._memory_store["identifiers"])

    def get_shared_identifiers(self) -> list[dict]:
        """
        Find identifiers that appear on multiple domains.
        These are the cross-domain links that form the knowledge graph.

        Returns:
            List of dicts: {normalized, type, domains: [list of domains]}
        """
        if self.is_connected:
            pipeline = [
                {"$group": {
                    "_id": {"normalized": "$normalized", "type": "$type"},
                    "domains": {"$addToSet": "$domain"},
                    "count": {"$sum": 1},
                }},
                {"$match": {"count": {"$gt": 1}}},
                {"$project": {
                    "_id": 0,
                    "normalized": "$_id.normalized",
                    "type": "$_id.type",
                    "domains": 1,
                    "count": 1,
                }},
                {"$sort": {"count": -1}},
            ]
            return list(self.identifiers.aggregate(pipeline))
        else:
            # In-memory aggregation
            from collections import defaultdict
            groups = defaultdict(set)
            for i in self._memory_store["identifiers"]:
                key = (i["normalized"], i["type"])
                groups[key].add(i["domain"])
            results = []
            for (norm, itype), domains in groups.items():
                if len(domains) > 1:
                    results.append({
                        "normalized": norm,
                        "type": itype,
                        "domains": list(domains),
                        "count": len(domains),
                    })
            return sorted(results, key=lambda x: x["count"], reverse=True)

    # =========================================================================
    # CLASSIFICATIONS OPERATIONS
    # =========================================================================

    def store_classification(self, page_url: str = None, domain: str = None,
                             ml_label: str = None, ml_confidence: float = None,
                             ml_model: str = None,
                             agentic_label: str = None,
                             agentic_confidence: float = None,
                             agentic_reasoning: str = None,
                             # Aliases used by run_pipeline.py
                             url: str = None, category: str = None,
                             confidence: float = None, model: str = None,
                             reasoning: str = None) -> str:
        """
        Store classification results for a page.

        Accepts both detailed (ml_label/agentic_label) and simplified
        (category/confidence/model) keyword arguments.

        Returns:
            Inserted document ID
        """
        # Resolve aliases
        page_url = page_url or url or ""
        domain = domain or ""
        if not domain and page_url:
            from utils.helpers import extract_domain
            domain = extract_domain(page_url)

        # Simplified API: category/confidence/model map to final_*
        if category:
            ml_label = ml_label or category
            ml_confidence = ml_confidence if ml_confidence is not None else confidence
            ml_model = ml_model or model

        doc = {
            "page_url": page_url,
            "domain": domain,
            "timestamp": datetime.now(timezone.utc),
        }

        if ml_label:
            doc["ml_label"] = ml_label
            doc["ml_confidence"] = ml_confidence
            doc["ml_model"] = ml_model

        if agentic_label:
            doc["agentic_label"] = agentic_label
            doc["agentic_confidence"] = agentic_confidence
            doc["agentic_reasoning"] = agentic_reasoning

        if reasoning:
            doc["reasoning"] = reasoning

        # Determine final label (agentic takes priority if available)
        doc["final_label"] = agentic_label or ml_label or category
        doc["final_confidence"] = agentic_confidence or ml_confidence or confidence

        if self.is_connected:
            result = self.classifications.update_one(
                {"page_url": page_url}, {"$set": doc}, upsert=True
            )
            return str(result.upserted_id or "updated")
        else:
            self._memory_store["classifications"] = [
                c for c in self._memory_store["classifications"]
                if c["page_url"] != page_url
            ]
            self._memory_store["classifications"].append(doc)
            return "memory"

    def get_classification(self, page_url: str) -> dict | None:
        """Get classification for a specific page."""
        if self.is_connected:
            return self.classifications.find_one(
                {"page_url": page_url}, {"_id": 0}
            )
        for c in self._memory_store["classifications"]:
            if c["page_url"] == page_url:
                return c
        return None

    def get_all_classifications(self) -> list[dict]:
        """Get all classifications."""
        if self.is_connected:
            return list(self.classifications.find({}, {"_id": 0}))
        return self._memory_store["classifications"]

    def get_category_distribution(self) -> dict[str, int]:
        """Get count of pages in each crime category."""
        if self.is_connected:
            pipeline = [
                {"$group": {"_id": "$final_label", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
            ]
            results = self.classifications.aggregate(pipeline)
            return {r["_id"]: r["count"] for r in results if r["_id"]}
        else:
            from collections import Counter
            labels = [
                c.get("final_label")
                for c in self._memory_store["classifications"]
                if c.get("final_label")
            ]
            return dict(Counter(labels).most_common())

    # =========================================================================
    # GRAPH DATA OPERATIONS
    # =========================================================================

    def store_edge(self, source: str, target: str, edge_type: str,
                   weight: float = 1.0, metadata: dict = None) -> str:
        """
        Store a knowledge graph edge.

        Args:
            source: Source node (domain or identifier)
            target: Target node (domain or identifier)
            edge_type: Type of relationship
            weight: Edge weight
            metadata: Additional edge attributes
        """
        doc = {
            "source": source,
            "target": target,
            "edge_type": edge_type,
            "weight": weight,
            "metadata": metadata or {},
            "timestamp": datetime.now(timezone.utc),
        }

        if self.is_connected:
            result = self.graph_data.update_one(
                {"source": source, "target": target, "edge_type": edge_type},
                {"$set": doc},
                upsert=True,
            )
            return str(result.upserted_id or "updated")
        else:
            self._memory_store["graph_data"].append(doc)
            return "memory"

    def store_edges_bulk(self, edges: list[dict]) -> int:
        """Store multiple graph edges at once."""
        if not edges:
            return 0

        if self.is_connected:
            from pymongo import UpdateOne
            ops = [
                UpdateOne(
                    {"source": e["source"], "target": e["target"],
                     "edge_type": e["edge_type"]},
                    {"$set": {**e, "timestamp": datetime.now(timezone.utc)}},
                    upsert=True,
                )
                for e in edges
            ]
            result = self.graph_data.bulk_write(ops)
            return result.upserted_count + result.modified_count
        else:
            self._memory_store["graph_data"].extend(edges)
            return len(edges)

    def get_all_edges(self) -> list[dict]:
        """Get all graph edges."""
        if self.is_connected:
            return list(self.graph_data.find({}, {"_id": 0}))
        return self._memory_store["graph_data"]

    # =========================================================================
    # ORGANIZATIONS OPERATIONS
    # =========================================================================

    def store_organization(self, cluster_id: str, domains: list[str],
                           shared_identifiers: list[dict],
                           confidence: float, crime_categories: list[str],
                           verification: dict = None) -> str:
        """
        Store a detected criminal organization.

        Args:
            cluster_id: Unique cluster identifier
            domains: List of .onion domains in this organization
            shared_identifiers: Identifiers linking these domains
            confidence: Overall confidence score (0-1)
            crime_categories: Crime types associated with this org
            verification: Agentic verification results (if any)
        """
        doc = {
            "cluster_id": cluster_id,
            "domains": domains,
            "domain_count": len(domains),
            "shared_identifiers": shared_identifiers,
            "identifier_count": len(shared_identifiers),
            "confidence": confidence,
            "crime_categories": crime_categories,
            "verification": verification or {},
            "status": "confirmed" if confidence >= 0.8 else "pending",
            "timestamp": datetime.now(timezone.utc),
        }

        if self.is_connected:
            result = self.organizations.update_one(
                {"cluster_id": cluster_id}, {"$set": doc}, upsert=True
            )
            logger.info(
                f"Stored organization {cluster_id}: "
                f"{len(domains)} domains, confidence={confidence:.2f}"
            )
            return str(result.upserted_id or "updated")
        else:
            self._memory_store["organizations"] = [
                o for o in self._memory_store["organizations"]
                if o["cluster_id"] != cluster_id
            ]
            self._memory_store["organizations"].append(doc)
            return "memory"

    def get_organization(self, cluster_id: str) -> dict | None:
        """Get a specific organization by cluster ID."""
        if self.is_connected:
            return self.organizations.find_one(
                {"cluster_id": cluster_id}, {"_id": 0}
            )
        for o in self._memory_store["organizations"]:
            if o["cluster_id"] == cluster_id:
                return o
        return None

    def get_all_organizations(self, min_confidence: float = 0.0) -> list[dict]:
        """Get all organizations above a confidence threshold."""
        if self.is_connected:
            return list(self.organizations.find(
                {"confidence": {"$gte": min_confidence}},
                {"_id": 0}
            ).sort("confidence", -1))
        return sorted(
            [o for o in self._memory_store["organizations"]
             if o["confidence"] >= min_confidence],
            key=lambda x: x["confidence"],
            reverse=True,
        )

    def get_organization_count(self) -> int:
        """Get total number of organizations."""
        if self.is_connected:
            return self.organizations.count_documents({})
        return len(self._memory_store["organizations"])

    # =========================================================================
    # STATISTICS & UTILITY OPERATIONS
    # =========================================================================

    def get_pipeline_stats(self) -> dict:
        """
        Get overall pipeline statistics across all collections.

        Returns:
            Dict with counts, distributions, and summary stats
        """
        stats = {
            "total_pages": self.get_page_count(),
            "total_identifiers": self.get_identifier_count(),
            "total_organizations": self.get_organization_count(),
            "category_distribution": self.get_category_distribution(),
        }

        # Identifier type distribution
        if self.is_connected:
            pipeline = [
                {"$group": {"_id": "$type", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
            ]
            id_dist = self.identifiers.aggregate(pipeline)
            stats["identifier_types"] = {r["_id"]: r["count"] for r in id_dist}
        else:
            from collections import Counter
            types = [i["type"] for i in self._memory_store["identifiers"]]
            stats["identifier_types"] = dict(Counter(types).most_common())

        return stats

    def search(self, query: str) -> dict:
        """
        Search across all collections for a query string.
        Searches: URLs, domains, identifier values, cluster IDs.

        Args:
            query: Search string

        Returns:
            Dict with results from each collection
        """
        results = {"pages": [], "identifiers": [], "organizations": []}
        q = query.lower().strip()

        if self.is_connected:
            # Search pages by URL or domain
            results["pages"] = list(self.pages.find(
                {"$or": [
                    {"url": {"$regex": q, "$options": "i"}},
                    {"domain": {"$regex": q, "$options": "i"}},
                ]},
                {"_id": 0, "html": 0}  # Exclude large HTML field
            ).limit(50))

            # Search identifiers by value
            results["identifiers"] = list(self.identifiers.find(
                {"$or": [
                    {"value": {"$regex": q, "$options": "i"}},
                    {"normalized": {"$regex": q, "$options": "i"}},
                ]},
                {"_id": 0}
            ).limit(50))

            # Search organizations
            results["organizations"] = list(self.organizations.find(
                {"$or": [
                    {"cluster_id": {"$regex": q, "$options": "i"}},
                    {"domains": {"$regex": q, "$options": "i"}},
                ]},
                {"_id": 0}
            ).limit(20))
        else:
            results["pages"] = [
                {k: v for k, v in p.items() if k != "html"}
                for p in self._memory_store["pages"]
                if q in p.get("url", "").lower() or q in p.get("domain", "").lower()
            ][:50]
            results["identifiers"] = [
                i for i in self._memory_store["identifiers"]
                if q in i.get("normalized", "").lower()
                or q in i.get("value", "").lower()
            ][:50]
            results["organizations"] = [
                o for o in self._memory_store["organizations"]
                if q in o.get("cluster_id", "").lower()
                or any(q in d.lower() for d in o.get("domains", []))
            ][:20]

        return results

    def clear_collection(self, collection_name: str) -> int:
        """
        Clear all documents from a specific collection.
        USE WITH CAUTION.

        Args:
            collection_name: One of: pages, identifiers, classifications,
                           graph_data, organizations

        Returns:
            Number of documents deleted
        """
        if self.is_connected:
            coll = self.db[COLLECTIONS.get(collection_name, collection_name)]
            result = coll.delete_many({})
            logger.warning(
                f"Cleared collection '{collection_name}': "
                f"{result.deleted_count} documents deleted"
            )
            return result.deleted_count
        else:
            count = len(self._memory_store.get(collection_name, []))
            self._memory_store[collection_name] = []
            return count

    def clear_all(self) -> dict[str, int]:
        """Clear ALL collections. USE WITH EXTREME CAUTION."""
        results = {}
        for name in COLLECTIONS:
            results[name] = self.clear_collection(name)
        logger.warning(f"Cleared all collections: {results}")
        return results

    def close(self):
        """Close the MongoDB connection."""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")


# =============================================================================
# MODULE TEST
# =============================================================================
if __name__ == "__main__":
    print("Testing MongoHandler...")
    db = MongoHandler()
    print(f"  Connected: {db.is_connected}")
    print(f"  Pages: {db.get_page_count()}")
    print(f"  Identifiers: {db.get_identifier_count()}")
    print(f"  Organizations: {db.get_organization_count()}")

    # Test storing a page
    db.store_page(
        url="http://test123.onion/",
        html="<html><body>Test page</body></html>",
        domain="test123.onion",
        depth=0,
    )
    print(f"  After insert — Pages: {db.get_page_count()}")
    print("  MongoHandler OK!")
