import { useState } from 'react'
import { makeAssistantToolUI } from '@assistant-ui/react'

type CodeArgs = { code: string }

interface CodeImage {
  type: string
  mime_type?: string
  encoding?: string
  data: string
  data_url?: string
  title?: string
  xlabel?: string
  ylabel?: string
}

interface CodeDataframe {
  type: string
  columns: string[]
  records: Record<string, unknown>[]
  shape: [number, number]
  dtypes?: Record<string, string>
  truncated?: boolean
  max_records?: number
}

interface CodeResult {
  success: boolean
  stdout?: string
  stderr?: string
  traceback?: string | null
  result?: string | null
  dataframe?: CodeDataframe | null
  images?: CodeImage[]
  available_dataframes?: string[]
  error?: string | null
}

function ExecuteCodeRender({ result, status }: { args: CodeArgs; result?: CodeResult; status: { type: string } }) {
  const isRunning = status.type === 'running'
  const [open, setOpen] = useState(false)

  const hasImages = result?.images && result.images.length > 0
  const hasDf = result?.dataframe && result.dataframe.columns?.length > 0
  const hasStdout = result?.stdout && result.stdout.trim().length > 0
  const hasResult = result?.result != null
  const hasError = !!result?.error
  const hasOutput = hasImages || hasDf || hasStdout || hasResult || hasError

  return (
    <div className="tl-tool-panel">
      {/* Step 1: Tool Start — always visible */}
      <div className="tl-tool-step">
        <div className="tl-tool-step-icon">
          {isRunning ? <span className="tl-tool-spinner" /> : <span className="tl-tool-step-check">✓</span>}
        </div>
        <span className="tl-tool-step-label">Execute Code</span>
        {isRunning && <span className="tl-event-badge">running</span>}
      </div>

      {/* Step 2: Tool Result — collapsible dropdown */}
      {!isRunning && hasOutput && (
        <div className="tl-tool-step tl-tool-step-end">
          <div className="tl-tool-step-icon">
            <span className="tl-tool-step-check">{hasError ? '⚠' : '📋'}</span>
          </div>
          <div className="tl-tool-result-dropdown">
            <button type="button" className="tl-tool-result-toggle" onClick={() => setOpen(!open)}>
              <span className="tl-tool-result-chevron">{open ? '▾' : '▸'}</span>
              <span>{hasError ? 'View Error' : 'View Result'}</span>
            </button>
            {open && (
              <div className="tl-tool-result-content">
                {hasError && (
                  <pre className="tl-event-code tl-code-error">{result!.traceback ?? result!.error}</pre>
                )}
                {hasImages && result!.images!.map((img, i) => (
                  <div key={i} className="tool-image-block">
                    {img.title && <p className="tool-image-title">{img.title}</p>}
                    <img
                      src={img.data_url ?? `data:image/png;base64,${img.data}`}
                      alt={img.title ?? 'Visualization'}
                      className="tool-image"
                    />
                  </div>
                ))}
                {hasDf && (() => {
                  const df = result!.dataframe!
                  return (
                    <>
                      <div className="tool-result-header">
                        <span className="tool-label">DataFrame</span>
                        <span className="tool-meta">{df.shape[0]} rows × {df.shape[1]} cols{df.truncated && ' (truncated)'}</span>
                      </div>
                      <div className="tool-table-wrapper">
                        <table className="tool-table">
                          <thead><tr>{df.columns.map((col) => <th key={col}>{col}</th>)}</tr></thead>
                          <tbody>
                            {df.records.slice(0, 50).map((row, i) => (
                              <tr key={i}>{df.columns.map((col) => <td key={col}>{String(row[col] ?? '')}</td>)}</tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )
                })()}
                {hasStdout && <pre className="tl-event-code">{result!.stdout}</pre>}
                {hasResult && !hasDf && !hasImages && <pre className="tl-event-code">{result!.result}</pre>}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export const ExecuteCodeToolUI = makeAssistantToolUI<CodeArgs, CodeResult>({
  toolName: 'execute_code',
  render: (props) => <ExecuteCodeRender args={props.args} result={props.result} status={props.status} />,
})
