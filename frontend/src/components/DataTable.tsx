import type { ReactNode } from 'react'

export interface Column<T> {
  key: string
  header: string
  render: (row: T) => ReactNode
  align?: 'left' | 'right'
}

interface DataTableProps<T> {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string
  empty?: string
  caption?: string
}

/** Tabla de datos (DESIGN.md "Data Tables"): importes alineados a la derecha con cifras tabulares. */
export function DataTable<T>({ columns, rows, rowKey, empty = '—', caption }: DataTableProps<T>) {
  return (
    <div className="overflow-x-auto rounded-xl bg-surface-container-lowest shadow-sm">
      <table className="w-full text-left">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="text-label-sm uppercase text-on-surface-variant">
            {columns.map((c) => (
              <th key={c.key} scope="col" className={`px-space-lg py-space-sm ${c.align === 'right' ? 'text-right' : ''}`}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-outline-variant/20">
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-space-lg py-space-xl text-center text-on-surface-variant">
                {empty}
              </td>
            </tr>
          )}
          {rows.map((row) => (
            <tr key={rowKey(row)} className="min-h-[44px] hover:bg-surface-container-low">
              {columns.map((c) => (
                <td key={c.key} className={`px-space-lg py-space-md text-body-md tabular-nums ${c.align === 'right' ? 'text-right' : ''}`}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
