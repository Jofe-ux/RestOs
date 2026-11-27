import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from './ui'

interface PinPadProps {
  length?: number
  /** Si es menor que ``length``, se puede confirmar antes con el botón. */
  minLength?: number
  onComplete: (pin: string) => void
  disabled?: boolean
  error?: string
}

/** Teclado numérico para el PIN de terminal y el PIN de supervisor. El PIN nunca se guarda ni se registra. */
export function PinPad({ length = 4, minLength = length, onComplete, disabled = false, error }: PinPadProps) {
  const { t } = useTranslation()
  const [pin, setPin] = useState('')

  const push = (digit: string) => {
    if (disabled || pin.length >= length) return
    const next = pin + digit
    setPin(next)
    if (next.length === length) {
      onComplete(next)
      setPin('')
    }
  }

  const key = 'h-14 min-w-[44px] rounded-xl bg-surface-container-low text-headline-md tabular-nums transition active:scale-95 hover:bg-surface-container disabled:opacity-50'
  return (
    <div className="flex flex-col items-center gap-space-lg">
      <div className="flex gap-4" role="status" aria-label={t('pin.entered', { count: pin.length, total: length })}>
        {Array.from({ length }, (_, i) => (
          <span key={i} data-filled={i < pin.length} className={`h-4 w-4 rounded-full ${i < pin.length ? 'bg-primary-container' : 'bg-outline-variant/60'}`} />
        ))}
      </div>
      {error && <p role="alert" className="max-w-xs text-center text-body-md text-error">{error}</p>}
      <div className="grid grid-cols-3 gap-space-sm">
        {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
          <button key={d} type="button" className={key} disabled={disabled} onClick={() => push(d)}>
            {d}
          </button>
        ))}
        <button type="button" className={`${key} text-label-md`} disabled={disabled} onClick={() => setPin('')}>
          {t('pin.clear')}
        </button>
        <button type="button" className={key} disabled={disabled} onClick={() => push('0')}>
          0
        </button>
        <button type="button" aria-label={t('pin.backspace')} className={`${key} flex items-center justify-center`} disabled={disabled} onClick={() => setPin((p) => p.slice(0, -1))}>
          <Icon name="backspace" className="text-[24px]" />
        </button>
      </div>
      {minLength < length && (
        <button
          type="button"
          disabled={disabled || pin.length < minLength}
          onClick={() => {
            onComplete(pin)
            setPin('')
          }}
          className="h-12 w-full max-w-xs rounded-lg bg-primary text-label-lg text-on-primary disabled:opacity-50"
        >
          {t('pin.submit')}
        </button>
      )}
    </div>
  )
}
