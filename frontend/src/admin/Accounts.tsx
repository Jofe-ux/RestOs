import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { apiSend } from '../api/client'
import { PageHeader } from '../components/ui'
import { url } from './api'
import { useAction } from './hooks'
import { Card, input, Labeled, primary } from './ui'

/** Restablecer el segundo factor de una cuenta (docs/RECUPERACION_SEGUNDO_FACTOR.md). */
export function Accounts() {
  const { t } = useTranslation()
  const { run, busy, notice } = useAction()
  const [email, setEmail] = useState('')
  const [reason, setReason] = useState('')
  const [verified, setVerified] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await run(() => apiSend('POST', url('identities/reset-second-factor/'), { email, reason }), t('admin.accounts.done'))
    if (done) {
      setEmail('')
      setReason('')
      setVerified(false)
    }
  }

  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.accounts')} />
      <Card title={t('admin.accounts.title')}>
        <p className="text-body-md text-on-surface-variant">{t('admin.accounts.hint')}</p>
        {notice}
        <form aria-label={t('admin.accounts.title')} onSubmit={(e) => void submit(e)} className="flex max-w-xl flex-col gap-space-md">
          <Labeled label={t('auth.email')}>
            <input className={input} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Labeled>
          <Labeled label={t('admin.accounts.reason')}>
            <input className={input} required minLength={10} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Labeled>
          <label className="flex min-h-[44px] items-center gap-space-sm">
            <input type="checkbox" className="h-5 w-5 accent-primary" required checked={verified} onChange={(e) => setVerified(e.target.checked)} />
            {t('admin.accounts.verified')}
          </label>
          <button type="submit" className={`${primary} self-start`} disabled={busy || !verified}>{t('admin.accounts.submit')}</button>
        </form>
      </Card>
    </div>
  )
}
