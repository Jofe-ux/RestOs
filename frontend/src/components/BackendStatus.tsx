import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { apiGet, type Ready } from '../api/client'
import { StatusChip } from './ui'

/** Indicador del servidor: demuestra la integración React + TanStack Query + API de la fase 0. */
export function BackendStatus() {
  const { t } = useTranslation()
  const { data, isPending, isError } = useQuery({
    queryKey: ['health', 'ready'],
    queryFn: () => apiGet<Ready>('/api/v1/health/ready/'),
    refetchInterval: 15000,
    retry: false,
  })
  if (isPending) return <StatusChip tone="mute">{t('shell.backendChecking')}</StatusChip>
  if (isError || data?.status !== 'ready') return <StatusChip tone="bad">{t('shell.backendDown')}</StatusChip>
  return <StatusChip tone="ok">{t('shell.backend')}: {t('shell.backendReady')}</StatusChip>
}
