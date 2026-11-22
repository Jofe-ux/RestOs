import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { brand } from '../brand'
import { Icon, PageHeader } from '../components/ui'

export function Home() {
  const { t } = useTranslation()
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-space-xl px-space-xl py-16">
      <PageHeader eyebrow={brand.version} title={brand.name} description={t('shell.phase0')} />
      <div className="grid grid-cols-1 gap-gutter sm:grid-cols-2">
        <Link to="/app/dashboard" className="flex items-center gap-3 rounded-xl bg-surface-container-lowest p-space-xl shadow-sm hover:bg-surface-container-low">
          <Icon name="restaurant" className="text-[28px] text-primary" />
          <span className="text-headline-sm">{t('shell.restaurant')}</span>
        </Link>
        <Link to="/admin/dashboard" className="flex items-center gap-3 rounded-xl bg-inverse-surface p-space-xl text-inverse-on-surface shadow-sm">
          <Icon name="admin_panel_settings" className="text-[28px] text-primary-fixed-dim" />
          <span className="text-headline-sm">{t('shell.superadmin')}</span>
        </Link>
      </div>
    </div>
  )
}
