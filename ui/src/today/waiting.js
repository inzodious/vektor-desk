import { useDeck } from './context.js';

export function useWaiting() {
  const { cards } = useDeck();
  return cards.length || null;
}
