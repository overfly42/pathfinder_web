import { useEffect, useState } from 'react';
import { apiGet } from '../../api/client';
import type { GearItem, MaterialOption } from '../../types/character';

const ENHANCEMENT_OPTIONS = ['+0', '+1', '+2', '+3', '+4', '+5'];
const WEAPON_PROPERTIES = [
  'Flammend',
  'Eisig',
  'Stoßend',
  'Scharf',
  'Geschwindigkeit',
  'Wachsam',
  'Tödliche Präzision',
  'Geisterberührung',
];

interface ItemDetailModalProps {
  item: GearItem | null;
  onClose: () => void;
  onSave: (id: string, enhancement: string, isMasterwork: boolean, properties: string[], materialId: string | null) => void;
}

export function ItemDetailModal({ item, onClose, onSave }: ItemDetailModalProps) {
  const [enhancement, setEnhancement] = useState('+0');
  const [isMasterwork, setIsMasterwork] = useState(false);
  const [properties, setProperties] = useState<string[]>([]);
  const [materialId, setMaterialId] = useState<string | null>(null);
  // The special material catalog, loaded once the first item that can have one is opened.
  const [materials, setMaterials] = useState<MaterialOption[] | null>(null);
  const [materialsError, setMaterialsError] = useState(false);

  // Re-seed the edit state from the actual item's stored values every time a (different) item
  // is opened, instead of keeping whatever the previous item left behind.
  useEffect(() => {
    if (!item) return;
    setEnhancement(item.enhancement ?? '+0');
    setIsMasterwork(item.isMasterwork ?? false);
    setProperties(item.properties ?? []);
    setMaterialId(item.material?.id ?? null);
  }, [item]);

  const needsMaterials = item?.materialKind != null && materials === null;
  useEffect(() => {
    if (!needsMaterials) return;
    apiGet<MaterialOption[]>('/api/materials')
      .then(setMaterials)
      .catch(() => setMaterialsError(true));
  }, [needsMaterials]);

  const materialOptions = (materials ?? []).filter((m) => item?.materialKind && m.appliesTo.includes(item.materialKind));
  const selectedMaterial = materialOptions.find((m) => m.id === materialId) ?? null;
  const masterworkFromMaterial = selectedMaterial?.countsAsMasterwork ?? false;

  function toggleProperty(property: string) {
    setProperties((prev) =>
      prev.includes(property) ? prev.filter((p) => p !== property) : [...prev, property],
    );
  }

  function handleDone() {
    if (item) onSave(item.id, enhancement, isMasterwork, properties, materialId);
    onClose();
  }

  return (
    <div
      className={`modal-overlay${item ? ' open' : ''}`}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{item?.name ?? 'Gegenstand'}</h2>
          <button type="button" className="modal-close" onClick={onClose}>✕</button>
        </div>
        <div className="modal-body">
          <div className="detail-group">
            <div className="detail-label">Verstärkung</div>
            <div className="chip-row single">
              {ENHANCEMENT_OPTIONS.map((value) => (
                <button
                  key={value}
                  type="button"
                  className={`chip${enhancement === value ? ' active' : ''}`}
                  onClick={() => setEnhancement(value)}
                >
                  {value}
                </button>
              ))}
            </div>
          </div>

          {item?.materialKind && (
            <div className="detail-group">
              <div className="detail-label">Material</div>
              {materialsError ? (
                <p className="desc">Materialien konnten nicht geladen werden.</p>
              ) : (
                <select
                  className="material-select"
                  value={materialId ?? ''}
                  disabled={materials === null}
                  onChange={(e) => setMaterialId(e.target.value || null)}
                >
                  <option value="">— kein besonderes Material —</option>
                  {materialOptions.map((m) => (
                    <option key={m.id} value={m.id}>{m.name}</option>
                  ))}
                </select>
              )}
              {selectedMaterial && (
                <div className="material-info">
                  {selectedMaterial.restrictionNote && <p className="desc">{selectedMaterial.restrictionNote}</p>}
                  {selectedMaterial.priceModifiers.length > 0 && (
                    <p className="desc">
                      Preis: {selectedMaterial.priceModifiers.map((p) => `${p.item} ${p.price}`).join(' · ')}
                    </p>
                  )}
                  {selectedMaterial.description && (
                    <details>
                      <summary>Regeltext</summary>
                      {selectedMaterial.description.split('\n\n').map((paragraph) => (
                        <p className="desc" key={paragraph}>{paragraph}</p>
                      ))}
                    </details>
                  )}
                </div>
              )}
            </div>
          )}

          <div className="detail-group">
            <div className="detail-label">Meisterarbeit</div>
            <div className="chip-row single">
              {masterworkFromMaterial ? (
                <button type="button" className="chip active" disabled title="Das Material gilt immer als Meisterarbeit">
                  Ja (durch {selectedMaterial?.name})
                </button>
              ) : (
                <button
                  type="button"
                  className={`chip${isMasterwork ? ' active' : ''}`}
                  onClick={() => setIsMasterwork((prev) => !prev)}
                >
                  {isMasterwork ? 'Ja' : 'Nein'}
                </button>
              )}
            </div>
          </div>

          <div className="detail-group">
            <div className="detail-label">Waffeneigenschaften</div>
            <div className="chip-row multi">
              {WEAPON_PROPERTIES.map((property) => (
                <button
                  key={property}
                  type="button"
                  className={`chip${properties.includes(property) ? ' active' : ''}`}
                  onClick={() => toggleProperty(property)}
                >
                  {property}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="modal-foot">
          <button type="button" className="hp-btn confirm" onClick={handleDone}>Fertig</button>
        </div>
      </div>
    </div>
  );
}
