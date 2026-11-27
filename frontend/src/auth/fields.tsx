import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from '../components/ui'

type InputProps = InputHTMLAttributes<HTMLInputElement> & { label: string; icon: string; hint?: string; trailing?: ReactNode }

export function Field({ label, icon, hint, trailing, ...input }: InputProps) {
  const id = useId()
  return (
    <div className="flex flex-col gap-space-xs">
      <label htmlFor={id} className="text-label-md text-on-surface-variant">
        {label}
      </label>
      <div className="relative">
        <Icon name={icon} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[20px] text-outline" />
        {/* 16 px en móvil: evita que iOS amplíe la página al enfocar */}
        <input
          id={id}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className={`h-12 w-full rounded-lg bg-surface-container-low pl-10 text-body-lg text-on-surface focus:outline-none focus:ring-2 focus:ring-primary-container lg:text-body-md ${trailing ? 'pr-12' : 'pr-space-md'}`}
          {...input}
        />
        {trailing}
      </div>
      {hint && (
        <span id={`${id}-hint`} className="text-body-sm text-on-surface-variant">
          {hint}
        </span>
      )}
    </div>
  )
}

export function PasswordField(props: Omit<InputProps, 'icon' | 'type' | 'trailing'>) {
  const { t } = useTranslation()
  const [visible, setVisible] = useState(false)
  return (
    <Field
      {...props}
      icon="lock"
      type={visible ? 'text' : 'password'}
      trailing={
        <button
          type="button"
          aria-label={t(visible ? 'auth.hidePassword' : 'auth.showPassword')}
          aria-pressed={visible}
          onClick={() => setVisible((v) => !v)}
          className="absolute right-0 top-1/2 flex h-12 w-12 -translate-y-1/2 items-center justify-center rounded-lg text-outline"
        >
          <Icon name={visible ? 'visibility_off' : 'visibility'} className="text-[20px]" />
        </button>
      }
    />
  )
}

export function SubmitButton({ pending, children }: { pending: boolean; children: ReactNode }) {
  return (
    <button
      type="submit"
      disabled={pending}
      aria-busy={pending}
      className="flex h-12 w-full items-center justify-center gap-space-xs rounded-lg bg-primary px-space-lg text-label-lg text-on-primary shadow-sm transition-colors hover:bg-on-primary-fixed-variant disabled:opacity-60"
    >
      {children}
      <Icon name={pending ? 'progress_activity' : 'arrow_forward'} className={pending ? 'animate-spin' : ''} />
    </button>
  )
}

export function FormError({ message }: { message: string }) {
  return (
    <div role="alert" className="flex items-start gap-space-sm rounded-lg bg-error-container p-space-md text-body-md text-on-error-container">
      <Icon name="error" className="text-[20px]" />
      <span>{message}</span>
    </div>
  )
}
