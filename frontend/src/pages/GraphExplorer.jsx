import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { DataSet, Network } from 'vis-network/standalone'
import {
  ArrowRight,
  BookOpen,
  Compass,
  FileText,
  GitFork,
  Hand,
  Layers,
  Maximize2,
  MousePointerClick,
  Network as NetworkIcon,
  Route,
  RotateCcw,
  Tag,
  User,
  Users,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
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

// One visual identity per node type: colour + shape + plain-language meaning.
const NODE_STYLES = {
  Paper: { color: '#2f6690', soft: '#e6eff6', ink: '#173a55', shape: 'box', icon: FileText, plural: 'papers', meaning: 'A research paper' },
  Author: { color: '#c8553d', soft: '#fbe9e4', ink: '#6e2a1c', shape: 'dot', icon: User, plural: 'authors', meaning: 'A person who wrote papers' },
  Topic: { color: '#7b5ea7', soft: '#efe9f7', ink: '#3f2d5c', shape: 'hexagon', icon: Tag, plural: 'topics', meaning: 'A research subject' },
  Methodology: { color: '#2a9d8f', soft: '#e2f4f1', ink: '#145049', shape: 'diamond', icon: Layers, plural: 'methods', meaning: 'A method or technique' },
  Dataset: { color: '#b08a1e', soft: '#f7f0dc', ink: '#5a460c', shape: 'triangle', icon: Layers, plural: 'datasets', meaning: 'A dataset used in experiments' },
  Institution: { color: '#6b7280', soft: '#eef0f2', ink: '#374151', shape: 'square', icon: Users, plural: 'institutions', meaning: 'An affiliated organisation' },
}
const FALLBACK_STYLE = { color: '#7b7363', soft: '#f2eee5', ink: '#2e2a24', shape: 'dot', icon: Layers, plural: 'other', meaning: '' }
const styleOf = (type) => NODE_STYLES[type] || FALLBACK_STYLE

// Relationship types rendered as readable sentences.
const EDGE_STYLES = {
  CITES: { color: '#c0392b', verb: 'cites', help: 'Paper → paper it references' },
  RELATED_TO: { color: '#2f6690', verb: 'similar to', help: 'Semantically similar content', dashes: [6, 5] },
  AUTHORED: { color: '#c8553d', verb: 'wrote', help: 'Author → their paper' },
  HAS_TOPIC: { color: '#7b5ea7', verb: 'is about', help: 'Paper → its topic' },
  USES_METHOD: { color: '#2a9d8f', verb: 'uses method', help: 'Paper → technique applied' },
  COAUTHORED_ON: { color: '#d98a6f', verb: 'co-authored with', help: 'Authors who wrote together', dashes: [2, 4] },
  USES_DATASET: { color: '#b08a1e', verb: 'uses dataset', help: 'Paper → data it evaluates on' },
  AFFILIATED_WITH: { color: '#6b7280', verb: 'affiliated with', help: 'Author → institution' },
}
const edgeStyleOf = (type) =>
  EDGE_STYLES[type] || { color: '#a59c8a', verb: (type || 'related').toLowerCase().replaceAll('_', ' '), help: '' }

const MODES = [
  {
    value: 'neighborhood',
    title: 'Paper neighborhood',
    icon: Compass,
    help: 'Everything directly connected to one paper: its authors, topics, citations and similar papers.',
  },
  {
    value: 'citations',
    title: 'Citation network',
    icon: GitFork,
    help: 'Only the citation chain: which papers this one cites and which cite it.',
  },
  {
    value: 'clusters',
    title: 'Methodology clusters',
    icon: Layers,
    help: 'For a topic, groups its papers by the methods they use.',
  },
  {
    value: 'author-network',
    title: 'Author network',
    icon: Users,
    help: 'For a topic, who works on it and who collaborates with whom.',
  },
  {
    value: 'path',
    title: 'Shortest citation path',
    icon: Route,
    help: 'The shortest chain of citations linking two papers.',
  },
]

const PROPERTY_LABELS = {
  paper_id: 'Paper ID',
  author_id: 'Author ID',
  topic_id: 'Topic ID',
  citation_count: 'Citations',
  year: 'Year',
  venue: 'Venue',
  doi: 'DOI',
  openalex_id: 'OpenAlex ID',
  arxiv_id: 'arXiv ID',
  h_index: 'h-index',
  paper_count: 'Papers',
}
const humanizeKey = (key) =>
  PROPERTY_LABELS[key] || key.replaceAll('_', ' ').replace(/^\w/, (c) => c.toUpperCase())

const formatValue = (value) => (Array.isArray(value) ? value.join(', ') : String(value))

function nodeTooltip(node) {
  const style = styleOf(node.label)
  const details = Object.entries(node.properties || {})
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .slice(0, 6)
    .map(([key, value]) => `${humanizeKey(key)}: ${formatValue(value)}`)
  return [`${node.label || 'Node'} — ${node.name || node.title || node.id}`, style.meaning, '', ...details]
    .filter((line, i, all) => line !== '' || (i > 0 && i < all.length - 1))
    .join('\n')
}

function truncate(text, max) {
  const value = String(text ?? '')
  return value.length > max ? `${value.slice(0, max - 1)}…` : value
}

export default function GraphExplorer() {
  const canvasRef = useRef(null)
  const networkRef = useRef(null)
  const [params] = useSearchParams()
  const initialPaperId = params.get('paperId') || ''
  const urlLoadedRef = useRef('')

  const [target, setTarget] = useState(initialPaperId)
  const [secondTarget, setSecondTarget] = useState('')
  const [mode, setMode] = useState('neighborhood')
  const [depth, setDepth] = useState(1)
  const [nodeTypes, setNodeTypes] = useState(NODE_TYPES)
  const [recentPapers, setRecentPapers] = useState([])
  const [activeNode, setActiveNode] = useState(null)
  const [graph, setGraph] = useState({ nodes: [], edges: [] })
  // Root of the graph currently on screen (NOT the live text box value, so
  // typing in the box doesn't rebuild the whole vis-network on every key)
  const [loadedRootId, setLoadedRootId] = useState('')
  const [selected, setSelected] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    listPapers({ limit: 15 })
      .then((data) => setRecentPapers(Array.isArray(data) ? data : []))
      .catch(() => {})
  }, [])

  const rootId = activeNode?.key || loadedRootId

  const visibleGraph = useMemo(() => {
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
  }, [graph, nodeTypes, rootId])

  // Counts for the summary chips and legend
  const typeCounts = useMemo(() => {
    const counts = {}
    for (const node of visibleGraph.nodes) counts[node.label] = (counts[node.label] || 0) + 1
    return counts
  }, [visibleGraph])
  const edgeCounts = useMemo(() => {
    const counts = {}
    for (const edge of visibleGraph.edges) counts[edge.type] = (counts[edge.type] || 0) + 1
    return counts
  }, [visibleGraph])

  // Relationships of the selected node, phrased as sentences
  const selectedConnections = useMemo(() => {
    if (!selected) return []
    const id = String(selected.id)
    const byId = new Map(visibleGraph.nodes.map((n) => [String(n.id), n]))
    return visibleGraph.edges
      .filter((e) => String(e.source) === id || String(e.target) === id)
      .map((e) => {
        const outgoing = String(e.source) === id
        const other = byId.get(String(outgoing ? e.target : e.source))
        return { type: e.type, outgoing, other }
      })
      .filter((c) => c.other)
  }, [selected, visibleGraph])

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
        setLoadedRootId(trimmed)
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

  // Load from ?paperId= on first render AND whenever the URL param changes.
  // Syncing the text box is done during render (React's recommended
  // "adjust state on prop change" pattern), the fetch in an effect.
  const [urlPaperId, setUrlPaperId] = useState(initialPaperId)
  if (initialPaperId !== urlPaperId) {
    setUrlPaperId(initialPaperId)
    if (initialPaperId) setTarget(initialPaperId)
  }
  useEffect(() => {
    if (!initialPaperId || urlLoadedRef.current === initialPaperId) return
    if (target.trim() !== initialPaperId) return
    urlLoadedRef.current = initialPaperId
    // Fetching for a URL change is exactly what effects are for
    // oxlint-disable-next-line react/set-state-in-effect
    void loadGraph()
  }, [initialPaperId, target, loadGraph])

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

    const degree = new Map()
    for (const edge of visibleGraph.edges) {
      degree.set(String(edge.source), (degree.get(String(edge.source)) || 0) + 1)
      degree.set(String(edge.target), (degree.get(String(edge.target)) || 0) + 1)
    }
    // Symmetric relationships stored in both directions (A similar-to B and
    // B similar-to A) are drawn once, so their lines and words don't stack.
    const SYMMETRIC = new Set(['RELATED_TO', 'COAUTHORED_ON'])
    const seenPairs = new Set()
    const drawnEdges = visibleGraph.edges.filter((edge) => {
      const a = String(edge.source)
      const b = String(edge.target)
      const key = SYMMETRIC.has(edge.type)
        ? `${edge.type}:${[a, b].sort().join('|')}`
        : `${edge.type}:${a}|${b}`
      if (seenPairs.has(key)) return false
      seenPairs.add(key)
      return true
    })
    // Several relationships between the same two nodes (e.g. "cites" and
    // "similar to") get increasingly bent curves so lines and words separate.
    const pairSlot = new Map()
    const pairCount = new Map()
    drawnEdges.forEach((edge, index) => {
      const pair = [String(edge.source), String(edge.target)].sort().join('|')
      const slot = pairCount.get(pair) || 0
      pairCount.set(pair, slot + 1)
      pairSlot.set(index, slot)
    })
    const root = String(rootId)

    const nodeView = (node, dimmed = false) => {
      const style = styleOf(node.label)
      const id = String(node.id)
      const isRoot = id === root
      const displayName = node.name || node.title || node.id
      const deg = degree.get(id) || 0
      const base = {
        id,
        title: nodeTooltip(node),
        shape: style.shape,
        opacity: dimmed ? 0.15 : 1,
        data: node,
      }
      if (style.shape === 'box') {
        return {
          ...base,
          label: truncate(displayName, isRoot ? 80 : 64),
          color: {
            background: isRoot ? style.color : style.soft,
            border: style.color,
            highlight: { background: isRoot ? style.color : '#ffffff', border: '#13110e' },
            hover: { background: isRoot ? style.color : '#ffffff', border: style.color },
          },
          font: {
            color: isRoot ? '#ffffff' : style.ink,
            size: isRoot ? 19 : 16,
            face: 'Instrument Sans, sans-serif',
            bold: { color: isRoot ? '#ffffff' : style.ink },
          },
          borderWidth: isRoot ? 3 : 2,
          margin: { top: 10, bottom: 10, left: 14, right: 14 },
          widthConstraint: { maximum: isRoot ? 270 : 220 },
          shapeProperties: { borderRadius: 8 },
          shadow: isRoot
            ? { enabled: true, color: 'rgba(47,102,144,0.35)', size: 18, x: 0, y: 4 }
            : { enabled: true, color: 'rgba(46,42,36,0.10)', size: 6, x: 0, y: 2 },
        }
      }
      return {
        ...base,
        label: truncate(displayName, 36),
        size: (isRoot ? 30 : 17) + Math.min(14, deg * 2),
        color: {
          background: style.color,
          border: isRoot ? '#f2c14e' : '#ffffff',
          highlight: { background: style.color, border: '#13110e' },
          hover: { background: style.color, border: '#13110e' },
        },
        borderWidth: isRoot ? 4 : 2,
        font: {
          color: style.ink,
          size: 16,
          face: 'Instrument Sans, sans-serif',
          strokeWidth: 5,
          strokeColor: '#fffdf9',
          vadjust: 4,
        },
        shadow: { enabled: true, color: 'rgba(46,42,36,0.15)', size: 6, x: 0, y: 2 },
      }
    }

    const edgeView = (edge, index, dimmed = false, emphasised = false) => {
      const style = edgeStyleOf(edge.type)
      const score =
        edge.properties?.score != null ? ` (similarity ${Number(edge.properties.score).toFixed(2)})` : ''
      return {
        id: `${edge.source}:${edge.type}:${edge.target}:${index}`,
        from: String(edge.source),
        to: String(edge.target),
        label: emphasised ? style.verb : '',
        title: `${style.verb}${score}${style.help ? `\n${style.help}` : ''}`,
        arrows: { to: { enabled: edge.type !== 'RELATED_TO' && edge.type !== 'COAUTHORED_ON', scaleFactor: 0.55 } },
        dashes: style.dashes || false,
        smooth: (() => {
          const slot = pairSlot.get(index) || 0
          // keep the bend direction consistent regardless of arrow direction
          const forward = String(edge.source) < String(edge.target)
          const clockwise = (slot % 2 === 0) === forward
          return {
            enabled: true,
            type: clockwise ? 'curvedCW' : 'curvedCCW',
            roundness: slot === 0 ? 0.08 : 0.08 + Math.ceil(slot / 2) * 0.32,
          }
        })(),
        width: emphasised ? 3.2 : edge.type === 'CITES' ? 2.2 : 1.6,
        color: {
          color: style.color,
          highlight: style.color,
          hover: style.color,
          opacity: dimmed ? 0.07 : 0.75,
        },
        font: {
          size: 13,
          color: dimmed ? 'rgba(93,86,73,0.15)' : '#5d5649',
          face: 'Instrument Sans, sans-serif',
          align: 'horizontal',
          background: 'rgba(255,253,249,0.95)',
          strokeWidth: 0,
        },
      }
    }

    const nodes = new DataSet(visibleGraph.nodes.map((node) => nodeView(node)))
    const edges = new DataSet(drawnEdges.map((edge, index) => edgeView(edge, index)))

    networkRef.current?.destroy()
    const network = new Network(
      canvasRef.current,
      { nodes, edges },
      {
        // Physics is only used to compute the layout. It runs to completion
        // before the first frame is drawn and is then switched off, so the
        // graph appears already settled and never drifts or spins.
        physics: {
          solver: 'forceAtlas2Based',
          forceAtlas2Based: {
            gravitationalConstant: -150,
            centralGravity: 0.006,
            springLength: 150,
            springConstant: 0.045,
            avoidOverlap: 1,
          },
          stabilization: { enabled: true, iterations: 600, updateInterval: 50, fit: true },
        },
        layout: { randomSeed: 7, improvedLayout: true },
        interaction: {
          hover: true,
          navigationButtons: false,
          zoomView: true,
          tooltipDelay: 120,
          hoverConnectedEdges: true,
        },
        edges: { smooth: { enabled: true, type: 'curvedCW', roundness: 0.12 }, selectionWidth: 1.5 },
      },
    )
    networkRef.current = network

    // Focus mode: selecting a node fades everything not directly connected to it
    const focus = (nodeId) => {
      const connectedNodes = new Set([nodeId, ...network.getConnectedNodes(nodeId).map(String)])
      const connectedEdges = new Set(network.getConnectedEdges(nodeId).map(String))
      nodes.update(
        visibleGraph.nodes.map((node) => nodeView(node, !connectedNodes.has(String(node.id)))),
      )
      edges.update(
        drawnEdges.map((edge, index) => {
          const view = edgeView(edge, index)
          const hit = connectedEdges.has(view.id)
          return edgeView(edge, index, !hit, hit)
        }),
      )
    }
    const unfocus = () => {
      nodes.update(visibleGraph.nodes.map((node) => nodeView(node)))
      edges.update(drawnEdges.map((edge, index) => edgeView(edge, index)))
    }

    network.on('selectNode', (event) => {
      const id = event.nodes[0]
      setSelected(nodes.get(id)?.data || null)
      focus(String(id))
    })
    network.on('deselectNode', () => unfocus())
    network.on('hoverNode', () => {
      if (canvasRef.current) canvasRef.current.style.cursor = 'pointer'
    })
    network.on('blurNode', () => {
      if (canvasRef.current) canvasRef.current.style.cursor = 'grab'
    })
    network.once('stabilizationIterationsDone', () => {
      network.setOptions({ physics: false })
      network.fit()
      // Large graphs would otherwise be shrunk until labels are unreadable;
      // keep a readable minimum zoom (pan, scroll or "Fit graph" to see all).
      const MIN_READABLE_SCALE = 0.75
      if (network.getScale() < MIN_READABLE_SCALE) {
        const centre = nodes.get(root) ? network.getPosition(root) : network.getViewPosition()
        network.moveTo({ scale: MIN_READABLE_SCALE, position: centre })
      }
    })

    return () => {
      network.destroy()
      if (networkRef.current === network) networkRef.current = null
    }
  }, [visibleGraph, rootId])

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

  const fitGraph = () => networkRef.current?.fit({ animation: true })

  const isTopicMode = mode === 'clusters' || mode === 'author-network'
  const activeMode = MODES.find((m) => m.value === mode) || MODES[0]
  const hasLoaded = Boolean(loadedRootId) || Boolean(activeNode)
  const selectedStyle = selected ? styleOf(selected.label) : null
  const SelectedIcon = selectedStyle?.icon

  const fieldLabel = 'mb-1.5 block text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-500'
  const inputClass =
    'h-11 w-full rounded-lg border border-slate-200 px-3.5 text-sm placeholder:text-slate-400'

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-indigo-700">
            Neo4j · Knowledge graph
          </p>
          <h1 className="mt-2">Knowledge graph</h1>
          <p className="mt-2 text-sm text-slate-500">
            See how papers, authors and topics connect. Pick a view, choose a starting point, then
            click any node to focus on its connections.
          </p>
        </div>
      </div>

      <form
        onSubmit={loadGraph}
        className="space-y-5 rounded-xl border border-slate-200 bg-white p-5"
      >
        {/* Step 1 — view */}
        <div>
          <p className={fieldLabel}>
            <span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-slate-900 text-[10px] text-white">
              1
            </span>
            Choose a view
          </p>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5" role="radiogroup" aria-label="Graph view">
            {MODES.map(({ value, title, icon: Icon }) => {
              const active = value === mode
              return (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => setMode(value)}
                  className={`flex items-center gap-2.5 rounded-lg border px-3 py-2.5 text-left text-[13px] font-medium transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-900 ring-2 ring-indigo-100'
                      : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  <Icon size={16} className={active ? 'text-indigo-600' : 'text-slate-400'} />
                  {title}
                </button>
              )
            })}
          </div>
          <p className="mt-2 text-xs leading-5 text-slate-500">{activeMode.help}</p>
        </div>

        {/* Step 2 — starting point */}
        <div>
          <p className={fieldLabel}>
            <span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-slate-900 text-[10px] text-white">
              2
            </span>
            {isTopicMode ? 'Pick a topic' : mode === 'path' ? 'Pick two papers' : 'Pick a paper'}
          </p>
          <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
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
              className={`${inputClass} ${isTopicMode ? '' : 'font-mono'} flex-1`}
            />
            {mode === 'path' && (
              <>
                <ArrowRight size={18} className="hidden shrink-0 self-center text-slate-400 lg:block" />
                <input
                  value={secondTarget}
                  onChange={(event) => setSecondTarget(event.target.value)}
                  placeholder="Second MongoDB paper ID"
                  className={`${inputClass} flex-1 font-mono`}
                />
              </>
            )}
            {(mode === 'neighborhood' || mode === 'citations') && (
              <div className="shrink-0">
                <span className="mb-1 block text-[11px] font-medium text-slate-500">How far to look</span>
                <div
                  className="flex h-11 rounded-lg border border-slate-200 bg-slate-50 p-1"
                  role="radiogroup"
                  aria-label="Graph depth"
                >
                  {[1, 2, 3, 4].map((value) => (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={depth === value}
                      onClick={() => setDepth(value)}
                      title={`${value} hop(s)`}
                      className={`min-w-11 flex-1 whitespace-nowrap rounded-md px-2 text-xs font-semibold transition ${
                        depth === value
                          ? 'bg-white text-slate-900 shadow-sm'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      {value} hop{value > 1 ? 's' : ''}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <button
              type="submit"
              className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-lg bg-indigo-600 px-6 text-sm font-semibold text-white transition hover:bg-indigo-700"
            >
              <NetworkIcon size={16} /> Explore
            </button>
          </div>

          {!isTopicMode && recentPapers.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-500">Don&apos;t know an ID? Pick a stored paper:</span>
              <select
                value=""
                onChange={(e) => {
                  if (e.target.value) setTarget(e.target.value)
                }}
                className="w-full min-w-0 max-w-md rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs sm:w-auto"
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
        </div>

        {/* Step 3 — filter */}
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
          <p className={`${fieldLabel} !mb-0 mr-1`}>
            <span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-slate-900 text-[10px] text-white">
              3
            </span>
            Show
          </p>
          {NODE_TYPES.map((type) => {
            const style = styleOf(type)
            const on = nodeTypes.includes(type)
            const Icon = style.icon
            return (
              <button
                key={type}
                type="button"
                aria-pressed={on}
                onClick={() => toggleNodeType(type)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  on ? '' : 'border-slate-200 bg-white text-slate-400 line-through decoration-slate-300'
                }`}
                style={on ? { background: style.soft, borderColor: `${style.color}55`, color: style.ink } : undefined}
              >
                <Icon size={13} style={{ color: on ? style.color : undefined }} />
                {type}s
              </button>
            )
          })}
        </div>
      </form>

      {loading ? (
        <LoadingState label="Mapping connections from Neo4j..." />
      ) : error ? (
        <ErrorState error={error} onRetry={reloadCurrent} />
      ) : visibleGraph.nodes.length ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px] xl:items-start">
          <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white xl:sticky xl:top-20">
            <div
              ref={canvasRef}
              className="graph-canvas h-[70vh] min-h-[480px] w-full cursor-grab xl:h-[calc(100vh-7rem)] xl:max-h-[880px] xl:min-h-[560px]"
            />

            {/* summary chips */}
            <div className="pointer-events-none absolute left-3 top-3 flex max-w-[70%] flex-wrap gap-1.5">
              {Object.entries(typeCounts).map(([type, count]) => {
                const style = styleOf(type)
                return (
                  <span
                    key={type}
                    className="inline-flex items-center gap-1.5 rounded-full border bg-white/95 px-2.5 py-1 text-[11px] font-semibold shadow-sm backdrop-blur"
                    style={{ borderColor: `${style.color}40`, color: style.ink }}
                  >
                    <span className="h-2 w-2 rounded-full" style={{ background: style.color }} />
                    {count} {count === 1 ? type.toLowerCase() : style.plural}
                  </span>
                )
              })}
            </div>

            {/* toolbar */}
            <div className="absolute right-3 top-3 flex flex-col rounded-lg border border-slate-200 bg-white/95 p-1 shadow-sm backdrop-blur">
              <ToolButton icon={ZoomIn} title="Zoom in" onClick={() => zoom(1.2)} />
              <ToolButton icon={ZoomOut} title="Zoom out" onClick={() => zoom(0.8)} />
              <ToolButton icon={Maximize2} title="Fit graph" onClick={fitGraph} />
              <ToolButton icon={RotateCcw} title="Reload graph" onClick={reloadCurrent} />
            </div>

            {/* interaction hints */}
            <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap gap-3 rounded-lg bg-white/90 px-3 py-1.5 text-[11px] text-slate-500 backdrop-blur">
              <span className="inline-flex items-center gap-1"><MousePointerClick size={12} /> Click a node to see its relationships</span>
              <span className="inline-flex items-center gap-1"><Hand size={12} /> Drag to rearrange</span>
              <span>Scroll to zoom</span>
            </div>
          </div>

          <div className="space-y-5">
            <aside className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              {selected ? (
                <>
                  <div
                    className="border-b px-4 py-4"
                    style={{ background: selectedStyle.soft, borderColor: `${selectedStyle.color}30` }}
                  >
                    <p
                      className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em]"
                      style={{ color: selectedStyle.color }}
                    >
                      <SelectedIcon size={13} /> {selected.label}
                    </p>
                    <p className="mt-1.5 font-display text-base font-semibold leading-snug" style={{ color: selectedStyle.ink }}>
                      {selected.name || selected.title || selected.id}
                    </p>
                  </div>
                  <div className="space-y-4 p-4 text-sm">
                    {Object.entries(selected.properties || {}).filter(([, v]) => v != null && v !== '' && !(Array.isArray(v) && !v.length)).length > 0 && (
                      <dl className="space-y-1.5">
                        {Object.entries(selected.properties || {})
                          .filter(([, value]) => value != null && value !== '' && !(Array.isArray(value) && !value.length))
                          .slice(0, 10)
                          .map(([key, value]) => (
                            <div key={key} className="grid grid-cols-[96px_1fr] gap-2 text-xs">
                              <dt className="text-slate-400">{humanizeKey(key)}</dt>
                              <dd className="break-words font-medium text-slate-700">{formatValue(value)}</dd>
                            </div>
                          ))}
                      </dl>
                    )}

                    {selectedConnections.length > 0 && (
                      <div>
                        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                          Connections ({selectedConnections.length})
                        </p>
                        <ul className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                          {selectedConnections.slice(0, 40).map(({ type, outgoing, other }, i) => {
                            const edge = edgeStyleOf(type)
                            const otherStyle = styleOf(other.label)
                            return (
                              <li key={`${type}-${other.id}-${i}`} className="flex items-start gap-2 text-xs leading-5">
                                <span className="mt-1.5 h-[3px] w-3 shrink-0 rounded" style={{ background: edge.color }} />
                                <span className="text-slate-600">
                                  {outgoing ? (
                                    <>
                                      <span className="font-semibold" style={{ color: edge.color }}>{edge.verb}</span>{' '}
                                    </>
                                  ) : (
                                    <span className="text-slate-400">← </span>
                                  )}
                                  <span className="font-medium" style={{ color: otherStyle.ink }}>
                                    {truncate(other.name || other.title || other.id, 60)}
                                  </span>
                                  {!outgoing && (
                                    <>
                                      {' '}
                                      <span className="font-semibold" style={{ color: edge.color }}>{edge.verb}</span>{' '}
                                      this
                                    </>
                                  )}
                                </span>
                              </li>
                            )
                          })}
                        </ul>
                      </div>
                    )}

                    <div className="space-y-2 border-t border-slate-100 pt-3">
                      {NODE_TYPES.includes(selected.label) && (
                        <button
                          type="button"
                          onClick={() => void loadNeighborhoodFor(selected.label, selected.id)}
                          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                        >
                          <Compass size={14} /> Explore this node&apos;s neighborhood
                        </button>
                      )}
                      {selected.label === 'Paper' && (
                        <Link
                          to={`/papers/${selected.properties?.paper_id || selected.id}`}
                          className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          <BookOpen size={14} /> Open paper details
                        </Link>
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <div className="p-5 text-center">
                  <span className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-500">
                    <MousePointerClick size={18} />
                  </span>
                  <p className="mt-3 font-display text-base font-semibold text-slate-800">Node details</p>
                  <p className="mt-1 text-xs leading-5 text-slate-500">
                    Select a graph node to inspect it, see its connections in plain words, and load
                    its neighborhood.
                  </p>
                </div>
              )}
              <p className="border-t border-slate-100 bg-slate-50/60 px-4 py-2.5 text-[11px] text-slate-500">
                Displaying {visibleGraph.nodes.length} persisted nodes and {visibleGraph.edges.length}{' '}
                persisted relationships.
              </p>
            </aside>

            {/* Legend: how to read the graph */}
            <aside className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                How to read this graph
              </p>
              <ul className="space-y-2">
                {Object.keys(typeCounts).map((type) => {
                  const style = styleOf(type)
                  return (
                    <li key={type} className="flex items-center gap-2.5 text-xs">
                      <LegendShape shape={style.shape} color={style.color} soft={style.soft} />
                      <span className="font-semibold text-slate-800">{type}</span>
                      <span className="text-slate-500">{style.meaning}</span>
                    </li>
                  )
                })}
              </ul>
              {Object.keys(edgeCounts).length > 0 && (
                <ul className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                  {Object.entries(edgeCounts).map(([type, count]) => {
                    const style = edgeStyleOf(type)
                    return (
                      <li key={type} className="flex items-center gap-2.5 text-xs">
                        <svg width="26" height="8" className="shrink-0" aria-hidden="true">
                          <line
                            x1="1"
                            y1="4"
                            x2="25"
                            y2="4"
                            stroke={style.color}
                            strokeWidth="2.2"
                            strokeDasharray={style.dashes ? style.dashes.join(' ') : undefined}
                            strokeLinecap="round"
                          />
                        </svg>
                        <span className="font-semibold" style={{ color: style.color }}>{style.verb}</span>
                        <span className="truncate text-slate-500">{style.help}</span>
                        <span className="ml-auto font-mono text-[10px] text-slate-400">{count}</span>
                      </li>
                    )
                  })}
                </ul>
              )}
              <p className="mt-4 border-t border-slate-100 pt-3 text-[11px] leading-5 text-slate-500">
                The <span className="font-semibold text-slate-700">highlighted node</span> is where you
                started. Bigger dots have more connections.
              </p>
            </aside>
          </div>
        </div>
      ) : hasLoaded ? (
        <EmptyState
          title="No graph data"
          text="No persisted graph nodes were returned. Confirm Neo4j is connected and that this paper has completed graph sync."
        />
      ) : (
        <GraphIntro />
      )}
    </div>
  )
}

function ToolButton({ icon: Icon, title, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-md p-2 text-slate-500 transition hover:bg-slate-100 hover:text-slate-900"
      title={title}
      aria-label={title}
    >
      <Icon size={16} />
    </button>
  )
}

function LegendShape({ shape, color, soft }) {
  const common = { width: 18, height: 18, viewBox: '0 0 18 18', className: 'shrink-0', 'aria-hidden': true }
  if (shape === 'box')
    return (
      <svg {...common}>
        <rect x="1.5" y="4" width="15" height="10" rx="3" fill={soft} stroke={color} strokeWidth="1.6" />
      </svg>
    )
  if (shape === 'hexagon')
    return (
      <svg {...common}>
        <polygon points="9,1.5 15.5,5.2 15.5,12.8 9,16.5 2.5,12.8 2.5,5.2" fill={color} />
      </svg>
    )
  if (shape === 'diamond')
    return (
      <svg {...common}>
        <polygon points="9,1.5 16.5,9 9,16.5 1.5,9" fill={color} />
      </svg>
    )
  if (shape === 'triangle')
    return (
      <svg {...common}>
        <polygon points="9,2 16.5,15.5 1.5,15.5" fill={color} />
      </svg>
    )
  if (shape === 'square')
    return (
      <svg {...common}>
        <rect x="3" y="3" width="12" height="12" rx="2" fill={color} />
      </svg>
    )
  return (
    <svg {...common}>
      <circle cx="9" cy="9" r="6.5" fill={color} stroke="#fff" strokeWidth="1.5" />
    </svg>
  )
}

function GraphIntro() {
  const items = [
    { type: 'Paper', text: 'Rounded boxes. The paper you start from is filled in.' },
    { type: 'Author', text: 'Circles. Larger circles have more connections.' },
    { type: 'Topic', text: 'Hexagons. Papers point to the subjects they cover.' },
  ]
  return (
    <div className="grid gap-5 rounded-xl border border-slate-200 bg-white p-6 lg:grid-cols-[1.1fr_1fr] lg:p-8">
      <div>
        <p className="font-display text-xl font-semibold text-slate-900">A map of your research collection</p>
        <p className="mt-2 max-w-lg text-sm leading-6 text-slate-500">
          Every paper you ingest becomes part of a graph stored in Neo4j. Choose a view above and a
          starting paper or topic — the graph shows how it links to authors, topics, citations and
          similar work.
        </p>
        <ul className="mt-5 space-y-3">
          {items.map(({ type, text }) => {
            const style = styleOf(type)
            return (
              <li key={type} className="flex items-center gap-3 text-sm">
                <LegendShape shape={style.shape} color={style.color} soft={style.soft} />
                <span className="font-semibold text-slate-800">{type}</span>
                <span className="text-slate-500">{text}</span>
              </li>
            )
          })}
        </ul>
      </div>
      <div className="graph-canvas relative flex min-h-56 items-center justify-center overflow-hidden rounded-xl border border-slate-100">
        <svg viewBox="0 0 320 200" className="h-full w-full max-w-sm" aria-hidden="true">
          <g strokeWidth="1.8" fill="none" strokeLinecap="round">
            <path d="M160 100 70 50" stroke="#c8553d" />
            <path d="M160 100 60 140" stroke="#c8553d" />
            <path d="M160 100 255 45" stroke="#7b5ea7" />
            <path d="M160 100 250 160" stroke="#c0392b" />
            <path d="M250 160 255 45" stroke="#2f6690" strokeDasharray="6 5" />
          </g>
          <rect x="112" y="84" width="96" height="32" rx="8" fill="#2f6690" />
          <text x="160" y="104" textAnchor="middle" fontSize="11" fill="#fff" fontFamily="Instrument Sans, sans-serif" fontWeight="600">
            Your paper
          </text>
          <circle cx="70" cy="50" r="11" fill="#c8553d" stroke="#fff" strokeWidth="2" />
          <circle cx="60" cy="140" r="9" fill="#c8553d" stroke="#fff" strokeWidth="2" />
          <polygon points="255,31 267,38 267,52 255,59 243,52 243,38" fill="#7b5ea7" />
          <rect x="212" y="148" width="76" height="24" rx="6" fill="#e6eff6" stroke="#2f6690" strokeWidth="1.5" />
          <text x="250" y="164" textAnchor="middle" fontSize="10" fill="#173a55" fontFamily="Instrument Sans, sans-serif">
            Cited paper
          </text>
          <text x="108" y="66" fontSize="9.5" fill="#c8553d" fontFamily="Instrument Sans, sans-serif">wrote</text>
          <text x="208" y="64" fontSize="9.5" fill="#7b5ea7" fontFamily="Instrument Sans, sans-serif">is about</text>
          <text x="206" y="138" fontSize="9.5" fill="#c0392b" fontFamily="Instrument Sans, sans-serif">cites</text>
        </svg>
      </div>
    </div>
  )
}
