import { useState } from 'react';
import { GmDialog } from './GmDialog';

interface NameDialogProps {
  title: string;
  fieldLabel: string;
  confirmLabel: string;
  initialName?: string;
  onConfirm: (name: string) => void;
  onClose: () => void;
}

export function NameDialog({ title, fieldLabel, confirmLabel, initialName = '', onConfirm, onClose }: NameDialogProps) {
  const [value, setValue] = useState(initialName);
  const name = value.trim();
  return (
    <GmDialog
      title={title}
      onClose={onClose}
      onSubmit={() => name && onConfirm(name)}
      footer={<button type="submit" className="hp-btn confirm" disabled={!name}>{confirmLabel}</button>}
    >
      <input
        className="gm-field"
        placeholder={fieldLabel}
        aria-label={fieldLabel}
        autoComplete="off"
        maxLength={80}
        autoFocus
        value={value}
        onChange={(event) => setValue(event.target.value)}
      />
    </GmDialog>
  );
}
