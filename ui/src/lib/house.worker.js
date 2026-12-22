import { engineFor } from '../../../research/household/household.mjs';

let engine = null;

self.onmessage = ({ data }) => {
  try {
    if (data.load) engine = engineFor(data.load, { paths: data.lives, past: data.past });
    else self.postMessage({ id: data.id, answer: engine.answer(data.over, data.count, data.age) });
  } catch (e) {
    self.postMessage({ id: data.id ?? null, error: e.message });
  }
};
