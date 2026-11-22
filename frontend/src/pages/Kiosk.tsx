import { useTranslation } from 'react-i18next'
import { ConnectivityBanner } from '../components/ConnectivityBanner'
import { TicketCard } from '../components/TicketCard'

/** Modo quiosco para pantallas de cocina: sin shell ni menú (ARQUITECTURA §5). Los tickets reales llegan en la fase 3. */
export function Kiosk() {
  const { t } = useTranslation()
  return (
    <main className="min-h-screen bg-inverse-surface p-space-lg text-inverse-on-surface" data-kiosk="kds">
      <ConnectivityBanner />
      <h1 className="mb-space-lg text-headline-lg">{t('kiosk.kds')}</h1>
      <div className="grid grid-cols-1 gap-gutter-dense sm:grid-cols-2 xl:grid-cols-4">
        <div className="text-on-surface">
          <TicketCard state="new" title="Ejemplo" elapsed="00:00" reference="Datos de muestra">
            <span>Sin tickets reales en la fase 0</span>
          </TicketCard>
        </div>
      </div>
    </main>
  )
}
