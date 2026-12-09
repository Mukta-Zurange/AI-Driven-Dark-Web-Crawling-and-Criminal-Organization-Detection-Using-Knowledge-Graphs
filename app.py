"""
dashboard/app.py — Streamlit Dashboard for Dark Web Analysis
===============================================================

6-page interactive dashboard for visualizing the entire dark web
crawling and criminal organization detection pipeline.

Pages:
    1. Overview — Pipeline stats, crawl summary, quick metrics
    2. Crawler — Crawled pages, BFS visualization, domain list
    3. Identifiers — Extracted identifiers by type, cross-domain links
    4. Classification — ML vs Agentic results, category distribution
    5. Knowledge Graph — Interactive graph visualization
    6. Organizations — Detected criminal organizations, verification

Run:
    streamlit run dashboard/app.py

Requirements:
    pip install streamlit plotly networkx pandas
"""

import sys
import os
import json
from datetime import datetime

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import networkx as nx

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.mongo_handler import MongoHandler

# ---- Page Config ----
st.set_page_config(
    page_title="Dark Web Criminal Network Detection",
    page_icon="🕸️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---- Initialize Database ----
@st.cache_resource
def get_db():
    return MongoHandler()

db = get_db()


# ---- Sidebar Navigation ----
st.sidebar.title("🕸️ Dark Web Analyzer")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigate",
    [
        "📊 Overview",
        "🌐 Crawler",
        "🔍 Identifiers",
        "🏷️ Classification",
        "🕸️ Knowledge Graph",
        "👥 Organizations",
    ],
)

st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    **Project:** AI-Driven Dark Web Crawling
    **Team:** Mukta, Avyay, Anushka, Sakshi
    **Guide:** Prof. S.G. Kamble
    **Institute:** PVGCOET, Pune
    """
)


# ===========================================================================
# PAGE 1: OVERVIEW
# ===========================================================================
if page == "📊 Overview":
    st.title("📊 Pipeline Overview")
    st.markdown(
        "End-to-end dashboard for AI-driven dark web crawling "
        "and criminal organization detection."
    )

    # Get pipeline stats
    stats = db.get_pipeline_stats()

    # Top-level metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Pages Crawled", stats.get("total_pages", 0))
    with col2:
        st.metric("Identifiers Found", stats.get("total_identifiers", 0))
    with col3:
        st.metric("Classifications", stats.get("total_classifications", 0))
    with col4:
        st.metric("Organizations", stats.get("total_organizations", 0))

    st.markdown("---")

    # Pipeline flow diagram
    st.subheader("Pipeline Architecture")
    st.markdown(
        """
        ```
        ┌──────────┐    ┌────────────┐    ┌──────────────┐    ┌──────────────┐
        │ Tor BFS  │───→│ Identifier │───→│ ML + Agentic │───→│  Knowledge   │
        │ Crawler  │    │ Extractor  │    │ Classifier   │    │    Graph     │
        └──────────┘    └────────────┘    └──────────────┘    └──────┬───────┘
                                                                     │
        ┌──────────┐    ┌────────────┐    ┌──────────────┐           │
        │Dashboard │◄───│  Agentic   │◄───│ Union-Find + │◄──────────┘
        │(this)    │    │ Verifier   │    │  Clustering  │
        └──────────┘    └────────────┘    └──────────────┘
        ```
        """
    )

    # Database status
    st.subheader("Database Status")
    col1, col2 = st.columns(2)
    with col1:
        st.info(
            f"**MongoDB Connected:** {db.is_connected}\n\n"
            f"{'Using MongoDB' if db.is_connected else 'Using in-memory fallback'}"
        )
    with col2:
        collections = {
            "crawled_pages": stats.get("total_pages", 0),
            "identifiers": stats.get("total_identifiers", 0),
            "classifications": stats.get("total_classifications", 0),
            "graph_data": stats.get("total_edges", 0),
            "organizations": stats.get("total_organizations", 0),
        }
        df = pd.DataFrame(
            list(collections.items()),
            columns=["Collection", "Documents"],
        )
        st.dataframe(df, use_container_width=True, hide_index=True)


# ===========================================================================
# PAGE 2: CRAWLER
# ===========================================================================
elif page == "🌐 Crawler":
    st.title("🌐 Crawler Results")

    pages_data = db.get_all_pages()

    if not pages_data:
        st.warning("No crawled pages found. Run the crawler first.")
        st.code("python run_pipeline.py --stage crawl", language="bash")
    else:
        # Summary metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Pages", len(pages_data))
        with col2:
            domains = set(p.get("domain", "") for p in pages_data)
            st.metric("Unique Domains", len(domains))
        with col3:
            total_size = sum(len(p.get("html", "")) for p in pages_data)
            st.metric("Total Data", f"{total_size / 1024:.1f} KB")

        st.markdown("---")

        # Pages table
        st.subheader("Crawled Pages")
        df = pd.DataFrame([
            {
                "URL": p.get("url", "")[:60],
                "Domain": p.get("domain", ""),
                "Depth": p.get("depth", 0),
                "Status": p.get("status_code", 0),
                "Size (B)": len(p.get("html", "")),
                "Links Found": len(p.get("links_found", [])),
            }
            for p in pages_data
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

        # Depth distribution
        st.subheader("Crawl Depth Distribution")
        depths = [p.get("depth", 0) for p in pages_data]
        fig = px.histogram(
            x=depths, nbins=max(depths) + 1 if depths else 1,
            labels={"x": "BFS Depth", "y": "Pages"},
            title="Pages by BFS Depth",
        )
        st.plotly_chart(fig, use_container_width=True)


# ===========================================================================
# PAGE 3: IDENTIFIERS
# ===========================================================================
elif page == "🔍 Identifiers":
    st.title("🔍 Extracted Identifiers")

    all_identifiers = db.get_all_identifiers()

    if not all_identifiers:
        st.warning("No identifiers found. Run the extraction stage first.")
    else:
        # Type distribution
        type_counts = {}
        for ident in all_identifiers:
            t = ident.get("type", "unknown")
            type_counts[t] = type_counts.get(t, 0) + 1

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total Identifiers", len(all_identifiers))
            fig = px.pie(
                names=list(type_counts.keys()),
                values=list(type_counts.values()),
                title="Identifiers by Type",
            )
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.metric("Identifier Types", len(type_counts))
            fig = px.bar(
                x=list(type_counts.keys()),
                y=list(type_counts.values()),
                labels={"x": "Type", "y": "Count"},
                title="Identifier Type Counts",
            )
            st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")

        # Cross-domain identifiers
        st.subheader("Cross-Domain Identifiers")
        st.markdown(
            "Identifiers found on **multiple** domains — "
            "key evidence for organization detection."
        )

        shared = db.get_shared_identifiers()
        if shared:
            df_shared = pd.DataFrame([
                {
                    "Type": s.get("type", ""),
                    "Value": s.get("value", "")[:40],
                    "Domains": s.get("num_domains", 0),
                    "Domain List": ", ".join(s.get("domains", [])[:5]),
                }
                for s in shared
            ])
            st.dataframe(df_shared, use_container_width=True, hide_index=True)
        else:
            st.info("No cross-domain identifiers found yet.")

        # Identifier table with filter
        st.subheader("All Identifiers")
        filter_type = st.selectbox(
            "Filter by type",
            ["All"] + list(type_counts.keys()),
        )

        filtered = all_identifiers
        if filter_type != "All":
            filtered = [i for i in all_identifiers if i.get("type") == filter_type]

        df_all = pd.DataFrame([
            {
                "Type": i.get("type", ""),
                "Value": i.get("value", "")[:50],
                "Domain": i.get("source_domain", ""),
                "Context": i.get("context", ""),
            }
            for i in filtered[:200]  # Limit display
        ])
        st.dataframe(df_all, use_container_width=True, hide_index=True)


# ===========================================================================
# PAGE 4: CLASSIFICATION
# ===========================================================================
elif page == "🏷️ Classification":
    st.title("🏷️ Page Classification")

    classifications = db.get_all_classifications()

    if not classifications:
        st.warning("No classifications found. Run the classification stage first.")
    else:
        # Category distribution
        category_counts = db.get_category_distribution()

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total Classified", len(classifications))
            if category_counts:
                fig = px.pie(
                    names=list(category_counts.keys()),
                    values=list(category_counts.values()),
                    title="Crime Category Distribution",
                    color_discrete_sequence=px.colors.qualitative.Set3,
                )
                st.plotly_chart(fig, use_container_width=True)

        with col2:
            # Model usage
            models_used = {}
            for c in classifications:
                m = c.get("model", "unknown")
                models_used[m] = models_used.get(m, 0) + 1

            st.metric("Models Used", len(models_used))
            if category_counts:
                fig = px.bar(
                    x=list(category_counts.keys()),
                    y=list(category_counts.values()),
                    labels={"x": "Category", "y": "Count"},
                    title="Pages per Category",
                )
                fig.update_layout(xaxis_tickangle=-45)
                st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")

        # Confidence distribution
        st.subheader("Confidence Distribution")
        confidences = [c.get("confidence", 0) for c in classifications]
        fig = px.histogram(
            x=confidences, nbins=20,
            labels={"x": "Confidence", "y": "Count"},
            title="Classification Confidence Scores",
        )
        st.plotly_chart(fig, use_container_width=True)

        # Classification table
        st.subheader("Classification Results")
        df = pd.DataFrame([
            {
                "URL": c.get("url", "")[:50],
                "Category": c.get("category", ""),
                "Confidence": f"{c.get('confidence', 0):.2f}",
                "Model": c.get("model", ""),
            }
            for c in classifications[:100]
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)


# ===========================================================================
# PAGE 5: KNOWLEDGE GRAPH
# ===========================================================================
elif page == "🕸️ Knowledge Graph":
    st.title("🕸️ Knowledge Graph")

    # Try to build graph from stored edges
    edges = db.get_all_edges()

    if not edges:
        st.warning("No graph data found. Run the knowledge graph stage first.")
    else:
        # Build NetworkX graph
        G = nx.Graph()
        for edge in edges:
            G.add_edge(
                edge.get("source", ""),
                edge.get("target", ""),
                edge_type=edge.get("edge_type", "found_on"),
            )

        # Graph metrics
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Nodes", G.number_of_nodes())
        with col2:
            st.metric("Edges", G.number_of_edges())
        with col3:
            st.metric("Components", nx.number_connected_components(G))
        with col4:
            st.metric("Density", f"{nx.density(G):.4f}")

        st.markdown("---")

        # Interactive graph visualization using Plotly
        st.subheader("Graph Visualization")

        # Limit nodes for performance
        max_nodes = st.slider("Max nodes to display", 10, 200, 50)
        if G.number_of_nodes() > max_nodes:
            # Keep highest-degree nodes
            top_nodes = sorted(
                G.degree(), key=lambda x: x[1], reverse=True
            )[:max_nodes]
            subgraph = G.subgraph([n for n, _ in top_nodes])
        else:
            subgraph = G

        # Layout
        pos = nx.spring_layout(subgraph, k=2, seed=42)

        # Create edge traces
        edge_x, edge_y = [], []
        for u, v in subgraph.edges():
            x0, y0 = pos[u]
            x1, y1 = pos[v]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])

        edge_trace = go.Scatter(
            x=edge_x, y=edge_y,
            line=dict(width=0.5, color="#888"),
            hoverinfo="none",
            mode="lines",
        )

        # Create node traces
        node_x = [pos[n][0] for n in subgraph.nodes()]
        node_y = [pos[n][1] for n in subgraph.nodes()]
        node_text = [str(n)[:30] for n in subgraph.nodes()]
        node_degrees = [subgraph.degree(n) for n in subgraph.nodes()]

        node_trace = go.Scatter(
            x=node_x, y=node_y,
            mode="markers+text",
            text=node_text,
            textposition="top center",
            textfont=dict(size=8),
            hoverinfo="text",
            marker=dict(
                size=[max(8, min(d * 3, 30)) for d in node_degrees],
                color=node_degrees,
                colorscale="YlOrRd",
                colorbar=dict(title="Degree"),
                line=dict(width=1, color="white"),
            ),
        )

        fig = go.Figure(
            data=[edge_trace, node_trace],
            layout=go.Layout(
                title=f"Knowledge Graph ({subgraph.number_of_nodes()} nodes)",
                showlegend=False,
                hovermode="closest",
                xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                height=600,
            ),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Top nodes by degree
        st.subheader("Top Nodes by Degree Centrality")
        centrality = nx.degree_centrality(G)
        top_central = sorted(
            centrality.items(), key=lambda x: -x[1]
        )[:15]
        df_central = pd.DataFrame(
            top_central, columns=["Node", "Centrality"]
        )
        df_central["Centrality"] = df_central["Centrality"].round(4)
        st.dataframe(df_central, use_container_width=True, hide_index=True)


# ===========================================================================
# PAGE 6: ORGANIZATIONS
# ===========================================================================
elif page == "👥 Organizations":
    st.title("👥 Detected Criminal Organizations")

    orgs = db.get_all_organizations()

    if not orgs:
        st.warning("No organizations detected yet. Run the full pipeline first.")
    else:
        # Summary
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Organizations Found", len(orgs))
        with col2:
            total_members = sum(o.get("num_members", 0) for o in orgs)
            st.metric("Total Member Domains", total_members)
        with col3:
            avg_conf = sum(o.get("confidence", 0) for o in orgs) / max(len(orgs), 1)
            st.metric("Avg Confidence", f"{avg_conf:.2f}")

        st.markdown("---")

        # Organization cards
        for org in orgs:
            with st.expander(
                f"🏴 {org.get('org_id', 'Unknown')} — "
                f"{org.get('num_members', 0)} domains | "
                f"Confidence: {org.get('confidence', 0):.2f}",
                expanded=False,
            ):
                col1, col2 = st.columns(2)

                with col1:
                    st.markdown("**Member Domains:**")
                    for domain in org.get("member_domains", []):
                        st.markdown(f"- `{domain}`")

                    st.markdown("**Crime Categories:**")
                    for cat in org.get("crime_categories", []):
                        st.markdown(f"- {cat}")

                with col2:
                    st.markdown("**Shared Identifiers:**")
                    for ident in org.get("shared_identifiers", [])[:10]:
                        st.markdown(
                            f"- **{ident.get('type', '')}**: "
                            f"`{ident.get('value', '')[:30]}`"
                        )

                    # Verification status
                    verification = org.get("verification", {})
                    if verification:
                        verdict = verification.get("verdict", "N/A")
                        color = {
                            "CONFIRMED": "🟢",
                            "REJECTED": "🔴",
                            "UNCERTAIN": "🟡",
                        }.get(verdict, "⚪")
                        st.markdown(
                            f"**Verification:** {color} {verdict}\n\n"
                            f"**Reasoning:** {verification.get('reasoning', 'N/A')}"
                        )

        # Organization size distribution
        st.markdown("---")
        st.subheader("Organization Size Distribution")
        sizes = [o.get("num_members", 0) for o in orgs]
        fig = px.histogram(
            x=sizes,
            labels={"x": "Member Domains", "y": "Organizations"},
            title="Organization Size Distribution",
        )
        st.plotly_chart(fig, use_container_width=True)

        # Confidence distribution
        st.subheader("Detection Confidence")
        confs = [o.get("confidence", 0) for o in orgs]
        fig = px.histogram(
            x=confs,
            labels={"x": "Confidence", "y": "Organizations"},
            title="Organization Detection Confidence",
        )
        st.plotly_chart(fig, use_container_width=True)
