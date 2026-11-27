import client from './client'

export const getCitationNetwork = (paperId, depth = 2) =>
  client.get(`/graph/citations/${paperId}`, { params: { depth } }).then((r) => r.data)

export const getTraversal = (paperId, maxHops = 2, limit = 50) =>
  client.get(`/graph/traversal/${paperId}`, { params: { max_hops: maxHops, limit } }).then((r) => r.data)

export const getCollaborations = (authorId) =>
  client.get(`/graph/collaborations/${authorId}`).then((r) => r.data)

export const getClusters = (topic) =>
  client.get('/graph/clusters', { params: { topic } }).then((r) => r.data)

export const getAuthorNetwork = (topic) =>
  client.get('/graph/author-network', { params: { topic } }).then((r) => r.data)

export const getRelatedPaperIds = (paperId, limit = 10) =>
  client.get(`/graph/related/${paperId}`, { params: { limit } }).then((r) => r.data)
