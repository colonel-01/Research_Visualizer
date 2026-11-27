import client from './client'

export const getRecommendations = (userId, limit = 10) =>
  client.get(`/recommendations/${userId}`, { params: { limit } }).then((r) => r.data)

export const getTrending = (topic, limit = 10) =>
  client.get('/recommendations/trending', { params: { topic, limit } }).then((r) => r.data)

export const sendRecommendationFeedback = (body) =>
  client.post('/recommendations/feedback', body).then((r) => r.data)
