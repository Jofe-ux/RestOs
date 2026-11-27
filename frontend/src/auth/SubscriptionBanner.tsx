import { useTranslation } from 'react-i18next'
import { Icon } from '../components/ui'
import { useMe } from './me'

const NOTICES = ['grace', 'restricted', 'expired_trial', 'suspended', 'cancelled'] as const

/** Aviso del estado de la suscripción (RN-SUB-4 y 6). */
export function SubscriptionBanner() {
  const { t } = useTranslation()
  const status = useMe().data?.subscription_status
  const notice = NOTICES.find((n) => n === status)
  if (!notice) return null
  return (
    <div role="status" className="mb-space-lg flex items-start gap-space-sm rounded-xl bg-secondary-fixed p-space-md text-body-md text-on-secondary-fixed-variant">
      <Icon name="warning" className="text-[20px]" />
      <span>{t(`subscription.${notice}`)}</span>
    </div>
  )
}
