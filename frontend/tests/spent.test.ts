import { describe, expect, it } from 'vitest';

import type { Cost } from '@/api/client';
import { added } from '@/views/project/spent';

const cost = (parts: Cost['parts'], basis: Cost['basis'] = {}, more: Partial<Cost> = {}): Cost => ({
  total: Object.values(parts).reduce((sum, one) => sum + one, 0), currency: 'EUR', parts, basis, sale: null, filaments: [], printer: null, ...more,
});

describe('what several prints cost together', () => {
  it('adds up each part, its time and its weight, at the prices that they share', () => {
    const [one, two] = [
      cost({ filament: 0.4, electricity: 0.02, preparation: 2.5 }, { seconds: 3600, grams: 20, filament_price: 20, power: 100, electricity_price: 0.2, minutes: 10, hourly_price: 15 }),
      cost({ filament: 0.9, electricity: 0.04, preparation: 2.5 }, { seconds: 7200, grams: 30, filament_price: 30, power: 100, electricity_price: 0.2, minutes: 10, hourly_price: 15 }),
    ];
    const all = added([{ ...one, printer: 'U1' }, { ...two, printer: 'U1' }]);
    expect(all?.total).toBeCloseTo(6.36);
    expect(all?.parts.filament).toBeCloseTo(1.3);
    expect(all?.parts.electricity).toBeCloseTo(0.06);
    expect(all?.parts.preparation).toBe(5);
    expect(all?.basis).toMatchObject({ seconds: 10800, grams: 50, minutes: 20, power: 100, hourly_price: 15 });
    // Two filaments have one price together, as in a single print.
    expect(all?.basis.filament_price).toBeCloseTo(26);
    expect(all?.printer).toBe('U1');
    // Cents that were rounded one after the other do not change the price of a kilogram.
    const small = cost({ filament: 0.22 }, { grams: 14, filament_price: 15.5 });
    expect(added([small, small, small])?.basis.filament_price).toBe(15.5);
  });

  it('leaves out a price that changed, and a number that one of them lacks', () => {
    const all = added([
      cost({ machine: 0.1, preparation: 2.5 }, { seconds: 3600, machine_price: 0.1, minutes: 10, hourly_price: 15 }, { printer: 'U1' }),
      cost({ machine: 0.2, preparation: 3 }, { machine_price: 0.1, minutes: 10, hourly_price: 18 }, { printer: 'A1' }),
    ]);
    expect(all?.basis).toEqual({ machine_price: 0.1, minutes: 20 });
    expect(all?.printer).toBeNull();
  });

  it('keeps a part that only some of them have', () => {
    expect(added([cost({ filament: 1 }), cost({ filament: 1, glue: 0.5 })])?.parts).toEqual({ filament: 2, glue: 0.5 });
  });

  it('says nothing rather than parts that do not give the total', () => {
    expect(added([cost({ filament: 1 }), cost({}, {}, { total: 3 })])).toBeUndefined();
    expect(added([])).toBeUndefined();
    // One that cost nothing takes nothing away.
    expect(added([cost({ filament: 1 }), cost({})])?.parts).toEqual({ filament: 1 });
  });
});
