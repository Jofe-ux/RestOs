import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, apiGet } from '../api/client'
import { Card, input, Labeled, primary } from '../admin/ui'
import { useMe } from '../auth/me'
import { PageHeader } from '../components/ui'

/** Configuración general. En la fase 1 ofrece la exportación de los datos del restaurante. */
export function Settings() {
  const { t } = useTranslation()
  const me = useMe().data
  const [personal, setPersonal] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  if (!me) return <p role="status">{t('admin.loading')}</p>
  const canExport = me.permissions.includes('core.data.export')

  async function download(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setMessage(null)
    try {
      const query = personal ? `?include_personal=1&reason=${encodeURIComponent(reason)}` : ''
      const data = await apiGet<{ restaurant: { slug: string } }>(`/api/v1/export/${query}`)
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
      const link = document.createElement('a')
      link.href = url
      link.download = `restoos-${data.restaurant.slug}.json`
      link.click()
      URL.revokeObjectURL(url)
      setMessage({ ok: true, text: t('exportData.done') })
    } catch (error) {
      const api = error instanceof ApiError ? error : null
      setMessage({ ok: false, text: api?.detail || t('auth.errors.generic') })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.settings')} />
      {!canExport ? (
        <p>{t('exportData.none')}</p>
      ) : (
        <Card title={t('exportData.title')}>
          <p className="text-body-md text-on-surface-variant">{t('exportData.hint')}</p>
          {message && (
            <p role={message.ok ? 'status' : 'alert'} className={message.ok ? 'text-primary' : 'text-error'}>
              {message.text}
            </p>
          )}
          <form aria-label={t('exportData.title')} onSubmit={(e) => void download(e)} className="flex flex-col gap-space-md">
            {me.permissions.includes('core.data.export_personal') && (
              <label className="flex min-h-[44px] items-center gap-space-sm">
                <input type="checkbox" className="h-5 w-5 accent-primary" checked={personal} onChange={(e) => setPersonal(e.target.checked)} />
                {t('exportData.personal')}
              </label>
            )}
            {personal && (
              <Labeled label={t('admin.reason')}>
                <input className={input} required minLength={10} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
              </Labeled>
            )}
            <button type="submit" className={`${primary} self-start`} disabled={busy}>{t('exportData.download')}</button>
          </form>
        </Card>
      )}
    </div>
  )
}
