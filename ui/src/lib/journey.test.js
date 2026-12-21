import { describe, expect, it } from 'vitest';
import plan from '../fixtures/engine.fi-plan.json';
import { baseLine, crossing, curve, curvePath, goalWords, journey, stopsTo } from './journey.js';

describe('stops on the way', () => {
  it('are five, and the last one is the goal', () => {
    expect(stopsTo(1000000)).toEqual([50000, 100000, 250000, 500000, 1000000]);
    expect(stopsTo(700000)).toEqual([35000, 70000, 175000, 350000, 700000]);
  });

  it('put the rocket between the last stop passed and the next one', () => {
    const j = journey({ value: 75000, target: 1000000, when: () => '2028-03-01' });
    expect(j.stops.map((s) => s.done)).toEqual([true, false, false, false, false]);
    expect(j.next).toBe(1);
    expect(j.at).toBeCloseTo(1.5, 6);
    expect(j.left).toBe(25000);
    expect(j.stops[0].when).toBeNull();
    expect(j.stops[1].when).toBe('Mar 2028');
  });

  it('take a range of dates when the simulator has one', () => {
    const j = journey({ value: 10, target: 100000, when: () => ({ mid: '2030-05-01', early: '2029-01-01', late: null }) });
    expect(j.stops[0]).toMatchObject({ when: 'May 2030', early: 'Jan 2029', late: null });
  });

  it('end at the goal, and stay away without a goal', () => {
    expect(journey({ value: 1200000, target: 1000000 })).toMatchObject({ at: 5, next: null, arrived: true });
    expect(journey({ value: 500, target: null })).toBeNull();
    expect(journey({ value: null, target: 1000 })).toBeNull();
  });
});

describe('the plan line', () => {
  it('gives the day it passes a value', () => {
    const line = [{ date: '2027-01-01', p50: 0 }, { date: '2028-01-01', p50: 100 }];
    expect(crossing(line, 50)).toBe('2027-07-02');
    expect(crossing(line, 0)).toBe('2027-01-01');
    expect(crossing(line, 200)).toBeNull();
    expect(crossing(null, 5)).toBeNull();
  });

  it('is the base scenario in the case the desk uses', () => {
    expect(baseLine(plan).length).toBeGreaterThan(5);
    expect(baseLine(null)).toEqual([]);
  });
});

describe('the drawing', () => {
  it('climbs from left to right inside the scene', () => {
    expect(curve(0).x).toBeLessThan(curve(5).x);
    expect(curve(0).y).toBeGreaterThan(curve(5).y);
    expect(curve(9)).toEqual(curve(5));
    expect(curvePath(0, 1)).toMatch(/^M50\.0 176\.0L/);
    expect(goalWords(1000000, '35')).toBe('$1M by 35');
    expect(goalWords(null)).toBeNull();
  });
});
