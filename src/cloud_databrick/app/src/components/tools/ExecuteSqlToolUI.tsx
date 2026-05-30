import { useState } from 'react'
import { makeAssistantToolUI } from '@assistant-ui/react'

type SqlArgs = { sql_query: string }
type SqlResult = {
  rows: Record<string, unknown>[]
  columns: string[]
  row_count: number
  error: string | null
}

function ExecuteSqlRender({ result, status }: { args: SqlArgs; result?: SqlResult; status: { type: string } }) {
  const isRunning = status.type === 'running'
  const [open, setOpen] = useState(false)
  const hasError = !!result?.error
  const hasRows = result?.rows && result.columns && result.rows.length > 0
  const hasOutput = hasError || hasRows

  return (
    <div className="tl-tool-panel">
      {/* Step 1: Tool Start */}
      <div className="tl-tool-step">
        <div className="tl-tool-step-icon">
          {isRunning ? <span className="tl-tool-spinner" /> : <span className="tl-tool-step-check">✓</span>}
        </div>
        <span className="tl-tool-step-label">Execute SQL</span>
        {isRunning && <span className="tl-event-badge">running</span>}
      </div>

      {/* Step 2: Tool Result dropdown */}
      {!isRunning && hasOutput && (
        <div className="tl-tool-step tl-tool-step-end">
          <div className="tl-tool-step-icon">
            <span className="tl-tool-step-check">{hasError ? '⚠' : '📋'}</span>
          </div>
          <div className="tl-tool-result-dropdown">
            <button type="button" className="tl-tool-result-toggle" onClick={() => setOpen(!open)}>
              <span className="tl-tool-result-chevron">{open ? '▾' : '▸'}</span>
              <span>{hasError ? 'View Error' : `View Result (${result!.row_count} rows)`}</span>
            </button>
            {open && (
              <div className="tl-tool-result-content">
                {hasError && <pre className="tl-event-code tl-code-error">{result!.error}</pre>}
                {hasRows && (
                  <div className="tool-table-wrapper">
                    <table className="tool-table">
                      <thead><tr>{result!.columns.map((col) => <th key={col}>{col}</th>)}</tr></thead>
                      <tbody>
                        {result!.rows.slice(0, 50).map((row, i) => (
                          <tr key={i}>{result!.columns.map((col) => <td key={col}>{String(row[col] ?? '')}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {hasRows && result!.rows.length > 50 && (
                  <p className="tool-meta">Showing first 50 of {result!.row_count} rows</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export const ExecuteSqlToolUI = makeAssistantToolUI<SqlArgs, SqlResult>({
  toolName: 'execute_sql',
  render: (props) => <ExecuteSqlRender args={props.args} result={props.result} status={props.status} />,
})
