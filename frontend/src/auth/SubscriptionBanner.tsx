import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Icon } from '../components/ui'
import { useMe } from './me'

const NOTICES = ['grace', 'restricted', 'expired_trial', 'suspended', 'cancelled'] as const

/** Aviso del estado de la suscripción (RN-SUB-4 y 6). */
export function SubscriptionBanner() {
  const { t } = useTranslation()
  const me = useMe().data
  const status = me?.subscription_status
  const notice = NOTICES.find((n) => n === status)
  if (!notice) return null
  return (
    <div role="status" className="mb-space-lg flex items-start gap-space-sm rounded-xl bg-secondary-fixed p-space-md text-body-md text-on-secondary-fixed-variant">
      <Icon name="warning" className="text-[20px]" />
      <span>{t(`subscription.${notice}`)}</span>
      {me?.permissions.includes('core.subscription.view') && (
        <Link to="/app/subscription" className="ml-auto shrink-0 text-label-lg underline">
          {t('subscriptionPage.go')}
        </Link>
      )}
    </div>
  )
}
