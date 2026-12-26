import client from './client'

const path = (id) => `/scholar/profiles/${encodeURIComponent(id)}`

export const listScholarProfiles = () => client.get('/scholar/profiles').then((r) => r.data)

export const getScholarProfile = (id) => client.get(path(id)).then((r) => r.data)

export const importScholarProfile = (profile) =>
  client.post('/scholar/profiles', { profile }).then((r) => r.data)

export const verifyScholarProfile = (id) => client.post(`${path(id)}/verify`).then((r) => r.data)

export const addScholarPapers = (id) => client.post(`${path(id)}/papers`).then((r) => r.data)

export const deleteScholarProfile = (id) => client.delete(path(id))

export const getCitingPapers = (openalexId) =>
  client.get(`/citations/works/${encodeURIComponent(openalexId)}`).then((r) => r.data)

export const verifyPaperCitations = (paperId) =>
  client.get(`/citations/papers/${encodeURIComponent(paperId)}`).then((r) => r.data)
