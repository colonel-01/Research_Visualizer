"""
scripts/seed_demo_data.py — Seed diverse ML research papers across multiple topics
to populate MongoDB Atlas, Qdrant Cloud embeddings, and Neo4j Aura knowledge graph.

Usage:
    python scripts/seed_demo_data.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.logger import logger
from database.repositories.author_repository import create_author, find_by_exact_name
from database.repositories.topic_repository import get_or_create_topic
from models.author import AuthorCreate
from models.paper import PaperCreate
from services.ingestion_service import ingest_paper


SAMPLE_TOPICS = [
    {"name": "Deep Learning", "description": "Neural network architectures and representation learning."},
    {"name": "Natural Language Processing", "description": "Computational understanding and generation of human language."},
    {"name": "Computer Vision", "description": "Visual recognition, detection, and image generation."},
    {"name": "Reinforcement Learning", "description": "Sequential decision making and policy optimization."},
    {"name": "Graph Neural Networks", "description": "Deep learning on graph-structured and relational data."},
    {"name": "Generative Models", "description": "Diffusion models, VAEs, GANs, and generative modeling."},
    {"name": "Optimization", "description": "Gradient-based optimization and training stability."},
]

SAMPLE_AUTHORS = [
    {"name": "Ashish Vaswani", "email": "vaswani@example.com", "affiliations": ["Google Brain"], "h_index": 45},
    {"name": "Noam Shazeer", "email": "noam@example.com", "affiliations": ["Google Brain"], "h_index": 50},
    {"name": "Jacob Devlin", "email": "jdevlin@example.com", "affiliations": ["Google AI Language"], "h_index": 38},
    {"name": "Kaiming He", "email": "kaiminghe@example.com", "affiliations": ["Facebook AI Research"], "h_index": 82},
    {"name": "Alexey Dosovitskiy", "email": "adosovitskiy@example.com", "affiliations": ["Google Research"], "h_index": 55},
    {"name": "Volodymyr Mnih", "email": "vmnih@example.com", "affiliations": ["DeepMind"], "h_index": 60},
    {"name": "John Schulman", "email": "jschulman@example.com", "affiliations": ["OpenAI"], "h_index": 52},
    {"name": "Thomas Kipf", "email": "tkipf@example.com", "affiliations": ["University of Amsterdam"], "h_index": 44},
    {"name": "Petar Velickovic", "email": "pvelickovic@example.com", "affiliations": ["DeepMind"], "h_index": 41},
    {"name": "Jonathan Ho", "email": "jho@example.com", "affiliations": ["UC Berkeley"], "h_index": 39},
    {"name": "Ian Goodfellow", "email": "igoodfellow@example.com", "affiliations": ["University of Montreal"], "h_index": 74},
    {"name": "Diederik Kingma", "email": "dkingma@example.com", "affiliations": ["University of Amsterdam"], "h_index": 65},
    {"name": "Tom Brown", "email": "tombrown@example.com", "affiliations": ["OpenAI"], "h_index": 40},
    {"name": "Alec Radford", "email": "aradford@example.com", "affiliations": ["OpenAI"], "h_index": 58},
]

SAMPLE_PAPERS = [
    {
        "key": "resnet",
        "title": "Deep Residual Learning for Image Recognition",
        "abstract": "Deeper neural networks are more difficult to train. We present a residual learning framework to ease the training of networks that are substantially deeper than those previously used by reformulating layers as learning residual functions with reference to the layer inputs.",
        "year": 2016,
        "venue": "CVPR",
        "doi": "10.1109/CVPR.2016.90",
        "arxiv_id": "1512.03385",
        "topics": ["Deep Learning", "Computer Vision"],
        "citation_count": 140000,
        "methodology": "Residual Connections",
        "datasets": ["ImageNet", "CIFAR-10", "COCO"],
        "author_indices": [3],
        "cites": [],
    },
    {
        "key": "adam",
        "title": "Adam: A Method for Stochastic Optimization",
        "abstract": "We introduce Adam, an algorithm for first-order gradient-based optimization of stochastic objective functions, based on adaptive estimates of lower-order moments. The method is straightforward to implement, computationally efficient, and well suited for large data and parameter spaces.",
        "year": 2015,
        "venue": "ICLR",
        "doi": "10.48550/arXiv.1412.6980",
        "arxiv_id": "1412.6980",
        "topics": ["Deep Learning", "Optimization"],
        "citation_count": 165000,
        "methodology": "Adaptive Moment Estimation",
        "datasets": ["MNIST", "CIFAR-10"],
        "author_indices": [11],
        "cites": [],
    },
    {
        "key": "gan",
        "title": "Generative Adversarial Networks",
        "abstract": "We propose a new framework for estimating generative models via an adversarial process, in which we simultaneously train two models: a generative model G that captures the data distribution, and a discriminative model D that estimates the probability that a sample came from the training data.",
        "year": 2014,
        "venue": "NeurIPS",
        "doi": "10.48550/arXiv.1406.2661",
        "arxiv_id": "1406.2661",
        "topics": ["Deep Learning", "Generative Models"],
        "citation_count": 62000,
        "methodology": "Adversarial Training",
        "datasets": ["MNIST", "Toronto Face Database", "CIFAR-10"],
        "author_indices": [10],
        "cites": [],
    },
    {
        "key": "vae",
        "title": "Auto-Encoding Variational Bayes",
        "abstract": "How can we perform efficient inference and learning in directed probabilistic models, in the presence of continuous latent variables with intractable posterior distributions, and large datasets? We introduce a stochastic variational inference and learning algorithm using a reparameterization trick.",
        "year": 2014,
        "venue": "ICLR",
        "doi": "10.48550/arXiv.1312.6114",
        "arxiv_id": "1312.6114",
        "topics": ["Deep Learning", "Generative Models"],
        "citation_count": 32000,
        "methodology": "Variational Autoencoder",
        "datasets": ["MNIST", "Frey Face"],
        "author_indices": [11],
        "cites": [],
    },
    {
        "key": "transformer",
        "title": "Attention Is All You Need",
        "abstract": "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks. We propose a new simple network architecture, the Transformer, based solely on attention mechanisms, dispensing with recurrence and convolutions entirely.",
        "year": 2017,
        "venue": "NeurIPS",
        "doi": "10.5555/3295222.3295349",
        "arxiv_id": "1706.03762",
        "topics": ["Deep Learning", "Natural Language Processing"],
        "citation_count": 95000,
        "methodology": "Self-Attention Transformer",
        "datasets": ["WMT 2014 English-to-German", "WMT 2014 English-to-French"],
        "author_indices": [0, 1],
        "cites": ["adam", "resnet"],
    },
    {
        "key": "bert",
        "title": "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding",
        "abstract": "We introduce a new language representation model called BERT, which stands for Bidirectional Encoder Representations from Transformers, designed to pre-train deep bidirectional representations from unlabeled text by jointly conditioning on both left and right context.",
        "year": 2018,
        "venue": "NAACL",
        "doi": "10.18653/v1/N19-1423",
        "arxiv_id": "1810.04805",
        "topics": ["Deep Learning", "Natural Language Processing"],
        "citation_count": 68000,
        "methodology": "Masked Language Modeling",
        "datasets": ["BooksCorpus", "English Wikipedia", "GLUE", "SQuAD"],
        "author_indices": [2],
        "cites": ["transformer", "adam"],
    },
    {
        "key": "gpt3",
        "title": "Language Models are Few-Shot Learners",
        "abstract": "Scaling up language models greatly improves task-agnostic, few-shot performance. We train GPT-3, an autoregressive language model with 175 billion parameters, and test its performance in the few-shot setting without any gradient updates or fine-tuning.",
        "year": 2020,
        "venue": "NeurIPS",
        "doi": "10.48550/arXiv.2005.14165",
        "arxiv_id": "2005.14165",
        "topics": ["Deep Learning", "Natural Language Processing"],
        "citation_count": 29000,
        "methodology": "Autoregressive Transformer Scaling",
        "datasets": ["CommonCrawl", "WebText2", "SuperGLUE"],
        "author_indices": [12, 13],
        "cites": ["transformer", "bert", "adam"],
    },
    {
        "key": "vit",
        "title": "An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale",
        "abstract": "While the Transformer architecture has become the de-facto standard for natural language processing tasks, its applications to computer vision remain limited. We show that a pure transformer applied directly to sequences of image patches can perform very well on image classification tasks.",
        "year": 2021,
        "venue": "ICLR",
        "doi": "10.48550/arXiv.2010.11929",
        "arxiv_id": "2010.11929",
        "topics": ["Deep Learning", "Computer Vision"],
        "citation_count": 35000,
        "methodology": "Vision Transformer",
        "datasets": ["ImageNet", "JFT-300M", "CIFAR-100"],
        "author_indices": [4],
        "cites": ["transformer", "resnet", "bert"],
    },
    {
        "key": "clip",
        "title": "Learning Transferable Visual Models From Natural Language Supervision",
        "abstract": "State-of-the-art computer vision systems are trained to predict a fixed set of predetermined object categories. We demonstrate that the simple pre-training task of predicting which caption goes with which image is an efficient and scalable way to learn SOTA image representations from scratch.",
        "year": 2021,
        "venue": "ICML",
        "doi": "10.48550/arXiv.2103.00020",
        "arxiv_id": "2103.00020",
        "topics": ["Computer Vision", "Natural Language Processing", "Deep Learning"],
        "citation_count": 18000,
        "methodology": "Contrastive Vision-Language Pre-training",
        "datasets": ["WebImageText", "ImageNet"],
        "author_indices": [13],
        "cites": ["vit", "resnet", "transformer"],
    },
    {
        "key": "dqn",
        "title": "Human-level control through deep reinforcement learning",
        "abstract": "We demonstrate that a deep Q-network agent combining reinforcement learning with a class of artificial neural networks can learn successful policies directly from high-dimensional sensory inputs using end-to-end reinforcement learning across classic Atari 2600 games.",
        "year": 2015,
        "venue": "Nature",
        "doi": "10.1038/nature14236",
        "arxiv_id": "1312.5602",
        "topics": ["Reinforcement Learning", "Deep Learning"],
        "citation_count": 28000,
        "methodology": "Deep Q-Network",
        "datasets": ["Atari 2600"],
        "author_indices": [5],
        "cites": [],
    },
    {
        "key": "ppo",
        "title": "Proximal Policy Optimization Algorithms",
        "abstract": "We propose a new family of policy gradient methods for reinforcement learning, which alternate between sampling data through interaction with the environment, and optimizing a surrogate objective function using stochastic gradient ascent with clipped probability ratios.",
        "year": 2017,
        "venue": "arXiv",
        "doi": "10.48550/arXiv.1707.06347",
        "arxiv_id": "1707.06347",
        "topics": ["Reinforcement Learning", "Optimization"],
        "citation_count": 21000,
        "methodology": "Clipped Policy Gradient",
        "datasets": ["MuJoCo", "Atari 2600"],
        "author_indices": [6],
        "cites": ["dqn", "adam"],
    },
    {
        "key": "gcn",
        "title": "Semi-Supervised Classification with Graph Convolutional Networks",
        "abstract": "We present a scalable approach for semi-supervised learning on graph-structured data that is based on an efficient variant of convolutional neural networks which operate directly on graphs via a localized first-order approximation of spectral graph convolutions.",
        "year": 2017,
        "venue": "ICLR",
        "doi": "10.48550/arXiv.1609.02907",
        "arxiv_id": "1609.02907",
        "topics": ["Graph Neural Networks", "Deep Learning"],
        "citation_count": 31000,
        "methodology": "Spectral Graph Convolution",
        "datasets": ["Cora", "Citeseer", "Pubmed"],
        "author_indices": [7],
        "cites": ["adam"],
    },
    {
        "key": "gat",
        "title": "Graph Attention Networks",
        "abstract": "We present graph attention networks (GATs), novel neural network architectures that operate on graph-structured data, leveraging masked self-attentional layers to address the shortcomings of prior methods based on graph convolutions or their approximations.",
        "year": 2018,
        "venue": "ICLR",
        "doi": "10.48550/arXiv.1710.10903",
        "arxiv_id": "1710.10903",
        "topics": ["Graph Neural Networks", "Deep Learning"],
        "citation_count": 19500,
        "methodology": "Graph Self-Attention",
        "datasets": ["Cora", "Citeseer", "Pubmed", "PPI"],
        "author_indices": [8],
        "cites": ["gcn", "transformer", "adam"],
    },
    {
        "key": "ddpm",
        "title": "Denoising Diffusion Probabilistic Models",
        "abstract": "We present high quality image synthesis results using diffusion probabilistic models, a class of latent variable models inspired by considerations from nonequilibrium thermodynamics. Our best results are obtained by training on a weighted variational bound.",
        "year": 2020,
        "venue": "NeurIPS",
        "doi": "10.48550/arXiv.2006.11239",
        "arxiv_id": "2006.11239",
        "topics": ["Generative Models", "Computer Vision", "Deep Learning"],
        "citation_count": 16000,
        "methodology": "Diffusion Probabilistic Modeling",
        "datasets": ["CIFAR-10", "CelebA-HQ", "LSUN"],
        "author_indices": [9],
        "cites": ["vae", "gan", "resnet", "adam"],
    },
    {
        "key": "mae",
        "title": "Masked Autoencoders Are Scalable Vision Learners",
        "abstract": "This paper shows that masked autoencoders (MAE) are scalable self-supervised learners for computer vision. Our MAE approach is simple: we mask random patches of the input image and reconstruct the missing pixels using an asymmetric encoder-decoder architecture.",
        "year": 2022,
        "venue": "CVPR",
        "doi": "10.1109/CVPR52688.2022.01553",
        "arxiv_id": "2111.06377",
        "topics": ["Computer Vision", "Deep Learning"],
        "citation_count": 8500,
        "methodology": "Masked Image Modeling",
        "datasets": ["ImageNet", "COCO", "ADE20K"],
        "author_indices": [3],
        "cites": ["vit", "bert", "resnet"],
    },
]


def _get_or_create_author_id(author_data: dict) -> str:
    existing = find_by_exact_name(author_data["name"], limit=5)
    for item in existing:
        if item.name.casefold() == author_data["name"].casefold():
            return str(item.id)
    created = create_author(AuthorCreate(**author_data))
    return str(created.id)


def seed_data():
    logger.info("Starting sample data seeding across multiple ML topics...")

    # 1. Topics
    for t_data in SAMPLE_TOPICS:
        try:
            topic = get_or_create_topic(t_data["name"], description=t_data["description"])
            logger.info(f"Topic ready: {topic.name}")
        except Exception as exc:
            logger.warning(f"Topic '{t_data['name']}' error: {exc}")

    # 2. Authors
    created_author_ids = []
    for a_data in SAMPLE_AUTHORS:
        try:
            aid = _get_or_create_author_id(a_data)
            created_author_ids.append(aid)
            logger.info(f"Author ready: {a_data['name']} ({aid})")
        except Exception as exc:
            logger.warning(f"Author '{a_data['name']}' error: {exc}")
            created_author_ids.append("")

    # 3. Papers (in topological citation order so references resolve cleanly)
    key_to_paper_id = {}
    ingested_papers = []
    for p_data in SAMPLE_PAPERS:
        author_ids = [
            created_author_ids[idx]
            for idx in p_data["author_indices"]
            if idx < len(created_author_ids) and created_author_ids[idx]
        ]
        references = [
            key_to_paper_id[ref_key]
            for ref_key in p_data["cites"]
            if ref_key in key_to_paper_id
        ]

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
            key_to_paper_id[p_data["key"]] = str(ingested.id)
            ingested_papers.append(ingested)
            logger.info(
                f"Ingested: '{ingested.title}' ({ingested.id}) | "
                f"Qdrant={ingested.sync_status.qdrant_synced} | "
                f"Neo4j={ingested.sync_status.neo4j_synced}"
            )
        except Exception as exc:
            logger.error(f"Failed to ingest '{p_data['title']}': {exc}")

    logger.info(f"Seeding completed. Total papers processed: {len(ingested_papers)}")


if __name__ == "__main__":
    seed_data()
