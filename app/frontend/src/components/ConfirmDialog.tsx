import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import { Button, IconButton } from '../ui/Button';
import { Modal } from '../ui/Modal';

type ConfirmOptions = {
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: 'danger' | 'default';
};

type ConfirmRequest = ConfirmOptions & {
  resolve: (confirmed: boolean) => void;
};

function ConfirmDialog({ request, onResolve }: { request: ConfirmRequest; onResolve: (confirmed: boolean) => void }) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const handleCancel = useCallback(() => onResolve(false), [onResolve]);
  const handleConfirm = useCallback(() => onResolve(true), [onResolve]);

  return (
    <Modal
      role="alertdialog"
      className={`confirm-dialog is-${request.tone ?? 'danger'}`}
      overlayClassName="confirm-dialog-overlay"
      ariaLabelledBy="confirm-dialog-title"
      ariaDescribedBy="confirm-dialog-description"
      initialFocusRef={cancelRef}
      onClose={handleCancel}
    >
        <IconButton appearance="ghost" className="confirm-dialog-close" aria-label="关闭" onClick={handleCancel}>
          <X />
        </IconButton>
        <span className="confirm-dialog-icon" aria-hidden="true"><AlertTriangle className="h-5 w-5" /></span>
        <div className="confirm-dialog-copy">
          <h2 id="confirm-dialog-title">{request.title}</h2>
          <p id="confirm-dialog-description">{request.description}</p>
        </div>
        <footer className="confirm-dialog-actions">
          <Button ref={cancelRef} variant="secondary" className="confirm-dialog-cancel" onClick={handleCancel}>
            {request.cancelLabel ?? '取消'}
          </Button>
          <Button variant={request.tone === 'default' ? 'primary' : 'danger'} className="confirm-dialog-confirm" onClick={handleConfirm}>
            {request.confirmLabel ?? '确认'}
          </Button>
        </footer>
    </Modal>
  );
}

export function useConfirmDialog(): {
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  confirmDialog: ReactNode;
} {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  const requestRef = useRef<ConfirmRequest | null>(null);

  const resolveRequest = useCallback((confirmed: boolean) => {
    setRequest((current) => {
      current?.resolve(confirmed);
      requestRef.current = null;
      return null;
    });
  }, []);

  const confirm = useCallback((options: ConfirmOptions) => new Promise<boolean>((resolve) => {
    setRequest((current) => {
      current?.resolve(false);
      const nextRequest = { ...options, resolve };
      requestRef.current = nextRequest;
      return nextRequest;
    });
  }), []);

  useEffect(() => () => {
    requestRef.current?.resolve(false);
    requestRef.current = null;
  }, []);

  return {
    confirm,
    confirmDialog: request ? <ConfirmDialog request={request} onResolve={resolveRequest} /> : null
  };
}
