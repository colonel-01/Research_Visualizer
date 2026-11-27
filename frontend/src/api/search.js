import client from './client'

export const textSearch = (q, limit = 20) =>
  client.get('/search/text', { params: { q, limit } }).then((r) => r.data)

export const semanticSearch = (params) =>
  client.get('/search/semantic', { params }).then((r) => r.data)

export const hybridSearch = (q, limit = 10) =>
  client.get('/search/hybrid', { params: { q, limit } }).then((r) => r.data)
