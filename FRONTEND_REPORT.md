# ResearchGraph Frontend Implementation Report

## 1. Frontend Architecture
- React with JavaScript and JSX; Vite build tooling.
- React Router for route navigation.
- Axios API client with a configurable `VITE_API_BASE_URL`.
- Tailwind CSS utility styling and Lucide icons.
- Vis.js (`vis-network`) for interactive graph rendering.
- No Redux; local state and a small React Context for user-scoped APIs.

## 2. Folder Structure
- `frontend/src/api/`: centralized HTTP client and endpoint-specific modules.
- `frontend/src/components/common/`: loading, error, and empty states.
- `frontend/src/components/papers/`: reusable paper cards.
- `frontend/src/layouts/`: application shell and navigation.
- `frontend/src/pages/`: dashboard and feature pages.
- `frontend/src/context/`: browser-persisted user ID context.

## 3. Pages and Components
- Dashboard
- Discover/Search
- Paper details
- Knowledge graph explorer
- AI research assistant
- Recommendations
- Bookmarks
- Reading history
- Authors
- Topics

## 4. API Integration Map
| Endpoint | Method | Frontend feature |
|---|---|---|
| `/papers/` | GET | Dashboard and paper listing |
| `/papers/{paper_id}` | GET | Paper details |
| `/papers/{paper_id}/similar` | GET | Related papers |
| `/search/text` | GET | Text search |
| `/search/semantic` | GET | Semantic search and filters |
| `/search/hybrid` | GET | Hybrid search |
| `/graph/citations/{paper_id}` | GET | Citation graph |
| `/graph/traversal/{paper_id}` | GET | Multi-hop graph |
| `/graph/collaborations/{author_id}` | GET | Author collaboration graph |
| `/graph/clusters` | GET | Topic methodology clusters |
| `/graph/author-network` | GET | Author collaboration network |
| `/rag/ask` | POST | RAG chat and source papers |
| `/rag/summarize` | POST | Paper summary |
| `/rag/compare` | POST | Multi-paper comparison |
| `/recommendations/{user_id}` | GET | Personalized recommendations |
| `/recommendations/trending` | GET | Trending papers |
| `/recommendations/feedback` | POST | Recommendation feedback |
| `/bookmarks/` | POST | Add bookmark |
| `/bookmarks/check` | GET | Bookmark status |
| `/bookmarks/` | DELETE | Remove bookmark |
| `/bookmarks/user/{user_id}` | GET | Bookmark list |
| `/users/{user_id}/reading-history` | GET | Reading history |
| `/authors/` | GET | Author search/list |
| `/authors/{author_id}` | GET | Author details |
| `/authors/{author_id}/collaborators` | GET | Collaborators |
| `/topics/` | GET | Topic list/search |
| `/topics/{topic_id}` | GET | Topic details |

## 5. Graph Visualization
The graph page renders backend `nodes` and `edges`, supports node selection and inspection, zoom, fit, pan, drag, relationship labels, node-type legend, citation traversal, author collaboration, and topic clusters. Unsupported or empty graph responses display an empty state.

## 6. RAG Integration
The assistant sends `/rag/ask`, `/rag/summarize`, and `/rag/compare` requests. Ask responses separate source papers and link them to paper detail pages. It does not fabricate citations.

## 7. Search and Recommendations
All search modes are routed to actual backend endpoints. Semantic search exposes supported year/topic filters. Recommendations and feedback use the existing recommendation service.

## 8. Responsive Design
The shell uses a responsive sidebar and mobile menu. Feature cards, forms, detail pages, and the graph inspector use responsive Tailwind layouts.

## 9. Build and Test Status
- Frontend production build: passed.
- Frontend lint: passed with non-blocking React effect/dependency warnings.
- Backend unittest suite: 26 tests, 23 passed and 3 integration tests skipped.
- Python compilation: passed.
- Live backend smoke tests: passed for `/health` (HTTP 200, degraded database status), `/papers/?limit=3` (HTTP 200, `[]`), and `/docs` (HTTP 200).
- Live database integration: skipped; no root `.env` credentials file was present and MongoDB, Qdrant, and Neo4j all refused local fallback connections.
- Browser verification: partial pass; Vite served the application and the browser accessibility snapshot confirmed React navigation and the dashboard loading shell. Live database-backed page data could not be verified.

## 10. Known Limitations
- User-scoped features require a valid MongoDB user ID; the backend exposes no frontend login/session endpoint.
- Reading-history records are displayed where the backend exposes them, but no existing endpoint was found for recording a paper view.
- There is no public author associated-paper list endpoint beyond paper author IDs and author collaborator data.
- Live database-backed graph, RAG, search, recommendation, and bookmark behavior depends on configured cloud credentials and reachable services.

## 11. Final Cleanup (2026-11-23)
### Hook and state fixes
- Added complete dependencies to data-loading callbacks that depend on route parameters or user IDs.
- Replaced mount-time search and graph loading with stable initial-value references/state where appropriate.
- Removed mount-effect state updates that could cause cascading renders.
- Split React context/provider exports to preserve Fast Refresh behavior.
- Removed an effect that retriggered author search while the search text was being edited.

### Runtime issue fixed
- Removed a Windows case-insensitive filename collision between `UserContext.jsx` and `userContext.js`.
- Renamed the provider/context modules to `AppUserContext.jsx` and `user-context.js`.
- Browser reload confirmed that the React shell renders without console or page errors.

### Bundle optimization
- The Graph Explorer is lazy-loaded through `React.lazy` and `Suspense`.
- Final build initially loaded a 360.01 kB application chunk and separated the graph chunk to 662.10 kB.
- The graph chunk remains separate and is only loaded on `/graph`, preserving graph functionality.

### API contract verification
- Paper, search, graph, RAG, recommendation, bookmark, reading-history, author, and topic request paths match the nine existing FastAPI routers.
- The centralized Axios client uses the configured `VITE_API_BASE_URL` or `http://localhost:8000`.
- User-scoped features require a user ID from the top navigation; no arbitrary ID is hardcoded.
- No authentication/login backend endpoint was found, so user selection is a local development input and not authenticated account management.

### Final verification
- ESLint: passed with 0 warnings and 0 errors.
- Frontend build: passed. The graph route chunk is 662.10 kB and the main chunk is 360.01 kB.
- Backend tests: 26 tests ran; 23 passed and 3 integration tests skipped.
- Python compilation: passed.
- Frontend tests: not configured in `package.json`.
- Browser: dashboard, search, graph, assistant, recommendations, bookmarks, history, authors, and topics all navigated successfully.
- Browser console/page errors: none after the context filename fix.
- Live database data: unavailable; dashboard reaches an error state after the configured 30-second API timeout, and user-scoped pages show that a user ID is required.
