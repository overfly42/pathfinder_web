import { useState } from 'react';
import { useClickOutside } from '../../hooks/useClickOutside';
import type { Campaign } from '../../types/campaign';

interface CampaignPickerProps {
  campaigns: Campaign[];
  current: Campaign | null;
  onSelect: (id: string) => void;
  onRename: (id: string, name: string) => void;
  onDelete: (campaign: Campaign) => void;
}

export function CampaignPicker({ campaigns, current, onSelect, onRename, onDelete }: CampaignPickerProps) {
  const [open, setOpen] = useState(false);
  const [renaming, setRenaming] = useState<Campaign | null>(null);
  const containerRef = useClickOutside<HTMLDivElement>(() => {
    setOpen(false);
    setRenaming(null);
  });

  function confirmRename() {
    if (renaming?.name.trim()) onRename(renaming.id, renaming.name.trim());
    setRenaming(null);
  }

  return (
    <div className="picker gm-picker" ref={containerRef}>
      <label>Kampagne</label>
      <button type="button" className="picker-control" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <div className="label">{current?.name ?? '– keine Kampagne –'}</div>
        <div className="chev">▾</div>
      </button>
      <div className={`search-results${open ? ' open' : ''}`}>
        {campaigns.length === 0 && <div className="search-empty">Noch keine Kampagne angelegt.</div>}
        {campaigns.map((campaign) =>
          renaming?.id === campaign.id ? (
            <div className="gm-drop-row" key={campaign.id}>
              <input
                className="gm-field dark"
                aria-label="Neuer Name"
                maxLength={80}
                autoFocus
                value={renaming.name}
                onChange={(event) => setRenaming({ ...renaming, name: event.target.value })}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') confirmRename();
                  if (event.key === 'Escape') setRenaming(null);
                }}
              />
              {/* The click removes this button from the page; without stopping it here, it would count
                  as a click outside and close the list. */}
              <button
                type="button"
                className="gm-icon-btn light"
                aria-label="Namen speichern"
                onClick={(event) => {
                  event.nativeEvent.stopImmediatePropagation();
                  confirmRename();
                }}
              >
                ✓
              </button>
            </div>
          ) : (
            <div className="gm-drop-row" key={campaign.id}>
              <button
                type="button"
                className={`gm-drop-main${campaign.id === current?.id ? ' current' : ''}`}
                onClick={() => {
                  onSelect(campaign.id);
                  setOpen(false);
                }}
              >
                {campaign.name}
              </button>
              <button
                type="button"
                className="gm-icon-btn light"
                aria-label={`${campaign.name} umbenennen`}
                onClick={(event) => {
                  event.nativeEvent.stopImmediatePropagation();
                  setRenaming(campaign);
                }}
              >
                ✎
              </button>
              <button
                type="button"
                className="gm-icon-btn light"
                aria-label={`${campaign.name} löschen`}
                onClick={() => {
                  setOpen(false);
                  onDelete(campaign);
                }}
              >
                ✕
              </button>
            </div>
          ),
        )}
      </div>
    </div>
  );
}
