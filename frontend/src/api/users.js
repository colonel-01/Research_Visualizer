import client from './client'

export const listUsers = (params = {}) =>
  client.get('/users/', { params }).then((r) => r.data)

export const createUser = (body) =>
  client.post('/users/', body).then((r) => r.data)

export const loginUser = (body) =>
  client.post('/users/login', body).then((r) => r.data)

export const getUser = (userId) =>
  client.get(`/users/${userId}`).then((r) => r.data)

export const getReadingHistory = (userId, limit = 50) =>
  client.get(`/users/${userId}/reading-history`, { params: { limit } }).then((r) => r.data)

export const recordReadingHistory = (userId, paperId) =>
  client.post(`/users/${userId}/reading-history`, { paper_id: paperId }).then((r) => r.data)
