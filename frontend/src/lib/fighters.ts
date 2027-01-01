import type { CampaignOverview, Opponent, OverviewCharacter } from '../types/campaign';

/** Anyone who can take part in a fight. `id` is `Combatant.id`. */
export type Fighter =
  | { id: string; path: string; entry: OverviewCharacter; opponent: null }
  | { id: string; path: string; entry: Opponent; opponent: Opponent };

/** The player characters, then the opponents. `path` leads to their API resource. */
export function fightersOf(overview: CampaignOverview): Fighter[] {
  return [
    ...overview.characters.map((entry) => ({
      id: entry.membershipId,
      path: `/api/characters/${entry.id}`,
      entry,
      opponent: null,
    })),
    ...overview.opponents.map((entry) => ({ id: entry.id, path: `/api/occurrences/${entry.id}`, entry, opponent: entry })),
  ];
}
