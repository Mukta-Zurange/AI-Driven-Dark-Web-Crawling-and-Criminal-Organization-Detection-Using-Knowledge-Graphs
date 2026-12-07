#!/usr/bin/env python3
"""
run_pipeline.py — Main Pipeline Runner
========================================

Orchestrates the entire dark web analysis pipeline:

    Stage 1: Crawl     — BFS crawl over Tor (or simulation mode)
    Stage 2: Extract   — Pull identifiers (emails, BTC, etc.) from pages
    Stage 3: Classify  — ML + Agentic AI crime classification
    Stage 4: Graph     — Build knowledge graph from identifiers
    Stage 5: Cluster   — Detect organizations via Union-Find + Jaccard
    Stage 6: Verify    — LLM-based verification of organizations
    Stage 7: Export    — Save results to JSON/CSV

Usage:
    # Run everything
    python run_pipeline.py

    # Run specific stages
    python run_pipeline.py --stage crawl
    python run_pipeline.py --stage classify
    python run_pipeline.py --stage all

    # Use synthetic data (no Tor required)
    python run_pipeline.py --synthetic

    # Clear database and start fresh
    python run_pipeline.py --clear

Authors:
    Mukta Zurange, Avyay Joshi, Anushka Nilakh, Sakshi Kapase
    Guide: Prof. S.G. Kamble
    PVGCOET, Pune — B.E. IT Final Year Project
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

# Project imports
from config import (
    USE_TOR, SEED_URLS, MAX_PAGES, setup_logging
)
from database.mongo_handler import MongoHandler
from crawler.tor_crawler import TorCrawler
from extractor.identifier_extractor import IdentifierExtractor
from preprocessing.preprocessor import Preprocessor
from classifier.ml_classifier import MLClassifier
from classifier.agentic_classifier import AgenticClassifier
from knowledge_graph.graph_builder import KnowledgeGraphBuilder
from clustering.organization_detector import OrganizationDetector
from verification.agentic_verifier import AgenticVerifier
from utils.helpers import (
    print_banner, print_stats, format_duration, export_json,
    export_csv, timer, validate_config, timestamp_now
)

logger = setup_logging("pipeline")


class Pipeline:
    """
    End-to-end dark web analysis pipeline.

    Attributes:
        db: MongoHandler for all database operations
        results: Dict storing results from each stage
        timings: Dict storing elapsed time per stage
    """

    def __init__(self):
        """Initialize the pipeline and all modules."""
        self.db = MongoHandler()
        self.results = {}
        self.timings = {}

    def run_all(self, use_synthetic: bool = False):
        """
        Run the complete pipeline end-to-end.

        Args:
            use_synthetic: If True, generate synthetic data instead of crawling
        """
        overall_start = time.time()

        print_banner("DARK WEB CRIMINAL NETWORK DETECTION PIPELINE")
        print(f"  Timestamp: {timestamp_now()}")
        print(f"  Tor Mode:  {'ENABLED' if USE_TOR else 'DISABLED (simulation)'}")
        print(f"  Database:  {'MongoDB' if self.db.is_connected else 'In-memory'}")
        print(f"  Synthetic: {use_synthetic}")
        print()

        # Stage 1: Crawl or load synthetic data
        if use_synthetic:
            self.stage_synthetic()
        else:
            self.stage_crawl()

        # Stage 2: Extract identifiers
        self.stage_extract()

        # Stage 3: Classify pages
        self.stage_classify()

        # Stage 4: Build knowledge graph
        self.stage_graph()

        # Stage 5: Detect organizations
        self.stage_cluster()

        # Stage 6: Verify organizations
        self.stage_verify()

        # Stage 7: Export results
        self.stage_export()

        # Final summary
        overall_elapsed = time.time() - overall_start
        self._print_summary(overall_elapsed)

    @timer
    def stage_crawl(self):
        """Stage 1: Crawl dark web pages via Tor BFS."""
        print_banner("STAGE 1: CRAWLING")

        crawler = TorCrawler(db=self.db)
        pages = crawler.crawl()

        self.results["pages"] = pages
        logger.info(f"Crawled {len(pages)} pages")

    @timer
    def stage_synthetic(self):
        """Stage 1 (alt): Load synthetic data for testing."""
        print_banner("STAGE 1: LOADING SYNTHETIC DATA")

        try:
            from data.sample.generate_synthetic import generate_synthetic_data
            pages = generate_synthetic_data(self.db)
        except ImportError:
            # Fallback: check for existing sample data
            sample_file = os.path.join("data", "sample", "synthetic_pages.json")
            if os.path.exists(sample_file):
                with open(sample_file) as f:
                    pages = json.load(f)
                for page in pages:
                    self.db.store_page(
                        url=page["url"],
                        html=page["html"],
                        domain=page["domain"],
                        depth=page.get("depth", 0),
                    )
            else:
                print("  No synthetic data found. Generating minimal set...")
                pages = self._generate_minimal_synthetic()

        self.results["pages"] = pages
        print(f"  Loaded {len(pages)} synthetic pages")

    @timer
    def stage_extract(self):
        """Stage 2: Extract identifiers from crawled pages."""
        print_banner("STAGE 2: EXTRACTING IDENTIFIERS")

        pages = self.results.get("pages") or self.db.get_all_pages()
        extractor = IdentifierExtractor(db=self.db)

        all_identifiers = extractor.extract_from_pages(pages)

        self.results["identifiers"] = all_identifiers
        print(f"  Extracted {len(all_identifiers)} identifiers")

        # Show cross-domain links
        cross_domain = extractor.get_cross_domain_links(all_identifiers)
        if cross_domain:
            print(f"  Cross-domain identifiers: {len(cross_domain)}")
            for link in cross_domain[:5]:
                value = link.get("value", link.get("normalized", "?"))
                num = link.get("num_domains", len(link.get("domains", [])))
                print(
                    f"    {link['type']}:{value[:25]} → "
                    f"{num} domains"
                )

    @timer
    def stage_classify(self):
        """Stage 3: Classify pages using ML + Agentic AI."""
        print_banner("STAGE 3: CLASSIFYING PAGES")

        pages = self.results.get("pages") or self.db.get_all_pages()
        preprocessor = Preprocessor()

        # ML Classification
        print("  Training ML classifier...")
        ml_classifier = MLClassifier()

        # Prepare training data from keywords (bootstrap)
        texts = []
        labels = []
        for page in pages:
            text = preprocessor.preprocess(page.get("html", ""), is_html=True)
            if text:
                texts.append(text)
                # Use keyword classification for initial labels
                result = ml_classifier._keyword_classify(text)
                labels.append(result["category"])

        if texts and len(set(labels)) >= 2:
            ml_classifier.train(texts, labels)
            print(f"  ML classifier trained on {len(texts)} documents")
            print(f"  Best model: {ml_classifier.best_model_name}")
        else:
            print("  Insufficient data for ML training — using keyword fallback")

        # Classify all pages
        # Agentic classifier (single instance for all pages)
        agentic = AgenticClassifier()

        classifications = {}
        for page in pages:
            url = page.get("url", "")
            text = preprocessor.preprocess(page.get("html", ""), is_html=True)
            if not text:
                continue

            # ML classification
            ml_result = ml_classifier.predict(text)

            # Agentic classification (if available)
            ag_result = agentic.classify(text)

            # Pick higher-confidence result
            if ag_result["confidence"] > ml_result.get("confidence", 0):
                final = ag_result
            else:
                final = ml_result

            final["url"] = url
            classifications[url] = final

            self.db.store_classification(
                url=url,
                category=final["category"],
                confidence=final["confidence"],
                model=final.get("model", "unknown"),
                reasoning=final.get("reasoning", ""),
            )

        self.results["classifications"] = classifications
        print(f"  Classified {len(classifications)} pages")

        # Category distribution
        cats = {}
        for c in classifications.values():
            cat = c.get("category", "Unknown")
            cats[cat] = cats.get(cat, 0) + 1
        for cat, count in sorted(cats.items(), key=lambda x: -x[1]):
            print(f"    {cat}: {count}")

    @timer
    def stage_graph(self):
        """Stage 4: Build knowledge graph."""
        print_banner("STAGE 4: BUILDING KNOWLEDGE GRAPH")

        identifiers = self.results.get("identifiers", [])
        if not identifiers:
            identifiers_data = self.db.get_all_identifiers()
            identifiers = identifiers_data

        builder = KnowledgeGraphBuilder(db=self.db)
        builder.build_from_identifiers(identifiers)
        metrics = builder.compute_metrics()

        self.results["graph_builder"] = builder
        self.results["graph_metrics"] = metrics

        print(f"  Nodes: {metrics.get('num_nodes', 0)}")
        print(f"  Edges: {metrics.get('num_edges', 0)}")
        print(f"  Components: {metrics.get('num_components', 0)}")
        print(f"  Density: {metrics.get('density', 0):.4f}")

        # Show top nodes
        for entry in metrics.get("top_degree", [])[:5]:
            print(
                f"    Top: {entry['node'][:30]} "
                f"(degree={entry['score']:.4f}, {entry['type']})"
            )

    @timer
    def stage_cluster(self):
        """Stage 5: Detect criminal organizations."""
        print_banner("STAGE 5: DETECTING ORGANIZATIONS")

        identifiers = self.results.get("identifiers", [])
        pages = self.results.get("pages") or self.db.get_all_pages()
        classifications = self.results.get("classifications", {})

        detector = OrganizationDetector(db=self.db)
        organizations = detector.detect_organizations(
            identifiers=identifiers,
            pages=pages,
            classifications=classifications,
        )

        self.results["organizations"] = organizations
        print(f"  Detected {len(organizations)} organizations")

        for org in organizations:
            print(
                f"    {org['org_id']}: {org['num_members']} domains, "
                f"confidence={org['confidence']:.2f}"
            )

    @timer
    def stage_verify(self):
        """Stage 6: Verify detected organizations."""
        print_banner("STAGE 6: VERIFYING ORGANIZATIONS")

        organizations = self.results.get("organizations", [])
        if not organizations:
            print("  No organizations to verify.")
            return

        verifier = AgenticVerifier()
        verified = verifier.verify_all(organizations)

        self.results["verified_organizations"] = verified
        stats = verifier.get_stats()

        print(f"  Confirmed: {stats['confirmed']}")
        print(f"  Rejected:  {stats['rejected']}")
        print(f"  Uncertain: {stats['uncertain']}")

    @timer
    def stage_export(self):
        """Stage 7: Export all results."""
        print_banner("STAGE 7: EXPORTING RESULTS")

        output_dir = os.path.join("data", "output")
        os.makedirs(output_dir, exist_ok=True)

        # Export pipeline stats
        stats = self.db.get_pipeline_stats()
        export_json(stats, os.path.join(output_dir, "pipeline_stats.json"))

        # Export organizations
        orgs = self.results.get("verified_organizations",
                                self.results.get("organizations", []))
        if orgs:
            export_json(orgs, os.path.join(output_dir, "organizations.json"))

        # Export graph metrics
        graph_metrics = self.results.get("graph_metrics", {})
        if graph_metrics:
            export_json(
                graph_metrics,
                os.path.join(output_dir, "graph_metrics.json"),
            )

        # Export graph for visualization
        builder = self.results.get("graph_builder")
        if builder:
            viz_data = builder.export_for_visualization()
            export_json(
                viz_data,
                os.path.join(output_dir, "graph_visualization.json"),
            )

        # Export classifications as CSV
        classifications = self.results.get("classifications", {})
        if classifications:
            rows = [
                {
                    "url": url,
                    "category": c.get("category", ""),
                    "confidence": c.get("confidence", 0),
                    "model": c.get("model", ""),
                }
                for url, c in classifications.items()
            ]
            export_csv(rows, os.path.join(output_dir, "classifications.csv"))

        print(f"  All results exported to {output_dir}/")

    def _print_summary(self, elapsed: float):
        """Print the final pipeline summary."""
        print_banner("PIPELINE COMPLETE")
        print(f"  Total time: {format_duration(elapsed)}")
        print()

        stats = self.db.get_pipeline_stats()
        print("  Results:")
        print(f"    Pages crawled:      {stats.get('total_pages', 0)}")
        print(f"    Identifiers found:  {stats.get('total_identifiers', 0)}")
        print(f"    Classifications:    {stats.get('total_classifications', 0)}")
        print(f"    Graph edges:        {stats.get('total_edges', 0)}")
        print(f"    Organizations:      {stats.get('total_organizations', 0)}")
        print()
        print("  Next steps:")
        print("    streamlit run dashboard/app.py    # Launch dashboard")
        print("    python -m pytest tests/           # Run tests")
        print()

    def _generate_minimal_synthetic(self) -> list[dict]:
        """Generate a minimal set of synthetic pages for testing."""
        pages = [
            {
                "url": f"http://market{i}.onion/",
                "domain": f"market{i}.onion",
                "html": f"<html><body><h1>Dark Market {i}</h1>"
                        f"<p>Contact: vendor{i}@proton.me</p>"
                        f"<p>BTC: 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa</p>"
                        f"<p>Products: drugs, shipping worldwide</p>"
                        f"</body></html>",
                "depth": 0,
                "status_code": 200,
                "links_found": [],
            }
            for i in range(1, 6)
        ]
        # Store in DB
        for page in pages:
            self.db.store_page(
                url=page["url"], html=page["html"],
                domain=page["domain"], depth=page["depth"],
            )
        return pages


# =============================================================================
# CLI ENTRY POINT
# =============================================================================
def main():
    parser = argparse.ArgumentParser(
        description="Dark Web Criminal Network Detection Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python run_pipeline.py                    # Run entire pipeline
    python run_pipeline.py --synthetic        # Use synthetic data
    python run_pipeline.py --stage crawl      # Run only crawling
    python run_pipeline.py --stage classify   # Run only classification
    python run_pipeline.py --clear            # Clear database first
    python run_pipeline.py --validate         # Check configuration
        """,
    )

    parser.add_argument(
        "--stage",
        choices=["all", "crawl", "extract", "classify",
                 "graph", "cluster", "verify", "export"],
        default="all",
        help="Run a specific pipeline stage (default: all)",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Use synthetic data instead of real crawling",
    )
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear all database collections before running",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate configuration and exit",
    )

    args = parser.parse_args()

    # Validate only
    if args.validate:
        print_banner("CONFIGURATION VALIDATION")
        results = validate_config()
        print_stats(results)
        return

    # Initialize pipeline
    pipeline = Pipeline()

    # Clear database if requested
    if args.clear:
        print("Clearing database...")
        pipeline.db.clear_all()
        print("  Database cleared.")

    # Run the requested stage(s)
    if args.stage == "all":
        pipeline.run_all(use_synthetic=args.synthetic)
    elif args.stage == "crawl":
        if args.synthetic:
            pipeline.stage_synthetic()
        else:
            pipeline.stage_crawl()
    elif args.stage == "extract":
        pipeline.stage_extract()
    elif args.stage == "classify":
        pipeline.stage_classify()
    elif args.stage == "graph":
        pipeline.stage_graph()
    elif args.stage == "cluster":
        pipeline.stage_cluster()
    elif args.stage == "verify":
        pipeline.stage_verify()
    elif args.stage == "export":
        pipeline.stage_export()


if __name__ == "__main__":
    main()
