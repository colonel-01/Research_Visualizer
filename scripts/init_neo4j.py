"""
scripts/init_neo4j.py — Create Neo4j constraints and indexes for ResearchGraph.

Run once after configuring your Neo4j Aura connection:
    python scripts/init_neo4j.py
"""

from __future__ import annotations

import sys
import os

# Allow imports from the project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from database.neo4j import get_neo4j_driver, close_neo4j


CONSTRAINTS = [
    # Unique node constraints
    "CREATE CONSTRAINT paper_id_unique IF NOT EXISTS FOR (p:Paper) REQUIRE p.paper_id IS UNIQUE",
    "CREATE CONSTRAINT author_id_unique IF NOT EXISTS FOR (a:Author) REQUIRE a.author_id IS UNIQUE",
    "CREATE CONSTRAINT topic_name_unique IF NOT EXISTS FOR (t:Topic) REQUIRE t.name IS UNIQUE",
    "CREATE CONSTRAINT institution_name_unique IF NOT EXISTS FOR (i:Institution) REQUIRE i.name IS UNIQUE",
    "CREATE CONSTRAINT dataset_name_unique IF NOT EXISTS FOR (d:Dataset) REQUIRE d.name IS UNIQUE",
    "CREATE CONSTRAINT methodology_name_unique IF NOT EXISTS FOR (m:Methodology) REQUIRE m.name IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX paper_title_index IF NOT EXISTS FOR (p:Paper) ON (p.title)",
    "CREATE INDEX paper_year_index IF NOT EXISTS FOR (p:Paper) ON (p.year)",
    "CREATE INDEX paper_doi_index IF NOT EXISTS FOR (p:Paper) ON (p.doi)",
    "CREATE INDEX paper_arxiv_index IF NOT EXISTS FOR (p:Paper) ON (p.arxiv_id)",
    "CREATE INDEX paper_citations_index IF NOT EXISTS FOR (p:Paper) ON (p.citation_count)",
    "CREATE INDEX author_name_index IF NOT EXISTS FOR (a:Author) ON (a.name)",
    "CREATE INDEX topic_name_index IF NOT EXISTS FOR (t:Topic) ON (t.name)",
    "CREATE INDEX institution_name_index IF NOT EXISTS FOR (i:Institution) ON (i.name)",
    "CREATE INDEX dataset_name_index IF NOT EXISTS FOR (d:Dataset) ON (d.name)",
    "CREATE INDEX methodology_name_index IF NOT EXISTS FOR (m:Methodology) ON (m.name)",
]


def init_neo4j() -> None:
    driver = get_neo4j_driver()
    with driver.session() as session:
        # Apply constraints
        for stmt in CONSTRAINTS:
            try:
                session.run(stmt)
                logger.info(f"Applied: {stmt[:80]}…")
            except Exception as exc:
                logger.warning(f"Constraint may already exist or failed ({exc}): {stmt[:60]}")

        # Apply indexes
        for stmt in INDEXES:
            try:
                session.run(stmt)
                logger.info(f"Applied: {stmt[:80]}…")
            except Exception as exc:
                logger.warning(f"Index may already exist or failed ({exc}): {stmt[:60]}")

    logger.info("Neo4j initialisation complete.")


if __name__ == "__main__":
    logger.info("Initialising Neo4j schema…")
    try:
        init_neo4j()
    finally:
        close_neo4j()
