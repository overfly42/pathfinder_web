import type { OverviewCharacter } from '../../types/campaign';
import { CompanionDetails, EntryDetails } from './EntryDetails';
import { HpButton } from './EntryParts';

interface CharacterCardProps {
  character: OverviewCharacter;
  onEditHp: () => void;
  onLeave: () => void;
}

export function CharacterCard({ character, onEditHp, onLeave }: CharacterCardProps) {
  return (
    <article className="gm-card" id={`gm-character-${character.id}`}>
      <div className="gm-row">
        <div className="gm-grow">
          <div className="gm-name">{character.name}</div>
          <div className="gm-sub">{character.race} · {character.classLabel}</div>
        </div>
        <HpButton entry={character} onClick={onEditHp} />
        <button
          type="button"
          className="gm-icon-btn"
          aria-label={`${character.name} aus der Kampagne nehmen`}
          onClick={onLeave}
        >
          ✕
        </button>
      </div>
      <EntryDetails entry={character} />
      <CompanionDetails companions={character.companions} />
    </article>
  );
}
