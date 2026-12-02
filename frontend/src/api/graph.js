import client from './client'

export const getCitationNetwork = (paperId, depth = 2) =>
  client.get(`/graph/citations/${paperId}`, { params: { depth } }).then((r) => r.data)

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
  client.get(`/graph/collaborations/${authorId}`).then((r) => r.data)

export const getClusters = (topic) =>
  client.get('/graph/clusters', { params: { topic } }).then((r) => r.data)

export const getAuthorNetwork = (topic) =>
  client.get('/graph/author-network', { params: { topic } }).then((r) => r.data)

export const getRelatedPaperIds = (paperId, limit = 10) =>
  client.get(`/graph/related/${paperId}`, { params: { limit } }).then((r) => r.data)
