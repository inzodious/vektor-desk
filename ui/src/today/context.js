import { createContext, useContext } from 'react';

export const DeckContext = createContext({ cards: [], ahead: [], later: 0, next: null, done: 0, loading: true, error: null, pending: null, act: () => {}, putOff: () => {}, undo: () => {}, bringBack: () => {}, reload: () => {}, today: null, fail: null });

export const useDeck = () => useContext(DeckContext);
