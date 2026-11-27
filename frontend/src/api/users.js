import client from './client'

export const getUser = (userId) =>
  client.get(`/users/${userId}`).then((r) => r.data)

export const getReadingHistory = (userId, limit = 50) =>
  client.get(`/users/${userId}/reading-history`, { params: { limit } }).then((r) => r.data)
