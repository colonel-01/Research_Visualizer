import client from './client'

export const searchOpenAlex = (topic, page = 1, perPage = 20) =>
  client.get('/discovery/openalex/search', {
    params: { topic, page, per_page: perPage },
  }).then((response) => response.data)

export const searchArxiv = (topic, start = 0, maxResults = 20, aiMlOnly = true) =>
  client.get('/discovery/arxiv/search', {
    params: { topic, start, max_results: maxResults, ai_ml_only: aiMlOnly },
  }).then((response) => response.data)

export const ingestOpenAlex = (workId, fetchPdf = false) =>
  client.post(`/discovery/openalex/works/${encodeURIComponent(workId)}/ingest`, null, {
    params: { fetch_pdf: fetchPdf },
  }).then((response) => response.data)

export const ingestArxiv = (arxivId, fetchPdf = false) =>
  client.post('/discovery/arxiv/ingest', { arxiv_id: arxivId, fetch_pdf: fetchPdf })
    .then((response) => response.data)
