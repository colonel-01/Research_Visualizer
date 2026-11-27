import { useState } from 'react'
import { Bot, Send, Trash2, User } from 'lucide-react'
import { Link } from 'react-router-dom'
import { askResearch, summarizePaper, comparePapers } from '../api/rag'
import { ErrorState } from '../components/common/States'

export default function ResearchAssistant() {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [paperIds, setPaperIds] = useState('')
  const [action, setAction] = useState('ask')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const send = async (event) => {
    event?.preventDefault()
    if (!question.trim() && action !== 'compare') return
    setLoading(true); setError('')
    try {
      let response
      if (action === 'summarize') response = await summarizePaper(question.trim())
      else if (action === 'compare') {
        const ids = paperIds.split(',').map((value) => value.trim()).filter(Boolean)
        response = await comparePapers(ids)
      } else {
        const ids = paperIds.split(',').map((value) => value.trim()).filter(Boolean)
        response = await askResearch({ question: question.trim(), paper_ids: ids.length ? ids : null })
      }
      const answer = response.answer || response.summary || response.comparison || ''
      setMessages((current) => {
        const next = [...current]
        if (action === 'ask') next.push({ role: 'user', content: question })
        else next.push({ role: 'user', content: action === 'summarize' ? `Summarize paper ${question}` : `Compare papers ${paperIds}` })
        next.push({ role: 'assistant', content: answer, sources: response.sources || [] })
        return next
      })
      setQuestion('')
    } catch (err) { setError(err) }
    finally { setLoading(false) }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div className="flex items-start justify-between">
        <div><h1 className="text-2xl font-bold">AI Research Assistant</h1><p className="mt-1 text-sm text-slate-500">Answers and summaries generated from the existing RAG backend.</p></div>
        <button type="button" onClick={() => setMessages([])} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600"><Trash2 size={15} /> Clear</button>
      </div>
      {error && <ErrorState error={error} />}
      <div className="min-h-[420px] rounded-xl border border-slate-200 bg-white p-5">
        {messages.length === 0 ? (
          <div className="flex h-[380px] items-center justify-center text-center">
            <div><span className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Bot size={23} /></span><p className="mt-3 font-semibold">Start a research conversation</p><p className="mt-1 text-sm text-slate-500">Use a question, summarize a paper ID, or compare comma-separated paper IDs.</p></div>
          </div>
        ) : <div className="space-y-5">
          {messages.map((message, index) => (
            <div key={index} className={`flex gap-3 ${message.role === 'user' ? 'justify-end' : ''}`}>
              {message.role === 'assistant' && <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700"><Bot size={16} /></span>}
              <div className={`max-w-[85%] ${message.role === 'user' ? 'rounded-lg bg-slate-900 px-4 py-3 text-sm text-white' : 'text-sm leading-6 text-slate-700'}`}>
                <div className="whitespace-pre-wrap">{message.content}</div>
                {message.sources?.length > 0 && <div className="mt-4 border-t border-slate-200 pt-3"><p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">Sources</p><div className="space-y-1">{message.sources.map((source) => <Link key={source.paper_id} to={`/papers/${source.paper_id}`} className="block text-xs font-medium text-indigo-700 hover:underline">{source.title || source.paper_id}{source.year ? ` (${source.year})` : ''}</Link>)}</div></div>}
              </div>
              {message.role === 'user' && <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100"><User size={16} /></span>}
            </div>
          ))}
          {loading && <p className="pl-11 text-sm text-slate-500">Generating response...</p>}
        </div>}
      </div>
      <form onSubmit={send} className="rounded-xl border border-slate-200 bg-white p-3">
        <div className="mb-2 flex gap-2">
          {[['ask', 'Ask'], ['summarize', 'Summarize'], ['compare', 'Compare']].map(([value, label]) => <button type="button" key={value} onClick={() => setAction(value)} className={`rounded-md px-3 py-1.5 text-xs font-semibold ${action === value ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:bg-slate-50'}`}>{label}</button>)}
        </div>
        {action !== 'ask' && <input value={paperIds} onChange={(e) => setPaperIds(e.target.value)} placeholder={action === 'summarize' ? 'Paper ID is entered in the question field' : 'Comma-separated paper IDs'} className="mb-2 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm" />}
        <div className="flex gap-2">
          <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={action === 'summarize' ? 'Enter paper ID...' : action === 'compare' ? 'Optional prompt; paper IDs above' : 'Ask a research question...'} className="h-11 flex-1 rounded-lg border border-slate-200 px-3 text-sm outline-none focus:border-indigo-400" />
          <button type="submit" disabled={loading} className="flex h-11 items-center gap-2 rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white disabled:opacity-60"><Send size={16} /> Send</button>
        </div>
      </form>
    </div>
  )
}
