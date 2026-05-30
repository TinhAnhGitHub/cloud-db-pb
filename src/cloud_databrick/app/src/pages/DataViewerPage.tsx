import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table'
import { fetchFileData, fetchFile } from '../services/filesApi'
import type { FileInfo, FileDataResponse } from '../types/file'
import { isFileReady } from '../types/file'

const PAGE_SIZE_OPTIONS = [25, 50, 100]

export function DataViewerPage() {
  const { fileId } = useParams()

  const [file, setFile] = useState<FileInfo | null>(null)
  const [data, setData] = useState<FileDataResponse | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(50)
  const [sorting, setSorting] = useState<SortingState>([])

  const sortBy = sorting[0]?.id ?? undefined
  const sortOrder = sorting[0] ? (sorting[0].desc ? 'desc' as const : 'asc' as const) : undefined

  const fileRef = useRef<FileInfo | null>(null)

  const loadData = useCallback(async () => {
    if (!fileId) return
    setIsLoading(true)
    setError(null)
    try {
      const [fileInfo, fileData] = await Promise.all([
        fileRef.current ? Promise.resolve(fileRef.current) : fetchFile(fileId),
        fetchFileData(fileId, {
          page,
          limit: pageSize,
          sort_by: sortBy,
          sort_order: sortOrder,
        }),
      ])
      if (!fileRef.current) {
        fileRef.current = fileInfo
        setFile(fileInfo)
      }
      setData(fileData)
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to load data'
      setError(message)
    } finally {
      setIsLoading(false)
    }
  }, [fileId, page, pageSize, sortBy, sortOrder])

  useEffect(() => {
    void loadData()
  }, [loadData])

  // Build columns from response
  const columns = useMemo<ColumnDef<Record<string, unknown>>[]>(() => {
    if (!data?.columns) return []
    return data.columns.map((col) => ({
      accessorKey: col,
      header: col,
      cell: (info) => {
        const val = info.getValue()
        if (val == null) return <span className="text-soft">null</span>
        return String(val)
      },
    }))
  }, [data?.columns])

  // Transform the row-array data into row-object data for TanStack Table
  const rows = useMemo(() => {
    if (!data?.columns || !data?.data) return []
    return data.data.map((row) => {
      const obj: Record<string, unknown> = {}
      data.columns.forEach((col, idx) => {
        obj[col] = row[idx]
      })
      return obj
    })
  }, [data?.columns, data?.data])

  const totalPages = data?.pages ?? 0
  const totalRows = data?.total_rows ?? 0

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    manualSorting: true,
    manualPagination: true,
    pageCount: totalPages,
  })

  if (!fileId) {
    return (
      <section className="page-card">
        <h2 className="page-title">Data Viewer</h2>
        <p className="page-description">Select a file from the <Link to="/files" className="inline-link">Files</Link> page to preview its data.</p>
      </section>
    )
  }

  if (file && !isFileReady(file.status)) {
    return (
      <section className="page-card">
        <h2 className="page-title">Data Viewer</h2>
        <p className="page-description">
          This file is not ready for preview. Current status:{' '}
          <span className={`status-badge status-${file.status ?? 'unknown'}`}>
            {file.status ?? 'unknown'}
          </span>
        </p>
        <Link to="/files" className="inline-link">Back to Files</Link>
      </section>
    )
  }

  return (
    <section className="page-card data-viewer">
      <div className="data-viewer-header">
        <div className="data-viewer-info">
          <h2 className="page-title" style={{ margin: 0 }}>
            {file?.original_filename ?? 'Loading...'}
          </h2>
          {totalRows > 0 && (
            <span className="data-viewer-badge">
              {totalRows.toLocaleString()} rows
            </span>
          )}
          {file?.columns && file.columns.length > 0 && (
            <span className="data-viewer-badge">
              {file.columns.length} columns
            </span>
          )}
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <Link to={`/chat/${fileId}`} className="btn-sm">
            Chat with this file
          </Link>
          <Link to="/files" className="btn-sm">
            Back to Files
          </Link>
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}

      {isLoading && !data && <p className="page-description">Loading data...</p>}

      {data && (
        <>
          <div className="data-viewer-table-wrapper">
            <table className="data-viewer-table">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id}>
                    {headerGroup.headers.map((header) => {
                      const sorted = header.column.getIsSorted()
                      return (
                        <th
                          key={header.id}
                          onClick={header.column.getToggleSortingHandler()}
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <span className={`sort-indicator ${sorted ? 'active' : ''}`}>
                            {sorted === 'asc' ? ' ▲' : sorted === 'desc' ? ' ▼' : ' ⇅'}
                          </span>
                        </th>
                      )
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr key={row.id}>
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="data-viewer-pagination">
            <div className="pagination-buttons">
              <button
                disabled={page <= 1}
                onClick={() => setPage(1)}
              >
                First
              </button>
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Prev
              </button>
              {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                const startPage = Math.max(1, Math.min(page - 2, totalPages - 4))
                const p = startPage + i
                if (p > totalPages) return null
                return (
                  <button
                    key={p}
                    className={p === page ? 'active' : ''}
                    onClick={() => setPage(p)}
                  >
                    {p}
                  </button>
                )
              })}
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Next
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage(totalPages)}
              >
                Last
              </button>
            </div>

            <span className="pagination-info">
              Showing {((page - 1) * pageSize) + 1}–{Math.min(page * pageSize, totalRows)} of {totalRows.toLocaleString()} rows
            </span>

            <select
              className="page-size-select"
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value))
                setPage(1)
              }}
            >
              {PAGE_SIZE_OPTIONS.map((size) => (
                <option key={size} value={size}>
                  {size} per page
                </option>
              ))}
            </select>
          </div>
        </>
      )}
    </section>
  )
}
