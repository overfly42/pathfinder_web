import { GmDialog } from './GmDialog';

interface ConfirmDialogProps {
  title: string;
  text: string;
  confirmLabel: string;
  onConfirm: () => void;
  onClose: () => void;
}

export function ConfirmDialog({ title, text, confirmLabel, onConfirm, onClose }: ConfirmDialogProps) {
  return (
    <GmDialog
      title={title}
      onClose={onClose}
      onSubmit={onConfirm}
      footer={
        <>
          <button type="button" className="hp-btn ghost" autoFocus onClick={onClose}>Abbrechen</button>
          <button type="submit" className="hp-btn dmg">{confirmLabel}</button>
        </>
      }
    >
      <p>{text}</p>
    </GmDialog>
  );
}
