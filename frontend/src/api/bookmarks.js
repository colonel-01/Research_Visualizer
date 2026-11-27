import client from './client'

export const listBookmarks = (userId, params = {}) =>
  client.get(`/bookmarks/user/${userId}`, { params }).then((r) => r.data)

export const checkBookmark = (userId, paperId) =>
  client.get('/bookmarks/check', { params: { user_id: userId, paper_id: paperId } }).then((r) => r.data)

export const addBookmark = (body) =>
  client.post('/bookmarks/', body).then((r) => r.data)

export const removeBookmark = (userId, paperId) =>
  client.delete('/bookmarks/', { params: { user_id: userId, paper_id: paperId } }).then((r) => r.data)
