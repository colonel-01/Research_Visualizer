import client from './client'

export const listPapers = (params = {}) =>
  client.get('/papers/', { params }).then((r) => r.data)

export const getPaper = (paperId) =>
  client.get(`/papers/${paperId}`).then((r) => r.data)

export const createPaper = (body) =>
  client.post('/papers/', body).then((r) => r.data)

export const getSimilarPapers = (paperId, limit = 10) =>
  client.get(`/papers/${paperId}/similar`, { params: { limit } }).then((r) => r.data)

export const getHealth = () =>
  client.get('/health').then((r) => r.data)

export const getSyncStats = () =>
  client.get('/papers/sync/stats').then((r) => r.data)

export const triggerBatchSync = (batchSize = 50) =>
  client.post('/papers/sync/batch', null, { params: { batch_size: batchSize } }).then((r) => r.data)
