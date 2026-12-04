import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { DataSet, Network } from 'vis-network/standalone'
import { Maximize2, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'
import {
  getAuthorNetwork,
  getCitationNetwork,
  getClusters,
  getNeighborhood,
  getShortestPath,
  getTraversal,
} from '../api/graph'
import { listPapers } from '../api/papers'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

const NODE_TYPES = ['Paper', 'Author', 'Topic']
const NODE_COLORS = {
  Paper: '#2563eb',
  Author: '#059669',
  Topic: '#7c3aed',
  Methodology: '#0891b2',
}
const EDGE_COLORS = {
  AUTHORED: '#059669',
  HAS_TOPIC: '#7c3aed',
  CITES: '#dc2626',
  RELATED_TO: '#2563eb',
  COAUTHORED_ON: '#10b981',
  USES_METHOD: '#0891b2',
}

function nodeTooltip(node) {
  const details = Object.entries(node.properties || {})
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .slice(0, 8)
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') : value}`)
  return [node.label, node.name, ...details].join('\n')
}

export default function GraphExplorer() {
  const canvasRef = useRef(null)
  const networkRef = useRef(null)
  const [params] = useSearchParams()
  const initialPaperId = params.get('paperId') || ''
  const initialLoadStarted = useRef(false)

  const [target, setTarget] = useState(initialPaperId)
  const [secondTarget, setSecondTarget] = useState('')
  const [mode, setMode] = useState('neighborhood')
  const [depth, setDepth] = useState(1)
  const [nodeTypes, setNodeTypes] = useState(NODE_TYPES)
  const [recentPapers, setRecentPapers] = useState([])
  const [activeNode, setActiveNode] = useState(null)
  const [graph, setGraph] = useState({ nodes: [], edges: [] })
  const [selected, setSelected] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listPapers({ limit: 15 })
      .then((data) => setRecentPapers(Array.isArray(data) ? data : []))
      .catch(() => {})
  }, [])

  const visibleGraph = useMemo(() => {
    const rootId = activeNode?.key || target.trim()
    const nodes = graph.nodes.filter(
      (node) =>
        nodeTypes.includes(node.label) ||
        node.label === 'Methodology' ||
        node.id === rootId,
    )
    const ids = new Set(nodes.map((node) => String(node.id)))
    return {
      nodes,
      edges: graph.edges.filter(
        (edge) => ids.has(String(edge.source)) && ids.has(String(edge.target)),
      ),
    }
  }, [activeNode, graph, nodeTypes, target])

  const loadGraph = useCallback(
    async (event) => {
      event?.preventDefault()
      const trimmed = target.trim()
      if (!trimmed) {
        setError(
          mode === 'clusters' || mode === 'author-network'
            ? 'Enter a topic name to explore.'
            : 'Enter an existing MongoDB paper ID to explore its graph.',
        )
        return
      }

      setLoading(true)
      setError('')
      setSelected(null)
      setActiveNode(null)

      try {
        let nextGraph = { nodes: [], edges: [] }

        if (mode === 'citations') {
          nextGraph = await getCitationNetwork(trimmed, depth)
        } else if (mode === 'clusters') {
          const clusterData = await getClusters(trimmed)
          const nodes = [{ id: trimmed, label: 'Topic', name: trimmed }]
          const seenPapers = new Set()
          const edges = []
          for (const [methodName, paperIds] of Object.entries(clusterData.clusters || {})) {
            const methodId = `method:${methodName}`
            nodes.push({ id: methodId, label: 'Methodology', name: methodName })
            edges.push({ source: methodId, target: trimmed, type: 'HAS_TOPIC' })
            for (const pid of paperIds || []) {
              if (!seenPapers.has(pid)) {
                seenPapers.add(pid)
                nodes.push({ id: pid, label: 'Paper', name: pid, properties: { paper_id: pid } })
              }
              edges.push({ source: pid, target: methodId, type: 'USES_METHOD' })
            }
          }
          nextGraph = nodes.length > 1 ? { nodes, edges } : { nodes: [], edges: [] }
        } else if (mode === 'author-network') {
          nextGraph = await getAuthorNetwork(trimmed)
        } else if (mode === 'path') {
          const trimmedSecond = secondTarget.trim()
          if (!trimmedSecond) {
            setError('Enter both source and target paper IDs for shortest citation path.')
            setLoading(false)
            return
          }
          const pathRes = await getShortestPath(trimmed, trimmedSecond)
          const pathIds = pathRes.path || []
          const nodes = pathIds.map((pid) => ({
            id: pid,
            label: 'Paper',
            name: pid,
            properties: { paper_id: pid },
          }))
          const edges = pathIds.slice(0, -1).map((pid, idx) => ({
            source: pid,
            target: pathIds[idx + 1],
            type: 'CITES',
          }))
          nextGraph = { nodes, edges }
        } else {
          nextGraph = await getTraversal(trimmed, depth, 100, nodeTypes)
        }

        const normalized = {
          nodes: nextGraph.nodes || [],
          edges: nextGraph.edges || [],
        }
        setGraph(normalized)
        if (!normalized.nodes.length) {
          setError('No persisted Neo4j graph data was found for this query.')
        }
      } catch (err) {
        setGraph({ nodes: [], edges: [] })
        setError(err)
      } finally {
        setLoading(false)
      }
    },
    [depth, mode, nodeTypes, secondTarget, target],
  )

  useEffect(() => {
    if (initialLoadStarted.current || !initialPaperId) return
    initialLoadStarted.current = true
    void loadGraph()
  }, [initialPaperId, loadGraph])

  const loadNeighborhoodFor = useCallback(
    async (label, id) => {
      if (!label || !id) return
      setLoading(true)
      setError('')
      setActiveNode({ type: label, key: id })
      try {
        const data = await getNeighborhood(label, id, 1, 100, nodeTypes)
        setGraph({ nodes: data.nodes || [], edges: data.edges || [] })
        if (!(data.nodes || []).length) {
          setError('No persisted neighborhood was found for this node.')
        }
      } catch (err) {
        setError(err)
      } finally {
        setLoading(false)
      }
    },
    [nodeTypes],
  )

  const reloadCurrent = useCallback(() => {
    if (activeNode) {
      void loadNeighborhoodFor(activeNode.type, activeNode.key)
    } else {
      void loadGraph()
    }
  }, [activeNode, loadGraph, loadNeighborhoodFor])

  useEffect(() => {
    if (!canvasRef.current || !visibleGraph.nodes.length) return undefined

    const nodes = new DataSet(
      visibleGraph.nodes.map((node) => {
        const color = NODE_COLORS[node.label] || '#64748b'
        const displayName = node.name || node.title || node.id
        return {
          id: String(node.id),
          label: displayName.length > 36 ? `${displayName.slice(0, 33)}...` : displayName,
          title: nodeTooltip(node),
          color: {
            background: color,
            border: color,
            highlight: { background: color, border: '#111827' },
          },
          shape:
            node.label === 'Author'
              ? 'dot'
              : node.label === 'Topic'
                ? 'diamond'
                : 'box',
          data: node,
        }
      }),
    )

    const edges = new DataSet(
      visibleGraph.edges.map((edge, index) => ({
        id: `${edge.source}:${edge.type}:${edge.target}:${index}`,
        from: String(edge.source),
        to: String(edge.target),
        label: edge.type || '',
        title: `${edge.type || 'Relationship'}${
          edge.properties?.score != null
            ? ` (cosine ${Number(edge.properties.score).toFixed(3)})`
            : ''
        }`,
        arrows: 'to',
        color: { color: EDGE_COLORS[edge.type] || '#94a3b8', highlight: '#111827' },
        font: {
          size: 10,
          color: '#334155',
          align: 'middle',
          strokeWidth: 3,
          strokeColor: '#ffffff',
        },
      })),
    )

    networkRef.current?.destroy()
    const network = new Network(
      canvasRef.current,
      { nodes, edges },
      {
        physics: {
          stabilization: { iterations: 80 },
          barnesHut: { gravitationalConstant: -2200, springLength: 150 },
        },
        interaction: { hover: true, navigationButtons: false, zoomView: true },
        nodes: { borderWidth: 2, font: { size: 12, color: '#0f172a' } },
        edges: { width: 1.5, smooth: { type: 'continuous' } },
      },
    )
    networkRef.current = network
    network.on('selectNode', (event) => {
      setSelected(nodes.get(event.nodes[0])?.data || null)
    })
    network.once('stabilizationIterationsDone', () => {
      network.fit({ animation: { duration: 300 } })
    })

    return () => {
      network.destroy()
      if (networkRef.current === network) networkRef.current = null
    }
  }, [visibleGraph])

  useEffect(() => () => networkRef.current?.destroy(), [])

  const toggleNodeType = (type) => {
    setNodeTypes((current) =>
      current.includes(type)
        ? current.filter((value) => value !== type)
        : [...current, type],
    )
  }

  const zoom = (factor) => {
    if (!networkRef.current) return
    networkRef.current.moveTo({ scale: networkRef.current.getScale() * factor })
  }

  const isTopicMode = mode === 'clusters' || mode === 'author-network'

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Knowledge graph</h1>
        <p className="mt-1 text-sm text-slate-500">
          Explore persisted Neo4j papers, authors, topics, citations, methodology clusters, and
          shortest citation paths.
        </p>
      </div>

      <form
        onSubmit={loadGraph}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-4"
      >
        <div className="flex flex-col gap-3 lg:flex-row">
          <input
            value={target}
            onChange={(event) => setTarget(event.target.value)}
            placeholder={
              isTopicMode
                ? 'Topic name (e.g. Deep Learning)'
                : mode === 'path'
                  ? 'First MongoDB paper ID'
                  : 'MongoDB paper ID'
            }
            className="h-10 flex-1 rounded-lg border border-slate-200 px-3 text-sm"
          />
          {mode === 'path' && (
            <input
              value={secondTarget}
              onChange={(event) => setSecondTarget(event.target.value)}
              placeholder="Second MongoDB paper ID"
              className="h-10 flex-1 rounded-lg border border-slate-200 px-3 text-sm"
            />
          )}
          <select
            value={mode}
            onChange={(event) => setMode(event.target.value)}
            className="h-10 rounded-lg border border-slate-200 px-3 text-sm"
            aria-label="Graph view"
          >
            <option value="neighborhood">Paper neighborhood</option>
            <option value="citations">Citation network</option>
            <option value="clusters">Topic methodology clusters</option>
            <option value="author-network">Topic author network</option>
            <option value="path">Shortest citation path</option>
          </select>
          {(mode === 'neighborhood' || mode === 'citations') && (
            <select
              value={depth}
              onChange={(event) => setDepth(Number(event.target.value))}
              className="h-10 rounded-lg border border-slate-200 px-3 text-sm"
              aria-label="Graph depth"
            >
              {[1, 2, 3, 4].map((value) => (
                <option key={value} value={value}>
                  {value} hop(s)
                </option>
              ))}
            </select>
          )}
          <button
            type="submit"
            className="h-10 rounded-lg bg-indigo-600 px-5 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            Explore
          </button>
        </div>

        {!isTopicMode && recentPapers.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-500">Quick pick paper:</span>
            <select
              value=""
              onChange={(e) => {
                if (e.target.value) setTarget(e.target.value)
              }}
              className="max-w-md rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs"
            >
              <option value="">Select a stored paper...</option>
              {recentPapers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title} ({p.year || 'N/A'})
                </option>
              ))}
            </select>
          </div>
        )}
      </form>

      <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-white px-4 py-3">
        <span className="text-sm font-semibold text-slate-700">Show node types:</span>
        {NODE_TYPES.map((type) => (
          <label key={type} className="flex items-center gap-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={nodeTypes.includes(type)}
              onChange={() => toggleNodeType(type)}
            />
            <span
              className="h-3 w-3 rounded-full"
              style={{ backgroundColor: NODE_COLORS[type] }}
            />
            {type}
          </label>
        ))}
      </div>

      {loading ? (
        <LoadingState label="Loading persisted graph data..." />
      ) : error ? (
        <ErrorState error={error} onRetry={reloadCurrent} />
      ) : visibleGraph.nodes.length ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div ref={canvasRef} className="h-[560px] w-full" />
            <div className="absolute left-3 top-3 flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
              <button
                type="button"
                onClick={() => zoom(1.2)}
                className="p-2 text-slate-600"
                title="Zoom in"
              >
                <ZoomIn size={16} />
              </button>
              <button
                type="button"
                onClick={() => zoom(0.8)}
                className="p-2 text-slate-600"
                title="Zoom out"
              >
                <ZoomOut size={16} />
              </button>
              <button
                type="button"
                onClick={() => networkRef.current?.fit({ animation: true })}
                className="p-2 text-slate-600"
                title="Fit graph"
              >
                <Maximize2 size={16} />
              </button>
              <button
                type="button"
                onClick={reloadCurrent}
                className="p-2 text-slate-600"
                title="Reload graph"
              >
                <RotateCcw size={16} />
              </button>
            </div>
            <div className="absolute bottom-3 left-3 flex flex-wrap gap-3 rounded-lg border border-slate-200 bg-white/95 p-2">
              {Object.entries(EDGE_COLORS).map(([type, color]) => (
                <span key={type} className="flex items-center gap-1 text-xs text-slate-600">
                  <i className="h-2 w-5" style={{ backgroundColor: color }} />
                  {type}
                </span>
              ))}
            </div>
          </div>

          <aside className="rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="border-b border-slate-100 pb-3 text-sm font-semibold">Node details</h2>
            {selected ? (
              <div className="mt-3 space-y-2 text-sm">
                <p className="font-semibold text-slate-900">
                  {selected.name || selected.title || selected.id}
                </p>
                <p className="text-xs text-slate-500">Type: {selected.label}</p>
                {Object.entries(selected.properties || {})
                  .filter(([, value]) => value != null && value !== '')
                  .slice(0, 10)
                  .map(([key, value]) => (
                    <p key={key} className="break-words text-xs text-slate-600">
                      <span className="font-medium">{key}:</span>{' '}
                      {Array.isArray(value) ? value.join(', ') : String(value)}
                    </p>
                  ))}
                {NODE_TYPES.includes(selected.label) && (
                  <button
                    type="button"
                    onClick={() => void loadNeighborhoodFor(selected.label, selected.id)}
                    className="mt-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white"
                  >
                    Explore this node&apos;s neighborhood
                  </button>
                )}
                {selected.label === 'Paper' && (
                  <Link
                    to={`/papers/${selected.properties?.paper_id || selected.id}`}
                    className="block pt-1 text-xs font-semibold text-indigo-700"
                  >
                    Open paper details
                  </Link>
                )}
              </div>
            ) : (
              <p className="mt-3 text-sm text-slate-500">
                Select a graph node to inspect it and load its neighborhood.
              </p>
            )}
            <p className="mt-5 border-t border-slate-100 pt-3 text-xs text-slate-500">
              Displaying {visibleGraph.nodes.length} persisted nodes and {visibleGraph.edges.length}{' '}
              persisted relationships.
            </p>
          </aside>
        </div>
      ) : (
        <EmptyState
          title="No graph data"
          text="No persisted graph nodes were returned. Confirm Neo4j is connected and that this paper has completed graph sync."
        />
      )}
    </div>
  )
}
