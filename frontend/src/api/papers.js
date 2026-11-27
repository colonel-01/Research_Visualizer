import client from './client'

export const listPapers = (params = {}) =>
  client.get('/papers/', { params }).then((r) => r.data)

export const getPaper = (paperId) =>
  client.get(`/papers/${paperId}`).then((r) => r.data)

export const getSimilarPapers = (paperId, limit = 10) =>
  client.get(`/papers/${paperId}/similar`, { params: { limit } }).then((r) => r.data)
