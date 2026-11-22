import { useEffect, useRef, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from './ui'
import { PinPad } from './PinPad'

interface ApprovalDialogProps {
  open: boolean
  title: string
  summary: ReactNode
  onCancel: () => void
  onApprove: (pin: string) => void
  error?: string
}

/**
 * Autorización de supervisor con PIN (MATRIZ §4, SoD-1). El diálogo solo recoge el PIN: quién puede
 * autorizar y que no sea el solicitante lo verifica SIEMPRE el servidor.
 */
export function ApprovalDialog({ open, title, summary, onCancel, onApprove, error }: ApprovalDialogProps) {
  const { t } = useTranslation()
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    ref.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onCancel()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onCancel])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-[#0F172A]/40 p-space-lg">
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-md rounded-2xl bg-surface-container-lowest p-space-xl shadow-lg outline-none">
        <div className="mb-space-lg flex items-start justify-between gap-space-md">
          <div className="flex flex-col gap-1">
            <span className="text-label-sm uppercase tracking-wider text-primary">{t('approval.required')}</span>
            <h2 className="text-headline-md">{title}</h2>
          </div>
          <button type="button" aria-label={t('approval.cancel')} onClick={onCancel} className="text-outline">
            <Icon name="close" className="text-[24px]" />
          </button>
        </div>
        <div className="mb-space-lg rounded-lg bg-surface-container-low p-space-md text-body-md">{summary}</div>
        <PinPad onComplete={onApprove} error={error} />
        <p className="mt-space-lg text-center text-body-sm text-on-surface-variant">{t('approval.hint')}</p>
      </div>
    </div>
  )
}
