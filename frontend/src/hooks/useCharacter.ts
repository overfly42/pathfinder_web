import { useRefreshedResource } from './useRefreshedResource';
import type { Character } from '../types/character';

/** One character's sheet. `refetch` after a gear/slot mutation pulls the freshly computed sheet
 *  (armorClass, equipmentSlots, ...) instead of hand-patching local state. */
export function useCharacter(id: string, options: { autoRefresh?: boolean } = {}) {
  const { data, setData, ...rest } = useRefreshedResource<Character>(id ? `/api/characters/${id}` : null, options);
  return { character: data, setCharacter: setData, ...rest };
}
