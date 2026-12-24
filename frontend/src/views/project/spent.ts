import type { Cost } from '@/api/client';

/** They add up. The other numbers of a cost are prices. */
const QUANTITIES = ['seconds', 'grams', 'minutes'];

/**
 * What several prints cost, as if they were a single one. All in the same currency.
 *
 * A number that one of them lacks is left out, and so is a price that changed from one print to the
 * next: an amount without its reason is better than a reason that does not give the amount.
 */
export function added(costs: readonly Cost[]): Cost | undefined {
  const [first] = costs;
  // The parts have to give the total.
  if (!first || costs.some(({ total, parts }) => total && !Object.keys(parts).length)) return undefined;

  const parts: Cost['parts'] = {};
  for (const cost of costs) {
    for (const [name, value] of Object.entries(cost.parts)) parts[name] = (parts[name] ?? 0) + value;
  }
  const basis: Cost['basis'] = {};
  for (const [name, value] of Object.entries(first.basis)) {
    const all = costs.map((one) => one.basis[name]);
    if (all.some((one) => one === undefined)) continue;
    if (QUANTITIES.includes(name)) basis[name] = all.reduce<number>((sum, one) => sum + (one ?? 0), 0);
    else if (all.every((one) => one === value)) basis[name] = value;
  }
  // Filaments of several prices have one together, as in a single print. It is worked out from the
  // prices, and not from amounts that were rounded one print after the other.
  if (basis.grams && costs.every((one) => one.basis.filament_price !== undefined)) {
    const spent = costs.reduce((sum, one) => sum + (one.basis.grams ?? 0) * (one.basis.filament_price ?? 0), 0);
    basis.filament_price = Math.round((spent / basis.grams) * 100) / 100;
  }
  return {
    total: costs.reduce((sum, { total }) => sum + total, 0),
    currency: first.currency,
    parts,
    basis,
    sale: null,
    filaments: [],
    printer: costs.every(({ printer }) => printer === first.printer) ? first.printer : null,
  };
}
