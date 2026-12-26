import { useState } from 'react'
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Loader2,
  ShieldCheck,
  Workflow,
  X,
} from 'lucide-react'
import type { TraceEntry } from '../api'

export type TraceTurn = {
  request_id: string
  intent: string
  at?: string
  tools: TraceEntry[]
}

function readableName(name: string) {
  const spaced = name.replaceAll('_', ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

export function TracePanel({
  entries,
  turns = [],
  live = false,
  compact = false,
  hideTitle = false,
  onClose,
}: {
  entries: TraceEntry[]
  turns?: TraceTurn[]
  live?: boolean
  compact?: boolean
  hideTitle?: boolean
  onClose?: () => void
}) {
  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null)
  const [expandedKey, setExpandedKey] = useState<string | null>(null)

  const toolTurns = [...turns].reverse().filter(turn => turn.tools.length > 0)
  const viewingTurn = !live && selectedTurnId
    ? toolTurns.find(turn => turn.request_id === selectedTurnId)
    : undefined
  const activeEntries = viewingTurn ? viewingTurn.tools : entries
  const totalMs = activeEntries.reduce((sum, item) => sum + (item.running ? 0 : item.ms || 0), 0)
  const okCount = activeEntries.filter(item => !item.running && item.outcome === 'ok').length
  const errCount = activeEntries.filter(item => !item.running && item.outcome !== 'ok').length

  const hasOffsets = activeEntries.some(item => item.started_ms != null && item.elapsed_ms != null)
  const maxEnd = hasOffsets
    ? Math.max(100, ...activeEntries.map(item => item.elapsed_ms ?? (item.started_ms ?? 0) + (item.ms || 0)))
    : Math.max(100, ...activeEntries.map(item => item.ms || 0))

  return (
    <div className={`trace-panel ${compact ? 'trace-compact' : ''}`}>
      <div className="section-head">
        {hideTitle ? (
          <span className="muted-copy">What Genie did, step by step</span>
        ) : (
          <h2 className="panel-heading">
            <Workflow aria-hidden size={16} />
            <span>MCP trace</span>
          </h2>
        )}
        <div className="panel-head-right">
          {live ? (
            <span className="live-pill">
              <Activity aria-hidden size={12} />
              <span>Running</span>
            </span>
          ) : activeEntries.length > 0 ? (
            <span className="trace-summary-pill tabular">
              {okCount}/{activeEntries.length} ok · {totalMs} ms
            </span>
          ) : null}
          {onClose && (
            <button type="button" className="icon-btn icon-btn-sm" onClick={onClose} aria-label="Collapse MCP trace" title="Collapse MCP trace">
              <X aria-hidden size={15} />
            </button>
          )}
        </div>
      </div>

      {!live && toolTurns.length > 1 && (
        <div className="trace-turn-tabs" role="group" aria-label="Select turn trace">
          <button
            type="button"
            aria-pressed={!viewingTurn}
            className={`trace-tab ${!viewingTurn ? 'is-active' : ''}`}
            onClick={() => {
              setSelectedTurnId(null)
              setExpandedKey(null)
            }}
          >
            Latest
          </button>
          {toolTurns.slice(0, 4).map(turn => {
            const active = viewingTurn?.request_id === turn.request_id
            return (
              <button
                key={turn.request_id}
                type="button"
                    aria-pressed={active}
                className={`trace-tab ${active ? 'is-active' : ''}`}
                onClick={() => {
                  setSelectedTurnId(turn.request_id)
                  setExpandedKey(null)
                }}
              >
                {turn.intent}
              </button>
            )
          })}
        </div>
      )}

      {activeEntries.length === 0 ? (
        <div className="trace-empty">
          <p className="muted-copy">No tools have run yet. Ask Genie to search menus or check your cart.</p>
        </div>
      ) : (
        <>
          <div className="trace-metrics" aria-label="Trace summary">
            <span>
              <strong className="tabular">{activeEntries.length}</strong> call{activeEntries.length === 1 ? '' : 's'}
            </span>
            <span className="trace-metric-sep" aria-hidden="true">·</span>
            <span className="tabular">
              <strong>{totalMs}</strong> ms total
            </span>
            {errCount > 0 && (
              <>
                <span className="trace-metric-sep" aria-hidden="true">·</span>
                <span className="trace-err-count tabular">{errCount} failed</span>
              </>
            )}
          </div>

          <ol className="trace-list" aria-label="MCP tool execution trace">
            {activeEntries.map((entry, idx) => {
              const rowKey = `${entry.request_id ?? 'cur'}-${entry.name}-${entry.seq ?? idx}`
              const isExpanded = expandedKey === rowKey
              const isError = entry.outcome !== 'ok' && !entry.running
              const startOffsetPct = hasOffsets && entry.started_ms != null
                ? Math.min(92, Math.max(0, Math.round((entry.started_ms / maxEnd) * 100)))
                : 0
              const widthPct = entry.running
                ? 36
                : Math.min(100 - startOffsetPct, Math.max(8, Math.round(((entry.ms || 0) / maxEnd) * 100)))

              return (
                <li
                  key={rowKey}
                  className={`trace-item ${entry.running ? 'is-running' : isError ? 'is-error' : 'is-ok'} ${isExpanded ? 'is-expanded' : ''}`}
                >
                  <button
                    type="button"
                    className="trace-toggle"
                    aria-expanded={isExpanded}
                    onClick={() => setExpandedKey(current => (current === rowKey ? null : rowKey))}
                  >
                    <div className="trace-row">
                      <span className="trace-name">
                        {entry.running ? (
                          <Loader2 aria-hidden size={14} className="spin" />
                        ) : isError ? (
                          <AlertCircle aria-hidden size={14} />
                        ) : (
                          <CheckCircle2 aria-hidden size={14} />
                        )}
                        <span>{readableName(entry.name)}</span>
                      </span>
                      <span className="trace-stats tabular">
                        <span className="trace-outcome">{entry.running ? 'running' : entry.outcome}</span>
                        {!entry.running && <span className="trace-ms">{entry.ms} ms</span>}
                        {isExpanded ? <ChevronDown aria-hidden size={13} /> : <ChevronRight aria-hidden size={13} />}
                      </span>
                    </div>
                    <div className="trace-bar" aria-hidden="true">
                      <span style={{ marginLeft: `${startOffsetPct}%`, width: `${widthPct}%` }} />
                    </div>
                  </button>

                  {isExpanded && (
                    <dl className="trace-detail">
                      <div>
                        <dt>MCP tool</dt>
                        <dd><code>{entry.name}</code></dd>
                      </div>
                      <div>
                        <dt>Outcome</dt>
                        <dd><code>{entry.running ? 'in_progress' : entry.outcome}</code></dd>
                      </div>
                      <div>
                        <dt>Duration</dt>
                        <dd className="tabular">{entry.running ? 'Running…' : `${entry.ms} ms`}</dd>
                      </div>
                      {entry.elapsed_ms != null && (
                        <div>
                          <dt>Turn offset</dt>
                          <dd className="tabular">
                            <Clock aria-hidden size={11} />
                            <span>
                              {entry.started_ms != null ? `${entry.started_ms}–${entry.elapsed_ms} ms` : `${entry.elapsed_ms} ms`}
                            </span>
                          </dd>
                        </div>
                      )}
                      {entry.seq != null && (
                        <div>
                          <dt>Stream seq</dt>
                          <dd className="tabular">#{entry.seq}</dd>
                        </div>
                      )}
                      {(viewingTurn?.at || entry.at) && (
                        <div>
                          <dt>Recorded</dt>
                          <dd className="tabular">
                            {new Date((viewingTurn?.at || entry.at)!).toLocaleTimeString()}
                          </dd>
                        </div>
                      )}
                      {(viewingTurn?.request_id || entry.request_id) && (
                        <div>
                          <dt>Turn ID</dt>
                          <dd><code>{(viewingTurn?.request_id || entry.request_id)!.slice(0, 8)}</code></dd>
                        </div>
                      )}
                    </dl>
                  )}
                </li>
              )
            })}
          </ol>
        </>
      )}

      <p className="privacy-footnote">
        <ShieldCheck aria-hidden size={13} />
        <span>Every tool call Genie made, with its real timing. Private details are left out.</span>
      </p>
    </div>
  )
}
