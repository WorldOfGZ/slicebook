import type { NewPrint, Offer, RememberedJob, Spool } from '@/api/client';

import { type Ended, type Row, total, traced } from './filament';

export const endedOf = ({ printed_at, seconds }: Offer | RememberedJob): Ended => ({
  at: new Date(printed_at),
  seconds: seconds ?? 0,
});

/** The filament of a print, as its printer says. */
export const rowsOf = ({ filament }: Offer | RememberedJob): Row[] =>
  filament.map((one) => ({ ...one, grams: String(one.grams), spool: '' }));

export const chosenSpools = (rows: readonly Row[]) =>
  rows
    .filter(({ spool, grams }) => spool && Number(grams) > 0)
    .map(({ spool, grams }) => ({ id: spool, grams: Number(grams) }));

/** A print that went well, written down as its printer says. Without spools, nothing is said of them. */
export function asPrinted(offer: Offer, spools?: readonly Spool[]): NewPrint {
  const rows = rowsOf(offer);
  return {
    result: offer.result,
    printed_at: offer.printed_at,
    version: offer.version,
    plate: offer.plates > 1 ? offer.plate : null,
    printer: offer.printer,
    seconds: offer.seconds,
    grams: total(rows) || offer.grams,
    failed_pieces: [],
    notes: '',
    offer: offer.id,
    spools: spools && chosenSpools(traced(rows, spools, endedOf(offer))),
  };
}
