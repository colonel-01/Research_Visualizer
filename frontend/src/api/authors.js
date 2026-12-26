import client from './client'

export const listAuthors = (params = {}) =>
  client.get('/authors/', { params }).then((r) => r.data)

export const getAuthor = (authorId) =>
  client.get(`/authors/${authorId}`).then((r) => r.data)

export const getAuthorCollaborators = (authorId, limit = 20) =>
  client.get(`/authors/${authorId}/collaborators`, { params: { limit } }).then((r) => r.data)

export const getAuthorMetrics = (authorId) =>
  client.get(`/authors/${authorId}/metrics`).then((r) => r.data)
