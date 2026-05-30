import { useState } from 'react'
import { makeAssistantToolUI } from '@assistant-ui/react'

type SchemaArgs = { table_name: string }
type SchemaResult = {
  schema: Array<{ col_name: string; data_type: string }>
  sample_rows: Record<string, unknown>[]
  row_count: number
}

function GetSchemaRender({ args, result, status }: { args: SchemaArgs; result?: SchemaResult; status: { type: string } }) {
  const isRunning = status.type === 'running'
  const [open, setOpen] = useState(false)
  const hasOutput = !!result

  return (
    <div className="tl-tool-panel">
      {/* Step 1: Tool Start */}
      <div className="tl-tool-step">
        <div className="tl-tool-step-icon">
          {isRunning ? <span className="tl-tool-spinner" /> : <span className="tl-tool-step-check">✓</span>}
        </div>
        <span className="tl-tool-step-label">Get Schema — {args.table_name}</span>
        {isRunning && <span className="tl-event-badge">running</span>}
      </div>

      {/* Step 2: Tool Result dropdown */}
      {!isRunning && hasOutput && (
        <div className="tl-tool-step tl-tool-step-end">
          <div className="tl-tool-step-icon">
            <span className="tl-tool-step-check">📋</span>
          </div>
          <div className="tl-tool-result-dropdown">
            <button type="button" className="tl-tool-result-toggle" onClick={() => setOpen(!open)}>
              <span className="tl-tool-result-chevron">{open ? '▾' : '▸'}</span>
              <span>View Schema ({result!.schema.length} cols, {result!.row_count} rows)</span>
            </button>
            {open && (
              <div className="tl-tool-result-content">
                <div className="tool-table-wrapper">
                  <table className="tool-table">
                    <thead><tr><th>Column</th><th>Type</th></tr></thead>
                    <tbody>
                      {result!.schema.map((col) => (
                        <tr key={col.col_name}>
                          <td><code>{col.col_name}</code></td>
                          <td>{col.data_type}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {result!.sample_rows.length > 0 && (
                  <>
                    <p className="tool-meta" style={{ marginTop: '0.5rem' }}>Sample data:</p>
                    <div className="tool-table-wrapper">
                      <table className="tool-table">
                        <thead><tr>{result!.schema.map((col) => <th key={col.col_name}>{col.col_name}</th>)}</tr></thead>
                        <tbody>
                          {result!.sample_rows.slice(0, 5).map((row, i) => (
                            <tr key={i}>{result!.schema.map((col) => <td key={col.col_name}>{String(row[col.col_name] ?? '')}</td>)}</tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export const GetSchemaToolUI = makeAssistantToolUI<SchemaArgs, SchemaResult>({
  toolName: 'get_table_schema',
  render: (props) => <GetSchemaRender args={props.args} result={props.result} status={props.status} />,
})
