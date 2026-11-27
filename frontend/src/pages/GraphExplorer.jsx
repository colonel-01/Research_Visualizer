import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import { DataSet, Network } from 'vis-network/standalone'
import { Maximize2, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'
import { getCitationNetwork, getTraversal, getCollaborations, getClusters, getAuthorNetwork } from '../api/graph'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

const colors = {
  Paper: '#2563eb', Author: '#059669', Topic: '#7c3aed',
  Institution: '#d97706', Dataset: '#e11d48', Methodology: '#0891b2',
  Method: '#0891b2', Node: '#64748b',
}

export default function GraphExplorer() {
  const canvasRef = useRef(null)
  const networkRef = useRef(null)
  const [params] = useSearchParams()
  const [initialTarget] = useState(() => params.get('paperId') || '')
  const [target, setTarget] = useState(initialTarget)
  const [mode, setMode] = useState(initialTarget ? 'citations' : 'traversal')
  const [depth, setDepth] = useState(2)
  const [graph, setGraph] = useState({ nodes: [], edges: [] })
  const [selected, setSelected] = useState(null)
  const [loading, setLoading] = useState(Boolean(initialTarget))
  const [error, setError] = useState('')

  const loadGraph = useCallback(async (event) => {
    event?.preventDefault()
    if (!target.trim()) return
    setLoading(true); setError(''); setSelected(null)
    try {
      let data
      if (mode === 'citations') data = await getCitationNetwork(target.trim(), depth)
      else if (mode === 'traversal') data = await getTraversal(target.trim(), depth, 100)
      else if (mode === 'collaborations') data = await getCollaborations(target.trim())
      else if (mode === 'clusters') data = await getClusters(target.trim())
      else data = await getAuthorNetwork(target.trim())
      if (data.clusters) {
        const nodes = [{ id: target, label: 'Topic', name: target, properties: { name: target } }]
        const edges = []
        Object.entries(data.clusters).forEach(([name, ids]) => {
          nodes.push({ id: `method-${name}`, label: 'Methodology', name, properties: { name } })
          edges.push({ source: `method-${name}`, target: target, type: 'BELONGS_TO' })
          ids.forEach((id) => {
            nodes.push({ id, label: 'Paper', title: id, properties: { paper_id: id } })
            edges.push({ source: id, target: `method-${name}`, type: 'USES_METHOD' })
          })
        })
        data = { nodes, edges }
      }
      setGraph({ nodes: data.nodes || [], edges: data.edges || [] })
    } catch (err) { setError(err) }
    finally { setLoading(false) }
  }, [depth, mode, target])

  useEffect(() => {
    if (!initialTarget) return
    let active = true
    const initialLoad = async () => {
      try {
        const data = await getCitationNetwork(initialTarget, 2)
        if (active) setGraph({ nodes: data.nodes || [], edges: data.edges || [] })
      } catch (err) {
        if (active) setError(err)
      } finally {
        if (active) setLoading(false)
      }
    }
    initialLoad()
    return () => { active = false }
  }, [initialTarget])

  useEffect(() => {
    if (!canvasRef.current || !graph.nodes.length) return
    const nodes = new DataSet(graph.nodes.map((node) => {
      const type = node.label || 'Paper'
      const label = node.name || node.title || node.id
      return {
        id: String(node.id),
        label: String(label).length > 32 ? `${String(label).slice(0, 29)}...` : String(label),
        title: node.name || node.title || node.id,
        color: { background: colors[type] || colors.Node, border: colors[type] || colors.Node, highlight: { background: colors[type] || colors.Node, border: '#312e81' } },
        shape: type === 'Author' ? 'dot' : type === 'Topic' ? 'diamond' : type === 'Institution' ? 'box' : 'ellipse',
        data: node,
      }
    }))
    const edges = new DataSet(graph.edges.map((edge, index) => ({
      id: index,
      from: String(edge.source),
      to: String(edge.target),
      label: edge.type || '',
      arrows: 'to',
      color: { color: '#94a3b8', highlight: '#6366f1' },
      font: { size: 9, color: '#64748b', align: 'middle', strokeWidth: 3, strokeColor: '#ffffff' },
    })))
    networkRef.current?.destroy()
    const network = new Network(canvasRef.current, { nodes, edges }, {
      physics: { stabilization: { iterations: 100 }, barnesHut: { gravitationalConstant: -1800, springLength: 140 } },
      interaction: { hover: true, navigationButtons: false, zoomView: true },
      nodes: { borderWidth: 2, font: { size: 12, color: '#0f172a' } },
      edges: { width: 1.2, smooth: { type: 'continuous' } },
    })
    networkRef.current = network
    network.on('selectNode', (event) => {
      const id = event.nodes[0]
      setSelected(nodes.get(id)?.data || { id })
    })
    network.fit({ animation: { duration: 400 } })
  }, [graph])

  const zoom = (factor) => {
    if (!networkRef.current) return
    const scale = networkRef.current.getScale()
    networkRef.current.moveTo({ scale: scale * factor })
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Knowledge graph</h1>
        <p className="mt-1 text-sm text-slate-500">Explore actual Neo4j-backed citation and collaboration relationships.</p>
      </div>
      <form onSubmit={loadGraph} className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 lg:flex-row">
        <input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="Paper ID, author ID, or topic name" className="h-10 flex-1 rounded-lg border border-slate-200 px-3 text-sm" />
        <select value={mode} onChange={(e) => setMode(e.target.value)} className="h-10 rounded-lg border border-slate-200 px-3 text-sm">
          <option value="citations">Citation network</option>
          <option value="traversal">Multi-hop traversal</option>
          <option value="collaborations">Author collaborations</option>
          <option value="clusters">Topic clusters</option>
          <option value="author-network">Author network</option>
        </select>
        <select value={depth} onChange={(e) => setDepth(Number(e.target.value))} className="h-10 rounded-lg border border-slate-200 px-3 text-sm">
          {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n} hop(s)</option>)}
        </select>
        <button type="submit" className="h-10 rounded-lg bg-indigo-600 px-5 text-sm font-semibold text-white">Explore</button>
      </form>
      {error ? <ErrorState error={error} /> : loading ? <LoadingState label="Traversing the knowledge graph..." /> : graph.nodes.length ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
          <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div ref={canvasRef} className="h-[520px] w-full" />
            <div className="absolute left-3 top-3 flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
              <button type="button" onClick={() => zoom(1.2)} className="p-2 text-slate-600" title="Zoom in"><ZoomIn size={16} /></button>
              <button type="button" onClick={() => zoom(0.8)} className="p-2 text-slate-600" title="Zoom out"><ZoomOut size={16} /></button>
              <button type="button" onClick={() => networkRef.current?.fit({ animation: true })} className="p-2 text-slate-600" title="Fit"><Maximize2 size={16} /></button>
              <button type="button" onClick={loadGraph} className="p-2 text-slate-600" title="Reset"><RotateCcw size={16} /></button>
            </div>
            <div className="absolute bottom-3 left-3 flex flex-wrap gap-2 rounded-lg border border-slate-200 bg-white/95 p-2">
              {Object.entries(colors).filter(([key]) => key !== 'Node').map(([type, color]) => <span key={type} className="flex items-center gap-1 text-xs text-slate-600"><i className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />{type}</span>)}
            </div>
          </div>
          <aside className="rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="border-b border-slate-100 pb-3 text-sm font-semibold">Node inspector</h2>
            {selected ? <div className="mt-3 space-y-2 text-sm">
              <p className="font-semibold text-slate-900">{selected.name || selected.title || selected.id}</p>
              {selected.label && <p className="text-xs text-slate-500">Type: {selected.label}</p>}
              {Object.entries(selected.properties || {}).slice(0, 8).map(([key, value]) => <p key={key} className="break-words text-xs text-slate-600"><span className="font-medium">{key}:</span> {String(value)}</p>)}
              {(selected.label === 'Paper' || selected.properties?.paper_id) && <Link to={`/papers/${selected.properties?.paper_id || selected.id}`} className="mt-3 inline-block font-semibold text-indigo-700">Open paper</Link>}
            </div> : <p className="mt-3 text-sm text-slate-500">Select a node to inspect it.</p>}
          </aside>
        </div>
      ) : <EmptyState title="No graph data" text="Enter an existing ID or topic and explore again." />}
    </div>
  )
}
