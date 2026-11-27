import client from './client'

export const listTopics = (params = {}) =>
  client.get('/topics/', { params }).then((r) => r.data)

export const getTopic = (topicId) =>
  client.get(`/topics/${topicId}`).then((r) => r.data)
