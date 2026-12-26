import { useState } from 'react'
import { Bot, Send, Trash2, User } from 'lucide-react'
import { Link } from 'react-router-dom'
import { askResearch, comparePapers, summarizePaper } from '../api/rag'
import { ErrorState } from '../components/common/States'

function FormattedMessage({ content }) {
  const lines = String(content || '').split('\n')
  const blocks = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    if (
      line.trim().startsWith('|') &&
      i + 1 < lines.length &&
      /^\|?[\s:-]+\|/.test(lines[i + 1].trim())
    ) {
      const tableLines = [line]
      i += 2
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i])
        i += 1
      }
      const parseRow = (row) =>
        row
          .trim()
          .replace(/^\|/, '')
          .replace(/\|$/, '')
          .split('|')
          .map((cell) => cell.trim())
      const headers = parseRow(tableLines[0])
      const rows = tableLines.slice(1).map(parseRow)
      blocks.push(
        <div key={`table-${i}`} className="my-3 overflow-x-auto rounded-lg border border-slate-200">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50">
              <tr>
                {headers.map((header, idx) => (
                  <th key={idx} className="px-3 py-2 text-left font-semibold text-slate-700">
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white">
              {rows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="px-3 py-2 text-slate-600">
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    if (line.startsWith('### ')) {
      blocks.push(
        <h3 key={`h3-${i}`} className="mt-3 font-semibold text-slate-900">
          {line.slice(4)}
        </h3>,
      )
    } else if (line.startsWith('## ')) {
      blocks.push(
        <h2 key={`h2-${i}`} className="mt-3 text-base font-bold text-slate-900">
          {line.slice(3)}
        </h2>,
      )
    } else if (/^[-*]\s+/.test(line.trim())) {
      const items = []
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(
          <li key={`li-${i}`} className="ml-4 list-disc">
            {lines[i].trim().replace(/^[-*]\s+/, '')}
          </li>,
        )
        i += 1
      }
      blocks.push(<ul key={`ul-${i}`}>{items}</ul>)
      continue
    } else if (line.trim()) {
      blocks.push(
        <p key={`p-${i}`} className="whitespace-pre-wrap">
          {line}
        </p>,
      )
    }
    i += 1
  }

  return <div className="space-y-1.5">{blocks}</div>
}

export default function ResearchAssistant() {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [paperIds, setPaperIds] = useState('')
  const [action, setAction] = useState('ask')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const send = async (event) => {
    event?.preventDefault()
    if (action === 'ask' && !question.trim()) return
    if (action === 'summarize' && !paperIds.trim()) return
    if (action === 'compare' && !paperIds.trim()) return

    setLoading(true)
    setError('')
    try {
      let response
      const ids = paperIds
        .split(',')
        .map((value) => value.trim())
        .filter(Boolean)

      if (action === 'summarize') {
        response = await summarizePaper(ids[0])
      } else if (action === 'compare') {
        response = await comparePapers(ids)
      } else {
        response = await askResearch({
          question: question.trim(),
          paper_ids: ids.length ? ids : null,
        })
      }

      const answer = response.answer || response.summary || response.comparison || ''
      setMessages((current) => [
        ...current,
        {
          role: 'user',
          content:
            action === 'ask'
              ? question.trim()
              : action === 'summarize'
                ? `Summarize paper ${ids[0]}`
                : `Compare papers ${ids.join(', ')}`,
        },
        { role: 'assistant', content: answer, sources: response.sources || [] },
      ])
      if (action === 'ask') setQuestion('')
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">AI Research Assistant</h1>
          <p className="mt-1 text-sm text-slate-500">
            Answers, summaries, and comparisons generated from the RAG backend.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setMessages([])}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600"
        >
          <Trash2 size={15} /> Clear
        </button>
      </div>

      {error && <ErrorState error={error} />}

      <div className="min-h-[420px] rounded-xl border border-slate-200 bg-white p-5">
        {messages.length === 0 && loading ? (
          <div className="flex h-[380px] items-center justify-center text-sm text-slate-500">
            Generating response...
          </div>
        ) : messages.length === 0 ? (
          <div className="flex h-[380px] items-center justify-center text-center">
            <div>
              <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
                <Bot size={23} />
              </span>
              <p className="mt-3 font-semibold">Start a research conversation</p>
              <p className="mt-1 text-sm text-slate-500">
                Ask a question, summarize a paper ID, or compare comma-separated paper IDs.
              </p>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            {messages.map((message, index) => (
              <div
                key={index}
                className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : ''}`}
              >
                {message.role === 'assistant' && (
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700">
                    <Bot size={16} />
                  </span>
                )}
                <div
                  className={`max-w-[85%] ${
                    message.role === 'user'
                      ? 'rounded-lg bg-slate-900 px-4 py-3 text-sm text-white'
                      : 'text-sm leading-6 text-slate-700'
                  }`}
                >
                  {message.role === 'assistant' ? (
                    <FormattedMessage content={message.content} />
                  ) : (
                    <div className="whitespace-pre-wrap">{message.content}</div>
                  )}
                  {message.sources?.length > 0 && (
                    <div className="mt-4 border-t border-slate-200 pt-3">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                        Sources
                      </p>
                      <div className="space-y-1">
                        {message.sources.map((source) => (
                          <Link
                            key={source.paper_id}
                            to={`/papers/${source.paper_id}`}
                            className="block text-xs font-medium text-indigo-700 hover:underline"
                          >
                            {source.title || source.paper_id}
                            {source.year ? ` (${source.year})` : ''}
                          </Link>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
                {message.role === 'user' && (
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100">
                    <User size={16} />
                  </span>
                )}
              </div>
            ))}
            {loading && <p className="pl-11 text-sm text-slate-500">Generating response...</p>}
          </div>
        )}
      </div>

      <form onSubmit={send} className="rounded-xl border border-slate-200 bg-white p-3">
        <div className="mb-2 flex gap-2">
          {[
            ['ask', 'Ask'],
            ['summarize', 'Summarize'],
            ['compare', 'Compare'],
          ].map(([value, label]) => (
            <button
              type="button"
              key={value}
              onClick={() => setAction(value)}
              className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                action === value
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-500 hover:bg-slate-50'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="space-y-2">
          {action === 'ask' ? (
            <>
              <input
                value={paperIds}
                onChange={(e) => setPaperIds(e.target.value)}
                placeholder="Optional: restrict to comma-separated paper IDs..."
                className="h-9 w-full rounded-lg border border-slate-200 px-3 text-xs"
              />
              <div className="flex gap-2">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a research question..."
                  className="h-11 flex-1 rounded-lg border border-slate-200 px-3 text-sm outline-none focus:border-indigo-400"
                />
                <button
                  type="submit"
                  disabled={loading}
                  className="flex h-11 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white disabled:opacity-60"
                >
                  <Send size={16} /> Send
                </button>
              </div>
            </>
          ) : (
            <div className="flex gap-2">
              <input
                value={paperIds}
                onChange={(e) => setPaperIds(e.target.value)}
                placeholder={
                  action === 'summarize'
                    ? 'Enter MongoDB paper ID to summarize...'
                    : 'Enter 2+ comma-separated MongoDB paper IDs to compare...'
                }
                className="h-11 flex-1 rounded-lg border border-slate-200 px-3 text-sm outline-none focus:border-indigo-400"
              />
              <button
                type="submit"
                disabled={loading}
                className="flex h-11 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white disabled:opacity-60"
              >
                <Send size={16} /> {action === 'summarize' ? 'Summarize' : 'Compare'}
              </button>
            </div>
          )}
        </div>
      </form>
    </div>
  )
}
