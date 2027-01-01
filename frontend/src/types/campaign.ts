import type { Character } from './character';

export interface Campaign {
  id: string;
  name: string;
}

/** What `/sl` shows of one sheet — the same values as on the sheet itself. */
export type OverviewEntry = Pick<
  Character,
  | 'id'
  | 'name'
  | 'race'
  | 'level'
  | 'hp'
  | 'armorClass'
  | 'armorClassTouch'
  | 'armorClassFlatFooted'
  | 'initiative'
  | 'saves'
  | 'senses'
  | 'activeEffects'
> & { perception: string | null };

export interface OverviewCharacter extends OverviewEntry {
  /** "Kämpfer 2 / Magier 1" */
  classLabel: string;
  companions: OverviewEntry[];
  /** Identifies it in a fight (`Combatant.id`). */
  membershipId: string;
}

export type OpponentState = 'prepared' | 'active' | 'done';

/** One NPC or monster in a campaign ("Goblin 2"); `id` is the occurrence's, see `/occurrence/:id`. */
export interface Opponent extends OverviewEntry, Pick<Character, 'speed' | 'weaponAttacks'> {
  characterId: string;
  role: 'npc' | 'monster';
  classLabel: string;
  state: OpponentState;
  encounterId: string | null;
}

/** A fight prepared by the game master. Setting its state also sets its opponents'. */
export interface Encounter {
  id: string;
  name: string;
  state: OpponentState;
  /** 0 = the fight hasn't begun. */
  round: number;
  /** In turn order. */
  combatants: Combatant[];
  /** Whose turn it is. */
  currentId: string | null;
}

/** `id`: a player character's `membershipId` or an opponent's `id`. */
export interface Combatant {
  id: string;
  initiative: number;
}

export interface CampaignOverview extends Campaign {
  characters: OverviewCharacter[];
  opponents: Opponent[];
  encounters: Encounter[];
  formerCharacters: { id: string; name: string }[];
}

export interface CharacterChoice {
  id: string;
  name: string;
  race: string;
  classLabel: string;
  userName: string;
  /** The campaign it takes part in right now. */
  campaign: Campaign | null;
}

/** An NPC or monster (`GET /api/campaigns/opponent-choices`). */
export interface OpponentChoice {
  id: string;
  name: string;
  role: 'npc' | 'monster';
  race: string;
  classLabel: string;
}
