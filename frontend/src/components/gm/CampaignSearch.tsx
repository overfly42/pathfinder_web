import { useState } from 'react';
import { useClickOutside } from '../../hooks/useClickOutside';
import { effectDurationLabel } from '../../lib/effectDuration';
import type { OverviewCharacter } from '../../types/campaign';

interface CampaignSearchProps {
  characters: OverviewCharacter[];
  onJump: (characterId: string) => void;
}

/** Finds characters (also by race, class or companion) and the effects on them. */
export function CampaignSearch({ characters, onJump }: CampaignSearchProps) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const containerRef = useClickOutside<HTMLDivElement>(() => setOpen(false));

  const needle = query.trim().toLowerCase();
  const matches = !needle
    ? []
    : characters
        .flatMap((character) => [
          {
            key: character.id,
            characterId: character.id,
            label: character.name,
            value: `${character.hp.current} / ${character.hp.max}`,
            category: 'Charakter',
            extra: `${character.race} ${character.classLabel}`,
          },
          ...character.companions.map((companion) => ({
            key: companion.id,
            characterId: character.id,
            label: `${companion.name} (${character.name})`,
            value: `${companion.hp.current} / ${companion.hp.max}`,
            category: 'Gefährte',
            extra: companion.race,
          })),
          ...[character, ...character.companions].flatMap((entry) =>
            (entry.activeEffects ?? []).map((effect) => ({
              key: `${entry.id}-${effect.id}`,
              characterId: character.id,
              label: `${effect.name} (${entry.name})`,
              value: effectDurationLabel(effect),
              category: 'Effekt',
              extra: '',
            })),
          ),
        ])
        .filter((entry) => `${entry.label} ${entry.category} ${entry.extra}`.toLowerCase().includes(needle))
        .slice(0, 8);

  return (
    <div className="global-search" ref={containerRef}>
      <span className="search-icon" aria-hidden="true">🔍</span>
      <input
        type="text"
        placeholder="Suche …"
        aria-label="Kampagne durchsuchen"
        autoComplete="off"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
      />
      <div className={`search-results${open && needle ? ' open' : ''}`}>
        {matches.length === 0 && <div className="search-empty">Keine Treffer</div>}
        {matches.map((match) => (
          <button
            type="button"
            className="search-result-item"
            key={match.key}
            onClick={() => {
              onJump(match.characterId);
              setQuery('');
              setOpen(false);
            }}
          >
            <span className="sr-label">{match.label}</span>
            <span className="sr-value">{match.value}</span>
            <span className="sr-cat">{match.category}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
