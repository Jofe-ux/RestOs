import { useTranslation } from 'react-i18next'
import { useOnline } from './useOnline'
import { Icon } from './ui'

export type ConnectivityState = 'online' | 'offline' | 'syncing'

const styles: Record<ConnectivityState, string> = {
  online: 'bg-primary-fixed/40 text-on-primary-fixed-variant',
  syncing: 'bg-surface-container-high text-on-surface',
  offline: 'bg-secondary-fixed text-on-secondary-fixed',
}
const icons: Record<ConnectivityState, string> = { online: 'wifi', syncing: 'sync', offline: 'wifi_off' }

export function ConnectivityView({ state, pending = 0 }: { state: ConnectivityState; pending?: number }) {
  const { t } = useTranslation()
  if (state === 'online') return null
  return (
    <div role="status" data-state={state} className={`mb-space-lg flex items-center gap-space-sm rounded-xl px-space-md py-space-sm ${styles[state]}`}>
      <Icon name={icons[state]} className={state === 'syncing' ? 'animate-spin' : ''} />
      <div className="flex flex-col">
        <span className="text-label-lg">{t(`connectivity.${state}.title`)}</span>
        <span className="text-body-sm">{t(`connectivity.${state}.hint`, { count: pending })}</span>
      </div>
    </div>
  )
}

export function ConnectivityBanner() {
  const online = useOnline()
  return <ConnectivityView state={online ? 'online' : 'offline'} />
}
