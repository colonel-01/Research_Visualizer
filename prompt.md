# RESEARCHGRAPH — FINAL DATABASE ARCHITECTURE

Use three complementary databases.

## 1. MongoDB — Primary Application Database

Use MongoDB Atlas with PyMongo.

Collections:
- users
- papers
- authors
- topics
- bookmarks
- reading_history
- user_interests
- recommendations
- recommendation_feedback

MongoDB stores all primary application data, user information and normalized academic metadata.

## 2. Qdrant — Vector Database

Use Qdrant for:
- Research paper embeddings.
- Abstract embeddings.
- Full-text document chunk embeddings.
- Semantic similarity search.
- Hybrid retrieval.
- RAG context retrieval.

Use Sentence Transformers to generate embeddings.

Store MongoDB paper IDs and relevant metadata in Qdrant payloads.

Implement appropriate collection schemas, vector dimensions, payload indexes and similarity metrics.

## 3. Neo4j — Graph Database

Use Neo4j as the persistent knowledge graph engine.

Model the following node types:

- Paper
- Author
- Topic
- Institution
- Dataset
- Methodology

Model relationships such as:

- (Author)-[:WROTE]->(Paper)
- (Paper)-[:CITES]->(Paper)
- (Paper)-[:RELATED_TO]->(Paper)
- (Paper)-[:BELONGS_TO]->(Topic)
- (Paper)-[:USES_DATASET]->(Dataset)
- (Paper)-[:USES_METHOD]->(Methodology)
- (Author)-[:AFFILIATED_WITH]->(Institution)
- (Author)-[:COLLABORATED_WITH]->(Author)

Use Cypher queries for:
- Multi-hop graph traversal.
- Citation network exploration.
- Author collaboration analysis.
- Related paper discovery.
- Research topic clustering.
- Shortest path between research papers.
- Identification of influential papers and authors.

Implement Neo4j indexes and constraints to prevent duplicate nodes.

## 4. DATABASE SYNCHRONIZATION

MongoDB is the source of truth for primary application records.

Qdrant and Neo4j maintain specialized representations of the data.

When a paper is ingested:

1. Normalize and store its metadata in MongoDB.
2. Generate embeddings and upsert them into Qdrant.
3. Create or update the paper node in Neo4j.
4. Create author, topic, methodology and citation relationships.
5. Track ingestion and synchronization status.

Use idempotent ingestion operations.

Handle failures independently so that a temporary Qdrant or Neo4j failure does not corrupt the MongoDB record.

Implement retry mechanisms and background synchronization.

Do not assume distributed transactions across the three databases.

## 5. BACKEND INTEGRATION

Use FastAPI with:

- PyMongo for MongoDB.
- Qdrant Client for Qdrant.
- Neo4j Python Driver for Neo4j.
- Pydantic for validation.
- Sentence Transformers for embeddings.
- Groq for LLM integration.

Keep database clients, repositories and services modular.

Suggested structure:

database/
    mongodb.py
    qdrant.py
    neo4j.py
    repositories/
        paper_repository.py
        user_repository.py
        author_repository.py
        topic_repository.py

services/
    ingestion_service.py
    embedding_service.py
    graph_service.py
    search_service.py
    recommendation_service.py
    rag_service.py

Never introduce PostgreSQL, MySQL, SQLite or SQLAlchemy.

Use environment variables for all database connection strings and credentials.

Support local development using Docker Compose and cloud deployment using compatible hosted services.

The application must remain functional even if one specialized database temporarily becomes unavailable, with appropriate graceful degradation.