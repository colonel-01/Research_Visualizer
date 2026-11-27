import axios from 'axios'

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status
    const detail = error.response?.data?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : detail?.message || error.message || 'The request could not be completed.'
    return Promise.reject({ status, message, data: error.response?.data })
  },
)

export default client
