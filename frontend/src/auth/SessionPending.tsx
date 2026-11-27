import { useTranslation } from 'react-i18next'
import { Icon } from '../components/ui'

/** Mientras se comprueba la sesión (o si el servidor no responde): nunca se muestra contenido protegido. */
export function SessionPending({ failed, retry }: { failed: boolean; retry: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-space-md bg-background p-space-xl text-center text-on-surface">
      {failed ? (
        <>
          <p role="alert" className="text-body-lg">
            {t('auth.session.failed')}
          </p>
          <button type="button" onClick={retry} className="h-11 rounded-lg bg-primary px-space-xl text-label-lg text-on-primary">
            {t('auth.session.retry')}
          </button>
        </>
      ) : (
        <p role="status" className="flex items-center gap-space-sm text-body-lg">
          <Icon name="progress_activity" className="animate-spin" />
          {t('auth.session.checking')}
        </p>
      )}
    </div>
  )
}
