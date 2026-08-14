import type { ReactNode } from 'react';

export interface FormFieldProps {
  label: ReactNode;
  children: ReactNode;
  htmlFor?: string;
  hint?: ReactNode;
  error?: ReactNode;
  required?: boolean;
  className?: string;
}

export function FormField({ label, children, htmlFor, hint, error, required, className = '' }: FormFieldProps) {
  return (
    <div className={`ds-form-field ${className}`.trim()}>
      <label className="ds-form-field__label" htmlFor={htmlFor}>
        {label}{required && <span className="ds-form-field__required"> *</span>}
      </label>
      {children}
      {error ? <span className="ds-form-field__error">{error}</span> : hint ? <span className="ds-form-field__hint">{hint}</span> : null}
    </div>
  );
}
