import { useState } from 'react';
import { useClickOutside } from '../../hooks/useClickOutside';
import { effectDurationLabel } from '../../lib/effectDuration';
import { OPPONENT_STATE_LABELS } from '../../lib/opponentStates';
import type { CampaignOverview, OverviewEntry } from '../../types/campaign';

interface CampaignSearchProps {
  overview: CampaignOverview;
  /** With the id of the element on the page that shows the match. */
  onJump: (elementId: string) => void;
}

const effectMatches = (entry: OverviewEntry, elementId: string) =>
  (entry.activeEffects ?? []).map((effect) => ({
    key: `${entry.id}-${effect.id}`,
    elementId,
    label: `${effect.name} (${entry.name})`,
    value: effectDurationLabel(effect),
    category: 'Effekt',
    extra: '',
  }));

/** Finds characters and opponents (also by race, class or companion), the effects on them and fights. */
export function CampaignSearch({ overview, onJump }: CampaignSearchProps) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const containerRef = useClickOutside<HTMLDivElement>(() => setOpen(false));

  const needle = query.trim().toLowerCase();
  const matches = !needle
    ? []
    : [
        ...overview.characters.flatMap((character) => [
          {
            key: character.id,
            elementId: `gm-character-${character.id}`,
            label: character.name,
            value: `${character.hp.current} / ${character.hp.max}`,
            category: 'Charakter',
            extra: `${character.race} ${character.classLabel}`,
          },
          ...character.companions.map((companion) => ({
            key: companion.id,
            elementId: `gm-character-${character.id}`,
            label: `${companion.name} (${character.name})`,
            value: `${companion.hp.current} / ${companion.hp.max}`,
            category: 'Gefährte',
            extra: companion.race,
          })),
          ...[character, ...character.companions].flatMap((entry) => effectMatches(entry, `gm-character-${character.id}`)),
        ]),
        ...overview.encounters.map((encounter) => ({
          key: encounter.id,
          elementId: `gm-encounter-${encounter.id}`,
          label: encounter.name,
          value: OPPONENT_STATE_LABELS[encounter.state],
          category: 'Kampf',
          extra: '',
        })),
        ...overview.opponents.flatMap((opponent) => [
          {
            key: opponent.id,
            elementId: `gm-opponent-${opponent.id}`,
            label: opponent.name,
            value: `${opponent.hp.current} / ${opponent.hp.max}`,
            category: OPPONENT_STATE_LABELS[opponent.state],
            extra: `${opponent.race} ${opponent.classLabel}`,
          },
          ...effectMatches(opponent, `gm-opponent-${opponent.id}`),
        ]),
      ]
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
              onJump(match.elementId);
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
