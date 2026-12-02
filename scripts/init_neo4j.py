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
    "CREATE CONSTRAINT paper_openalex_id_unique IF NOT EXISTS FOR (p:Paper) REQUIRE p.openalex_id IS UNIQUE",
    "CREATE CONSTRAINT author_id_unique IF NOT EXISTS FOR (a:Author) REQUIRE a.author_id IS UNIQUE",
    "CREATE CONSTRAINT author_key_unique IF NOT EXISTS FOR (a:Author) REQUIRE a.author_key IS UNIQUE",
    "CREATE CONSTRAINT topic_name_unique IF NOT EXISTS FOR (t:Topic) REQUIRE t.name IS UNIQUE",
    "CREATE CONSTRAINT topic_key_unique IF NOT EXISTS FOR (t:Topic) REQUIRE t.topic_key IS UNIQUE",
    "CREATE CONSTRAINT institution_name_unique IF NOT EXISTS FOR (i:Institution) REQUIRE i.name IS UNIQUE",
    "CREATE CONSTRAINT dataset_name_unique IF NOT EXISTS FOR (d:Dataset) REQUIRE d.name IS UNIQUE",
    "CREATE CONSTRAINT methodology_name_unique IF NOT EXISTS FOR (m:Methodology) REQUIRE m.name IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX paper_title_index IF NOT EXISTS FOR (p:Paper) ON (p.title)",
    "CREATE INDEX paper_year_index IF NOT EXISTS FOR (p:Paper) ON (p.year)",
    "CREATE INDEX paper_doi_index IF NOT EXISTS FOR (p:Paper) ON (p.doi)",
    "CREATE INDEX paper_arxiv_index IF NOT EXISTS FOR (p:Paper) ON (p.arxiv_id)",
    "CREATE INDEX paper_openalex_index IF NOT EXISTS FOR (p:Paper) ON (p.openalex_id)",
    "CREATE INDEX paper_citations_index IF NOT EXISTS FOR (p:Paper) ON (p.citation_count)",
    "CREATE INDEX author_name_index IF NOT EXISTS FOR (a:Author) ON (a.name)",
    "CREATE INDEX topic_name_index IF NOT EXISTS FOR (t:Topic) ON (t.name)",
    "CREATE INDEX institution_name_index IF NOT EXISTS FOR (i:Institution) ON (i.name)",
    "CREATE INDEX dataset_name_index IF NOT EXISTS FOR (d:Dataset) ON (d.name)",
    "CREATE INDEX methodology_name_index IF NOT EXISTS FOR (m:Methodology) ON (m.name)",
]


def _normalized_topic_key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _migrate_existing_graph(session) -> None:
    """Backfill stable keys and rename the legacy authored/topic edges."""
    session.run(
        """
        MATCH (a:Author)
        WHERE a.author_key IS NULL AND a.author_id IS NOT NULL
        SET a.author_key = 'mongo:' + a.author_id
        """
    )
    topic_names = [
        record["name"]
        for record in session.run(
            "MATCH (t:Topic) WHERE t.name IS NOT NULL RETURN t.name AS name"
        )
    ]
    grouped_names = {}
    for name in topic_names:
        grouped_names.setdefault(_normalized_topic_key(name), []).append(name)

    for topic_key, names in grouped_names.items():
        names.sort(key=lambda name: (name.casefold(), name))
        canonical_name = names[0]
        session.run(
            "MATCH (t:Topic {name: $name}) SET t.topic_key = $topic_key",
            name=canonical_name,
            topic_key=topic_key,
        )
        for duplicate_name in names[1:]:
            session.run(
                """
                MATCH (p:Paper)-[old:BELONGS_TO|HAS_TOPIC]->(duplicate:Topic {name: $duplicate_name})
                MATCH (canonical:Topic {name: $canonical_name})
                MERGE (p)-[:HAS_TOPIC]->(canonical)
                DELETE old
                """,
                duplicate_name=duplicate_name,
                canonical_name=canonical_name,
            )
            session.run(
                "MATCH (duplicate:Topic {name: $name}) DETACH DELETE duplicate",
                name=duplicate_name,
            )

    session.run(
        """
        MATCH (p:Paper)-[old:BELONGS_TO]->(t:Topic)
        MERGE (p)-[:HAS_TOPIC]->(t)
        DELETE old
        """
    )
    session.run(
        """
        MATCH (a:Author)-[old:WROTE]->(p:Paper)
        MERGE (a)-[:AUTHORED]->(p)
        DELETE old
        """
    )


def init_neo4j() -> None:
    driver = get_neo4j_driver()
    with driver.session() as session:
        _migrate_existing_graph(session)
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
