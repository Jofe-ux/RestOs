import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { chooseBranch, useActiveBranch } from './branch'
import { useMe } from './me'

/** Sucursal en la que se está trabajando. Con varias, define qué permisos aplican (RB-3, RB-8). */
export function BranchSelector() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const me = useMe().data
  const active = useActiveBranch(me?.membership_id)
  const branches = me?.branches ?? []
  const first = branches[0]?.id
  const known = branches.some((b) => b.id === active)

  useEffect(() => {
    // Sin elección válida se toma la primera: quien tiene varias sucursales necesita una para tener permisos.
    if (me && first && !known) chooseBranch(me.membership_id, first)
  }, [me, first, known])

  if (!me || branches.length < 2) return null
  return (
    <select
      aria-label={t('shell.branch')}
      value={active ?? first}
      onChange={(event) => {
        chooseBranch(me.membership_id, event.target.value)
        // Nada cargado para la sucursal anterior debe seguir en pantalla.
        client.removeQueries({ predicate: (query) => !['session', 'me'].includes(String(query.queryKey[0])) })
      }}
      className="h-11 min-w-0 max-w-[10rem] truncate rounded-lg bg-surface-container-low px-space-sm text-label-lg focus:outline-none focus:ring-2 focus:ring-primary-container sm:max-w-[14rem]"
    >
      {branches.map((b) => (
        <option key={b.id} value={b.id}>
          {b.name}
        </option>
      ))}
    </select>
  )
}
