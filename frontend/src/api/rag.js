import client from './client'

export const askResearch = (body) =>
  client.post('/rag/ask', body).then((r) => r.data)

export const summarizePaper = (paperId) =>
  client.post('/rag/summarize', { paper_id: paperId }).then((r) => r.data)

export const comparePapers = (paperIds) =>
  client.post('/rag/compare', { paper_ids: paperIds }).then((r) => r.data)
