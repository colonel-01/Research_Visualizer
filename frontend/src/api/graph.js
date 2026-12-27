import client from './client'

export const getCitationNetwork = (paperId, depth = 2) =>
  client.get(`/graph/citations/${encodeURIComponent(paperId)}`, { params: { depth } }).then((r) => r.data)

export const getTraversal = (paperId, maxHops = 2, limit = 50, nodeTypes) =>
  client.get(`/graph/traversal/${encodeURIComponent(paperId)}`, {
    params: { max_hops: maxHops, limit, node_types: nodeTypes },
    paramsSerializer: { indexes: null },
  }).then((r) => r.data)

export const getNeighborhood = (nodeType, nodeKey, maxHops = 1, limit = 100, nodeTypes) =>
  client.get('/graph/neighborhood', {
    params: {
      node_type: nodeType,
      node_key: nodeKey,
      max_hops: maxHops,
      limit,
      node_types: nodeTypes,
    },
    paramsSerializer: { indexes: null },
  }).then((r) => r.data)

export const getCollaborations = (authorId) =>
  client.get(`/graph/collaborations/${encodeURIComponent(authorId)}`).then((r) => r.data)

export const getClusters = (topic) =>
  client.get('/graph/clusters', { params: { topic } }).then((r) => r.data)

export const getAuthorNetwork = (topic) =>
  client.get('/graph/author-network', { params: { topic } }).then((r) => r.data)

export const getShortestPath = (paperId1, paperId2) =>
  client.get('/graph/path', { params: { paper_id_1: paperId1, paper_id_2: paperId2 } }).then((r) => r.data)

export const getInfluentialPapers = (topic, limit = 10) =>
  client.get('/graph/influential', { params: { topic, limit } }).then((r) => r.data)

export const getInfluentialAuthors = (topic, limit = 10) =>
  client.get('/graph/influential-authors', { params: { topic: topic || undefined, limit } }).then((r) => r.data)

export const getRelatedPaperIds = (paperId, limit = 10) =>
  client.get(`/graph/related/${encodeURIComponent(paperId)}`, { params: { limit } }).then((r) => r.data)
