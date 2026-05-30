import { useState } from 'react'
import { makeAssistantToolUI } from '@assistant-ui/react'

type SqlToDfArgs = { sql_query: string; df_name: string }

interface DfPreview {
  type: string
  columns: string[]
  records: Record<string, unknown>[]
  row_count: number
}

interface SqlToDfResult {
  df_name: string | null
  shape: [number, number]
  columns: string[]
  dtypes: Record<string, string>
  preview: DfPreview
  max_rows: number
  error: string | null
}

function SqlToDataframeRender({ args, result, status }: { args: SqlToDfArgs; result?: SqlToDfResult; status: { type: string } }) {
  const isRunning = status.type === 'running'
  const [open, setOpen] = useState(false)
  const hasError = !!result?.error
  const hasPreview = result?.preview?.records?.length != null && result.preview.records.length > 0
  const hasOutput = !!result

  return (
    <div className="tl-tool-panel">
      {/* Step 1: Tool Start */}
      <div className="tl-tool-step">
        <div className="tl-tool-step-icon">
          {isRunning ? <span className="tl-tool-spinner" /> : <span className="tl-tool-step-check">✓</span>}
        </div>
        <span className="tl-tool-step-label">Register DataFrame — <code>{args.df_name}</code></span>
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
              <span>{hasError ? 'View Error' : `✓ ${result!.df_name} (${result!.shape[0].toLocaleString()} rows × ${result!.shape[1]} cols)`}</span>
            </button>
            {open && (
              <div className="tl-tool-result-content">
                {hasError && <pre className="tl-event-code tl-code-error">{result!.error}</pre>}
                {hasPreview && (
                  <div className="tool-table-wrapper">
                    <table className="tool-table">
                      <thead><tr>{result!.preview.columns.map((col) => <th key={col}>{col}</th>)}</tr></thead>
                      <tbody>
                        {result!.preview.records.slice(0, 5).map((row, i) => (
                          <tr key={i}>{result!.preview.columns.map((col) => <td key={col}>{String(row[col] ?? '')}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export const SqlToDataframeToolUI = makeAssistantToolUI<SqlToDfArgs, SqlToDfResult>({
  toolName: 'sql_to_dataframe',
  render: (props) => <SqlToDataframeRender args={props.args} result={props.result} status={props.status} />,
})
