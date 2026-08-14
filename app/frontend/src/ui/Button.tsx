import { forwardRef, type ButtonHTMLAttributes } from 'react';

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
type ButtonSize = 'compact' | 'sm' | 'md' | 'lg';

function classNames(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(' ');
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, type = 'button', variant = 'secondary', size = 'md', ...props },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      className={classNames('ds-button', `ds-button--${variant}`, `ds-button--${size}`, className)}
      {...props}
    />
  );
});

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  'aria-label': string;
  size?: 'compact' | 'default';
  tone?: 'default' | 'danger';
  appearance?: 'outlined' | 'ghost';
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { className, type = 'button', size = 'default', tone = 'default', appearance = 'outlined', ...props },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      className={classNames(
        'ds-icon-button',
        size === 'compact' && 'ds-icon-button--compact',
        tone === 'danger' && 'ds-icon-button--danger',
        appearance === 'ghost' && 'ds-icon-button--ghost',
        className
      )}
      {...props}
    />
  );
});
