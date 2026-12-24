<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { nameOf } from '@/colors';
import SpoolPicture from '@/components/SpoolPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import { useMeasures } from '@/i18n/format';
import { drawnColor } from '@/spools';
import { useSession } from '@/stores/session';

import { type Answer, monthsOf } from './use';
import UseColumns from './UseColumns.vue';
import UseFigures from './UseFigures.vue';

/** What the prints that people wrote down used: in all, over time, then by filament and by material. */
const props = defineProps<Answer>();
const { t } = useI18n();
const { money, percent, weight } = useMeasures();
const session = useSession();

/** What nobody knows anything of is not one more. */
const known = (all: { material: string | null; name?: string | null }[]) =>
  all.filter(({ material, name }) => name ?? material).length;

const figures = computed(() => {
  const { filaments, materials, paid, total } = props.use;
  const partly = paid && paid.grams < total.grams - 1;
  const lost = [
    percent(Math.round((100 * total.lost) / total.grams)),
    paid?.lost && money(paid.lost, paid.currency),
  ].filter(Boolean);
  return [
    {
      name: t('filament.used_in_all'),
      value: weight(total.grams),
      about: [t('filament.filaments', known(filaments)), t('filament.materials', known(materials))].join(', '),
    },
    ...(paid?.price
      ? [{
          name: t('filament.it_cost'),
          value: money(paid.price, paid.currency),
          // A sum that lacks some of the prints would be wrong, and nobody would know.
          about: t(partly ? 'filament.per_kg_of' : 'filament.per_kg', {
            price: money((1000 * paid.price) / paid.grams, paid.currency),
            weight: weight(paid.grams),
          }),
        }]
      : []),
    {
      name: t('filament.lost'),
      value: weight(total.lost),
      about: total.lost ? t('filament.lost_share', { share: lost[0], more: lost[1] ? `, ${lost[1]}` : '' }) : t('filament.none_lost'),
      danger: total.lost > 0,
    },
    {
      name: t('filament.on_average'),
      value: weight(total.grams / monthsOf(props.use, props.end)),
      about: t('filament.per_month'),
    },
  ];
});

/** Without a spool, a colour tells one PLA from another. Nobody misses a spool where nothing knows them. */
function described(value: string | null): string | undefined {
  const color = value ? t(`color.${nameOf(value)}`) : undefined;
  if (!session.spools) return color;
  return color ? t('filament.color_no_spool', { color }) : t('filament.no_spool');
}

/** The most used ones say it all: the rest unfolds. */
const FIRST = 10;
const unfolded = ref(false);
watch(() => props.period, () => (unfolded.value = false));
const folded = computed(() => !unfolded.value && props.use.filaments.length > FIRST + 1);
const filaments = computed(() => {
  const { filaments: all } = props.use;
  const most = all[0]?.grams || 1;
  return (folded.value ? all.slice(0, FIRST) : all).map((one) => ({
    ...one,
    key: [one.name, one.material, one.color].join(),
    title: one.name ?? one.material ?? t('filament.not_said'),
    about: one.name ? one.material : described(one.color),
    share: `${(100 * one.grams) / most}%`,
    spool: { color: one.color, left: null, full: null },
  }));
});
const materials = computed(() => {
  const most = props.use.materials[0]?.grams || 1;
  return props.use.materials.map((one) => ({
    ...one,
    title: one.material ?? t('filament.not_said'),
    share: `${(100 * one.grams) / most}%`,
  }));
});
</script>

<template>
  <UiEmpty v-if="!use.first" :title="t('filament.nothing_yet')" :text="t('filament.nothing_yet_text')" />
  <UiEmpty v-else-if="!use.prints" :title="t('filament.nothing_then')" :text="t('filament.nothing_then_text')" />
  <div v-else class="statistics">
    <UseFigures class="figures" :figures="figures" />
    <section>
      <div class="head">
        <h2>{{ t(period === 'all' ? 'filament.by_year' : 'filament.by_month') }}</h2>
        <ul class="legend">
          <li>{{ t('filament.good') }}</li>
          <li class="lost">{{ t('filament.lost_part') }}</li>
        </ul>
      </div>
      <UseColumns :steps="use.steps" :yearly="period === 'all'" />
    </section>
    <div class="ranks">
      <section>
        <h2>{{ t('filament.by_filament') }}</h2>
        <ul class="rank filaments">
          <li v-for="one in filaments" :key="one.key">
            <SpoolPicture :spool="one.spool" />
            <span class="title">
              <strong>{{ one.title }}</strong>
              <span v-if="one.about" class="muted">{{ one.about }}</span>
            </span>
            <span class="track" aria-hidden="true"><span class="own" :style="{ width: one.share, background: drawnColor(one.color) }" /></span>
            <strong class="weight">{{ weight(one.grams) }}</strong>
            <span class="danger">{{ one.lost ? t('filament.lost_of', { weight: weight(one.lost) }) : '' }}</span>
          </li>
        </ul>
        <UiButton v-if="folded" @click="unfolded = true">{{ t('filament.show_all', { n: use.filaments.length }) }}</UiButton>
      </section>
      <section>
        <h2>{{ t('filament.by_material') }}</h2>
        <ul class="rank materials">
          <li v-for="one in materials" :key="one.title">
            <strong class="title">{{ one.title }}</strong>
            <span class="track" aria-hidden="true"><span :style="{ width: one.share }" /></span>
            <strong class="weight">{{ weight(one.grams) }}</strong>
          </li>
        </ul>
      </section>
    </div>
    <p class="muted">
      {{ t('filament.only_written') }}
      <template v-if="use.silent">{{ t('filament.silent', use.silent) }}</template>
    </p>
  </div>
</template>

<style scoped>
.statistics {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-8);
}

.figures {
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
  margin-bottom: var(--space-4);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--space-4);
  font-size: var(--text-sm);
}

.legend li {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.legend li::before {
  width: 0.625rem;
  height: 0.625rem;
  border-radius: 2px;
  background: var(--text);
  content: '';
}

.legend .lost::before {
  background: repeating-linear-gradient(135deg, var(--danger) 0 2px, color-mix(in srgb, var(--danger) 40%, transparent) 2px 5px);
}

.ranks,
.ranks section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-4);
}

.ranks {
  gap: var(--space-8) var(--space-12);
}

.ranks section > button {
  justify-self: start;
}

/* One grid for all the lines: the bars start together, however long a name is. */
.rank {
  display: grid;
  column-gap: var(--space-3);
  border-top: 1px solid var(--line);
}

.rank li {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: center;
  border-bottom: 1px solid var(--line);
}

.filaments {
  grid-template-columns: 3.5rem fit-content(13rem) minmax(0, 1fr) auto auto;
}

.materials {
  grid-template-columns: fit-content(9rem) minmax(0, 1fr) auto;
}

.filaments li {
  padding-block: var(--space-2);
}

.materials li {
  padding-block: var(--space-3);
}

.title {
  display: grid;
  overflow-wrap: anywhere;
}

strong {
  font-weight: var(--weight-strong);
}

.track > span {
  display: block;
  /* A little is not nothing. */
  min-width: 2px;
  height: 0.625rem;
  border-radius: 0 4px 4px 0;
  background: var(--text);
}

/* White filament on a pale page, black filament on a dark one: the outline tells them apart. */
.track > .own {
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--text) 35%, transparent);
}

.weight,
.danger {
  text-align: right;
  white-space: nowrap;
}

.danger {
  color: var(--danger);
  font-size: var(--text-sm);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

@media (width >= 64rem) {
  .ranks {
    grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);
  }
}

@media (width < 40rem) {
  /* The bar goes under the name, over the whole width. */
  .filaments {
    grid-template-columns: 3.5rem minmax(0, 1fr) auto;
  }

  .filaments .title {
    grid-column: 2;
  }

  .filaments .weight {
    grid-row: 1;
    grid-column: 3;
  }

  .filaments .track,
  .filaments .danger {
    grid-column: 2 / -1;
    text-align: left;
  }

  .filaments .track {
    margin-top: var(--space-2);
  }
}
</style>
