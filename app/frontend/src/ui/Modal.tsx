import { useEffect, useRef, type ReactNode, type RefObject } from 'react';
import { createPortal } from 'react-dom';

const focusableSelector = [
  'button:not([disabled])',
  '[href]',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])'
].join(',');

export interface ModalProps {
  children: ReactNode;
  onClose: () => void;
  ariaLabelledBy: string;
  ariaDescribedBy?: string;
  role?: 'dialog' | 'alertdialog';
  className?: string;
  overlayClassName?: string;
  closeOnBackdrop?: boolean;
  initialFocusRef?: RefObject<HTMLElement | null>;
  returnFocusRef?: RefObject<HTMLElement | null>;
}

export function Modal({
  children,
  onClose,
  ariaLabelledBy,
  ariaDescribedBy,
  role = 'dialog',
  className = '',
  overlayClassName = '',
  closeOnBackdrop = true,
  initialFocusRef,
  returnFocusRef
}: ModalProps) {
  const dialogRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const root = document.getElementById('root');
    const previousRootAriaHidden = root?.getAttribute('aria-hidden');
    const previousRootInert = root?.inert ?? false;
    const previousBodyOverflow = document.body.style.overflow;

    const focusInitialElement = () => {
      const target = initialFocusRef?.current
        ?? dialogRef.current?.querySelector<HTMLElement>(focusableSelector)
        ?? dialogRef.current;
      target?.focus();
    };

    focusInitialElement();
    if (root) {
      root.inert = true;
      root.setAttribute('aria-hidden', 'true');
    }
    document.body.style.overflow = 'hidden';

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = [...dialogRef.current.querySelectorAll<HTMLElement>(focusableSelector)]
        .filter((element) => !element.hidden && element.getAttribute('aria-hidden') !== 'true');
      if (focusable.length === 0) {
        event.preventDefault();
        dialogRef.current.focus();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', handleKeyDown, true);
    return () => {
      document.removeEventListener('keydown', handleKeyDown, true);
      document.body.style.overflow = previousBodyOverflow;
      if (root) {
        root.inert = previousRootInert;
        if (previousRootAriaHidden == null) root.removeAttribute('aria-hidden');
        else root.setAttribute('aria-hidden', previousRootAriaHidden);
      }
      window.requestAnimationFrame(() => (returnFocusRef?.current ?? previousFocus)?.focus());
    };
  }, [initialFocusRef, onClose, returnFocusRef]);

  if (typeof document === 'undefined') return null;

  return createPortal(
    <div
      className={`ds-modal-overlay ${overlayClassName}`.trim()}
      onMouseDown={(event) => {
        if (closeOnBackdrop && event.target === event.currentTarget) onClose();
      }}
    >
      <section
        ref={dialogRef}
        className={`ds-modal ${className}`.trim()}
        role={role}
        aria-modal="true"
        aria-labelledby={ariaLabelledBy}
        aria-describedby={ariaDescribedBy}
        tabIndex={-1}
      >
        {children}
      </section>
    </div>,
    document.body
  );
}
