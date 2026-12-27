import axios from 'axios'

// Same-origin '/api' works both with the Vite dev proxy and when FastAPI
// serves the built app, so no CORS is involved in either setup.
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api'

const client = axios.create({
  baseURL: API_BASE_URL,
  // Ingestion (PDF download + embedding + 3 cloud DBs) and LLM calls can
  // legitimately take longer than 30 s on free tiers.
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
})

function errorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg, type}, ...]
    return detail
      .map((d) => {
        const field = Array.isArray(d?.loc) ? d.loc.filter((p) => p !== 'body' && p !== 'query').join('.') : ''
        return field ? `${field}: ${d?.msg}` : d?.msg
      })
      .filter(Boolean)
      .join('; ')
  }
  if (detail?.message) return detail.message
  if (error.code === 'ECONNABORTED') return 'The request timed out. Please try again.'
  if (!error.response) return 'Cannot reach the ResearchGraph API. Is the backend running on port 8000?'
  return error.message || 'The request could not be completed.'
}

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isCancel(error)) return Promise.reject(error)
    return Promise.reject({
      status: error.response?.status,
      message: errorMessage(error),
      data: error.response?.data,
    })
  },
)

export default client
