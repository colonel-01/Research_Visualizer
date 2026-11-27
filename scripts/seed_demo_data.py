"""
scripts/seed_demo_data.py — Seed sample academic research papers to test ingestion,
vector embeddings in Qdrant, and graph relationships in Neo4j.

Usage:
    python scripts/seed_demo_data.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from database.repositories.author_repository import create_author
from database.repositories.topic_repository import create_topic
from models.author import AuthorCreate
from models.paper import PaperCreate
from models.topic import TopicCreate
from services.ingestion_service import ingest_paper


SAMPLE_TOPICS = [
    {"name": "Deep Learning", "description": "Neural network architectures and learning algorithms."},
    {"name": "Natural Language Processing", "description": "Computational processing of human language."},
    {"name": "Computer Vision", "description": "Visual scene understanding and image processing."},
    {"name": "Reinforcement Learning", "description": "Agent-based decision making in complex environments."},
]

SAMPLE_AUTHORS = [
    {
        "name": "Ashish Vaswani",
        "email": "vaswani@example.com",
        "affiliations": ["Google Brain"],
        "h_index": 45,
    },
    {
        "name": "Noam Shazeer",
        "email": "noam@example.com",
        "affiliations": ["Google Brain"],
        "h_index": 50,
    },
    {
        "name": "Jacob Devlin",
        "email": "jdevlin@example.com",
        "affiliations": ["Google AI Language"],
        "h_index": 38,
    },
    {
        "name": "Kaiming He",
        "email": "kaiminghe@example.com",
        "affiliations": ["Facebook AI Research"],
        "h_index": 82,
    },
]

SAMPLE_PAPERS = [
    {
        "title": "Attention Is All You Need",
        "abstract": "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks in an encoder-decoder configuration. The best performing models also connect the encoder and decoder through an attention mechanism. We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence and convolutions entirely.",
        "year": 2017,
        "venue": "NeurIPS",
        "doi": "10.5555/3295222.3295349",
        "arxiv_id": "1706.03762",
        "topics": ["Deep Learning", "Natural Language Processing"],
        "citation_count": 95000,
        "methodology": "Self-Attention Transformer",
        "datasets": ["WMT 2014 English-to-German", "WMT 2014 English-to-French"],
        "author_indices": [0, 1],
    },
    {
        "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        "abstract": "We introduce a new language representation model called BERT, which stands for Bidirectional Encoder Representations from Transformers. Unlike recent language representation models, BERT is designed to pre-train deep bidirectional representations from unlabeled text by jointly conditioning on both left and right context in all layers.",
        "year": 2018,
        "venue": "NAACL",
        "doi": "10.18653/v1/N19-1423",
        "arxiv_id": "1810.04805",
        "topics": ["Deep Learning", "Natural Language Processing"],
        "citation_count": 68000,
        "methodology": "Masked Language Modeling",
        "datasets": ["BooksCorpus", "English Wikipedia"],
        "author_indices": [2],
    },
    {
        "title": "Deep Residual Learning for Image Recognition",
        "abstract": "Deeper neural networks are more difficult to train. We present a residual learning framework to ease the training of networks that are substantially deeper than those previously used. We explicitly reformulate the layers as learning residual functions with reference to the layer inputs, instead of learning unreferenced functions.",
        "year": 2016,
        "venue": "CVPR",
        "doi": "10.1109/CVPR.2016.90",
        "arxiv_id": "1512.03385",
        "topics": ["Deep Learning", "Computer Vision"],
        "citation_count": 140000,
        "methodology": "Residual Connections",
        "datasets": ["ImageNet", "CIFAR-10", "COCO"],
        "author_indices": [3],
    },
]


def seed_data():
    logger.info("Starting sample data seeding...")

    # 1. Topics
    topic_map = {}
    for t_data in SAMPLE_TOPICS:
        try:
            topic = create_topic(TopicCreate(**t_data))
            topic_map[t_data["name"]] = str(topic.id)
            logger.info(f"Topic created: {t_data['name']}")
        except Exception as exc:
            logger.warning(f"Topic '{t_data['name']}' already exists or error: {exc}")

    # 2. Authors
    created_author_ids = []
    for a_data in SAMPLE_AUTHORS:
        try:
            author = create_author(AuthorCreate(**a_data))
            created_author_ids.append(str(author.id))
            logger.info(f"Author created: {a_data['name']} ({author.id})")
        except Exception as exc:
            logger.warning(f"Author creation note: {exc}")
            created_author_ids.append("")

    # 3. Papers
    ingested_papers = []
    for p_data in SAMPLE_PAPERS:
        author_ids = [
            created_author_ids[idx]
            for idx in p_data["author_indices"]
            if idx < len(created_author_ids) and created_author_ids[idx]
        ]
        # In case previous paper exists, cite it
        references = [str(p.id) for p in ingested_papers[:1]]

        paper_in = PaperCreate(
            title=p_data["title"],
            abstract=p_data["abstract"],
            year=p_data["year"],
            venue=p_data["venue"],
            doi=p_data["doi"],
            arxiv_id=p_data["arxiv_id"],
            topics=p_data["topics"],
            citation_count=p_data["citation_count"],
            methodology=p_data["methodology"],
            datasets=p_data["datasets"],
            authors=author_ids,
            references=references,
        )

        try:
            ingested = ingest_paper(paper_in)
            ingested_papers.append(ingested)
            logger.info(
                f"Ingested paper: '{ingested.title}' (ID: {ingested.id}) | "
                f"Qdrant: {ingested.sync_status.qdrant_synced} | "
                f"Neo4j: {ingested.sync_status.neo4j_synced}"
            )
        except Exception as exc:
            logger.error(f"Failed to ingest paper '{p_data['title']}': {exc}")

    logger.info(f"Seeding completed. Total papers processed: {len(ingested_papers)}")


if __name__ == "__main__":
    seed_data()

