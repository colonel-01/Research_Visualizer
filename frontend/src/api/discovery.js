import client from './client'

export const searchOpenAlex = (topic, page = 1, perPage = 20) =>
  client.get('/discovery/openalex/search', {
    params: { topic, page, per_page: perPage },
  }).then((response) => response.data)

export const searchArxiv = (topic, start = 0, maxResults = 20) =>
  client.get('/discovery/arxiv/search', {
    params: { topic, start, max_results: maxResults },
  }).then((response) => response.data)

export const ingestOpenAlex = (workId) =>
  client.post(`/discovery/openalex/works/${encodeURIComponent(workId)}/ingest`)
    .then((response) => response.data)

export const ingestArxiv = (arxivId) =>
  client.post('/discovery/arxiv/ingest', { arxiv_id: arxivId, fetch_pdf: false })
    .then((response) => response.data)
