import { useEffect, type FormEvent, type ReactNode } from 'react';

interface GmDialogProps {
  title: string;
  onClose: () => void;
  /** Enter in a field, or the submit button in `footer`. */
  onSubmit?: () => void;
  footer: ReactNode;
  children: ReactNode;
}

export function GmDialog({ title, onClose, onSubmit, footer, children }: GmDialogProps) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose();
    }
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    onSubmit?.();
  }

  return (
    <div
      className="modal-overlay open"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <form className="modal-dialog gm-dialog" role="dialog" aria-modal="true" aria-label={title} onSubmit={handleSubmit}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="modal-close" aria-label="Schließen" onClick={onClose}>✕</button>
        </div>
        <div className="modal-body">{children}</div>
        <div className="modal-foot">{footer}</div>
      </form>
    </div>
  );
}
