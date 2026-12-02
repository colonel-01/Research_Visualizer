# ResearchGraph 🔬

Research paper **visualization and discovery** platform powered by a tri-database architecture:

| Layer | Technology | Role |
|---|---|---|
| Metadata DB | **MongoDB Atlas** (PyMongo) | Primary source of truth: papers, users, authors, topics, bookmarks, recommendations |
| Vector DB | **Qdrant Cloud** | Semantic and hybrid search with Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions) |
| Graph DB | **Neo4j Aura** | Citation and collaboration networks, multi-hop traversal, influential node discovery |
| Backend | **FastAPI** | REST API with resilient connection pooling and graceful degradation |
| LLM | **Groq** (Llama 3) | Retrieval-Augmented Generation (RAG) Q&A, structured summarization, multi-paper comparison |

---

## Local Development & Setup

This application runs directly on your host machine without container orchestration or Docker dependencies.

### 1. Prerequisites
- **Python 3.10+**
- Active accounts/clusters on:
  - [MongoDB Atlas](https://www.mongodb.com/atlas)
  - [Qdrant Cloud](https://cloud.qdrant.io/) (or local standalone Qdrant binary)
  - [Neo4j Aura](https://neo4j.com/cloud/platform/aura-graph-database/) (or local standalone Neo4j instance)
  - [Groq Console](https://console.groq.com/) (for LLM capabilities)

### 2. Configure Environment Variables
Create or update the root `.env` file with your cloud database settings. Keep
credentials in that local file; do not commit or share it.

Key variables in `.env`:
```env
# MongoDB Atlas
MONGODB_URI=mongodb+srv://<user>:<password>@cluster0.mongodb.net/
MONGODB_DB_NAME=researchgraph

# Qdrant Cloud
QDRANT_URL=https://your-cluster-id.region.gcp.cloud.qdrant.io:6333
QDRANT_API_KEY=your_qdrant_api_key
# Local Qdrant instead: omit QDRANT_URL and set QDRANT_HOST/QDRANT_PORT.

# Neo4j Aura
NEO4J_URI=neo4j+s://your-instance-id.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password

# Groq LLM
GROQ_API_KEY=gsk_your_groq_api_key

# Optional; OpenAlex search also works without a key
OPENALEX_API_KEY=your_openalex_api_key

# Sentence Transformers (MiniLM-L6-v2)
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
VECTOR_SIZE=384
GRAPH_SIMILARITY_THRESHOLD=0.82
GRAPH_SIMILARITY_MAX_NEIGHBORS=10

# Application
ENVIRONMENT=development
LOG_LEVEL=INFO
```

### 3. Install Python Dependencies
```bash
python -m venv .venv

# Linux/macOS:
source .venv/bin/activate

# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

For Qdrant Cloud, `QDRANT_URL` is used by the backend client when set; otherwise
the client uses `QDRANT_HOST` and `QDRANT_PORT` for a local or host/port service.

OpenAlex discovery uses the Works API; arXiv discovery uses its public Atom API
and does not require an API key. Both providers can search by topic, paginate,
and return normalized metadata. PDF text retrieval is opt-in on ingestion and
only attempted when the provider marks the item open access and supplies a PDF
URL. Extracted text is stored in the optional `full_text` paper field and used
by the existing MiniLM/Qdrant embedding path.

Discovery endpoints:
- `GET /discovery/openalex/search?topic=...&page=1&per_page=25`
- `GET /discovery/openalex/works/{work_id}`
- `POST /discovery/openalex/works/{work_id}/ingest?fetch_pdf=false`
- `GET /discovery/arxiv/search?topic=...&start=0&max_results=25`
- `GET /discovery/arxiv/works?arxiv_id=...`
- `POST /discovery/arxiv/ingest` with `{"arxiv_id":"...","fetch_pdf":false}`

Provider failures are returned as HTTP errors; ingestion reuses the established
MongoDB deduplication and Qdrant/Neo4j synchronization pipeline.

### 4. Initialize Database Schemas
Run the idempotent schema initialization scripts:

```bash
# Apply Neo4j Aura unique constraints and performance indexes
python scripts/init_neo4j.py

# Create Qdrant collection with 384 dimensions and payload indexes
python scripts/init_qdrant.py
```

*Note: If migrating from an existing 768-dimensional Qdrant collection, run the migration script instead:*
```bash
python scripts/migrate_embeddings.py --force
```

---

## Running the Services

Run each component independently in separate terminals:

### 1. Backend REST API
```bash
uvicorn main:app --reload
```
- **Interactive Visualizer Dashboard**: [http://localhost:8000/visualizer](http://localhost:8000/visualizer)
- **Interactive Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Tri-Database Health Status**: [http://localhost:8000/health](http://localhost:8000/health)

### 2. Background Synchronization Worker
Runs a continuous loop verifying synchronization health across MongoDB, Qdrant, and Neo4j, retrying any un-synced papers:
```bash
python scripts/background_sync_worker.py
```

Optional arguments:
- `--interval-seconds 60`: Time between synchronization sweeps.
- `--batch-size 50`: Maximum papers to process per batch.
- `--once`: Run a single sync sweep and terminate.

### 3. React Frontend
```bash
cd frontend
npm install
npm run dev
```

The React frontend is available at `http://localhost:5173`. It defaults to the
backend at `http://localhost:8000`; set `VITE_API_BASE_URL` to override it.
The Discover Papers screen can search the stored collection, OpenAlex, or
AI/ML-focused arXiv results. Provider results are ingested only after clicking
the explicit Ingest action; PDF retrieval remains disabled by default.

Frontend environment:
```env
VITE_API_BASE_URL=http://localhost:8000
```

---

## Running Tests

Execute the automated test suite:
```bash
python -m unittest discover tests
```

- **Unit tests (23 passing)**: Validate Pydantic domain models, sliding-window text chunking, embedding configuration, background sync logic, and graceful degradation during simulated database outages.
- **Integration tests (3 tests in `tests/test_integration.py`)**: Verify real communication against MongoDB Atlas, Qdrant Cloud, and Neo4j Aura. When offline or unconfigured, tests skip gracefully with diagnostic details.

---

## Architecture & Data Flow

### 1. 5-Step Ingestion Pipeline
1. **MongoDB Atlas**: Deduplicate papers by DOI, arXiv ID, or OpenAlex work ID; persist metadata as the source of truth.
2. **Qdrant**: Generate 384-dimensional vector using `sentence-transformers/all-MiniLM-L6-v2`; upsert Point with payload filters (`year`, `topics`, `venue`, `doi`, `arxiv_id`).
3. **Neo4j**: Merge `(:Paper)` nodes by MongoDB ID and preserve DOI, arXiv, and OpenAlex identifiers plus paper metadata.
4. **Neo4j Relationships**:
   - `(:Author)-[:AUTHORED]->(:Paper)` using provider/MongoDB author metadata and stable author keys.
   - `(:Paper)-[:HAS_TOPIC]->(:Topic)` using normalized topic names.
   - `(:Paper)-[:CITES]->(:Paper)` only for explicit reference IDs whose target paper is also persisted; OpenAlex `referenced_works` are retained.
   - `(:Paper)-[:RELATED_TO]->(:Paper)` only when Qdrant returns an existing paper with cosine similarity at or above `GRAPH_SIMILARITY_THRESHOLD` (default `0.82`). The edge stores its score, metric, embedding model, and cutoff. At most `GRAPH_SIMILARITY_MAX_NEIGHBORS` (default `10`) are considered per paper. MiniLM embeddings are normalized, so the Qdrant cosine score is the similarity measure; this is a semantic signal, not a citation.
   - `(:Author)-[:AFFILIATED_WITH]->(:Institution)`
   - `(:Paper)-[:USES_METHOD]->(:Methodology)`
   - `(:Paper)-[:USES_DATASET]->(:Dataset)`
5. **Sync Tracking**: Update `sync_status.qdrant_synced` and `sync_status.neo4j_synced` flags in MongoDB.

Run `python scripts/init_neo4j.py` after deploying this graph update. It
backfills stable author/topic keys, consolidates normalized duplicate topic
nodes, and migrates legacy `WROTE`/`BELONGS_TO` relationships to `AUTHORED`/
`HAS_TOPIC` before applying uniqueness constraints. The graph API's
`GET /graph/neighborhood?node_type=Paper&node_key=<mongo-paper-id>` endpoint
returns actual persisted node labels, metadata, relationship types, and scores.
The Graph Explorer filters Paper/Author/Topic nodes and can load a selected
node's bounded neighborhood. Existing graph nodes aren't verified or migrated
until that script is run against the configured Neo4j instance.

### 2. Graceful Degradation
- **MongoDB** is the primary source of truth.
- If **Qdrant** is unreachable: Ingestion succeeds in MongoDB, marks `qdrant_synced=False`, and vector search degrades to empty lists or text-only fallback.
- If **Neo4j** is unreachable: Ingestion succeeds in MongoDB, marks `neo4j_synced=False`, and graph endpoints return no graph data rather than synthetic nodes.
- Background worker catches up any failed downstream writes as soon as connections recover.
