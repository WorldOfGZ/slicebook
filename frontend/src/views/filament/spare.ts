import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import { useMeasures } from '@/i18n/format';
import { isLow, spareOf } from '@/spools';

/** What can go on after a spool, in words. Nothing to say of one that is not running out alone. */
export function useSpare() {
  const { t } = useI18n();
  const { weight } = useMeasures();
  return (spool: Spool, spools: readonly Spool[]): string => {
    const spare = spareOf(spool, spools);
    if (!spare) return isLow(spool) ? t('filament.no_spare') : '';
    const about = { weight: spare.left === null ? '?' : weight(spare.left), place: spare.location };
    return t(spare.location ? 'filament.spare_at' : 'filament.spare', about);
  };
}
