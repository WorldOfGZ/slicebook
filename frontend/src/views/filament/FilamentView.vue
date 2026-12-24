<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type Spool, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiClose from '@/components/UiClose.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSegments from '@/components/UiSegments.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { useScreen } from '@/screen';
import { byColor, byPlace, byWeight, havePlaces, shortNames } from '@/spools';
import { useSession } from '@/stores/session';

import FilamentStatistics from './FilamentStatistics.vue';
import SpoolCard from './SpoolCard.vue';
import SpoolDialog from './SpoolDialog.vue';
import SpoolShelf from './SpoolShelf.vue';
import SpoolWatch from './SpoolWatch.vue';
import { useFilamentUse } from './use';

/**
 * The spools at hand, on their shelves, and beside them what the prints used. Without an integration
 * that knows the spools, what the prints used is all there is.
 */
const props = withDefaults(defineProps<{ view?: 'spools' | 'statistics' }>(), { view: 'spools' });
const { t } = useI18n();
const { weight } = useMeasures();
const { months } = useDates();
const router = useRouter();
const session = useSession();
const { busy, error, run } = useAction();

const on = computed(() => session.spools);
const spools = ref<Spool[]>();
async function load(): Promise<void> {
  if (!on.value) return;
  await run(async () => {
    spools.value = await unwrap(api.GET('/api/v1/spools'));
  });
}

/** For those who write their prints down, or could: it is where they learn what it is for. */
const counts = computed(() => session.journal !== 'off');
const views = computed(() => (['spools', 'statistics'] as const).map((value) => ({ value, label: t(`filament.${value}`) })));
const shown = computed({
  get: () => (!counts.value ? 'spools' : on.value ? props.view : 'statistics'),
  set: (value) => void router.push(value === 'spools' ? '/filament' : '/filament/statistics'),
});
watch(shown, (now) => now === 'spools' && !spools.value && load(), { immediate: true });

const { answer, busy: counting, error: uncounted, load: count, period, periods } = useFilamentUse(() => shown.value === 'statistics');
const periodOptions = computed(() =>
  periods.value.map((value) => ({ value, label: Number(value) ? value : t(`filament.period_${value}`) })),
);
/** What the numbers are about. */
const counted = computed(() => {
  const { period: of, use } = answer.value ?? {};
  const [from, to] = [use?.steps[0]?.start, use?.steps.at(-1)?.start];
  if (!use?.prints || !from || !to) return undefined;
  const when = of === 'all' ? months(use.first ?? from, new Date().toISOString()) : months(from, to);
  return [when, t('prints.count', use.prints)].join(', ');
});

const ORDERS = ['place', 'color', 'left'] as const;
type Order = (typeof ORDERS)[number];
/** Not everyone says where spools are: they then come by colour. */
const placed = computed(() => havePlaces(spools.value ?? []));
const picked = ref<Order>();
const order = computed<Order>({
  get: () => picked.value ?? (placed.value ? 'place' : 'color'),
  set: (value) => (picked.value = value),
});
const orders = computed(() =>
  ORDERS.filter((value) => value !== 'place' || placed.value).map((value) => ({ value, label: t(`filament.by_${value}`) })),
);

const shelves = computed(() => {
  const all = spools.value ?? [];
  if (order.value === 'place') return byPlace(all);
  return [{ place: undefined, spools: order.value === 'color' ? byColor(all) : byWeight(all) }];
});

/** A shelf with one spool is still a shelf. */
const most = computed(() => Math.max(4, ...shelves.value.map((one) => one.spools.length)));

const short = computed(() => shortNames(spools.value ?? []));
const materials = computed(() => [...new Set((spools.value ?? []).map(({ material }) => material).filter(Boolean))]);
const totalOf = (all: readonly Spool[]) =>
  t('filament.total', { n: all.length, weight: weight(all.reduce((sum, { left }) => sum + (left ?? 0), 0)) }, all.length);
/** What they all have in common is said once, here. */
const summary = computed(() =>
  [
    totalOf(spools.value ?? []),
    materials.value.length === 1 && materials.value[0],
    short.value.common.length === 1 && short.value.common[0],
  ]
    .filter(Boolean)
    .join(', '),
);
const about = (spool: Spool) =>
  [materials.value.length > 1 && spool.material, order.value !== 'place' && spool.location].filter((one) => !!one) as string[];

/** On a wide screen the card stands next to the shelves. */
const beside = useScreen('(width >= 112rem)');

/** Nothing is chosen for people: what runs out is said in words until they click. */
const chosen = ref<Spool>();
const visible = ref(false);
const boards = useTemplateRef<HTMLElement>('boards');
const focusChosen = () => boards.value?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus({ preventScroll: true });
function show(spool: Spool): void {
  // A second click puts the card away.
  chosen.value = beside.value && chosen.value?.id === spool.id ? undefined : spool;
  visible.value = !beside.value;
}
/** What was clicked goes away with the list: the keyboard goes on from the shelf. */
async function showFromList(spool: Spool): Promise<void> {
  show(spool);
  await nextTick();
  focusChosen();
}
function close(): void {
  focusChosen();
  chosen.value = undefined;
}
</script>

<template>
  <header>
    <div>
      <h1>{{ t('nav.filament') }}</h1>
      <p v-if="shown === 'statistics' && counted" class="muted about">{{ counted }}</p>
      <p v-if="shown === 'spools' && spools?.length" class="muted">{{ summary }}</p>
    </div>
    <div class="choices">
      <template v-if="shown === 'statistics'">
        <UiSelect v-if="periods.length > 1" v-model="period" :label="t('filament.period')" :options="periodOptions" bare />
      </template>
      <UiSelect v-else-if="spools?.length" v-model="order" :label="t('filament.order')" :options="orders" bare />
      <UiSegments v-if="counts && on" v-model="shown" :label="t('filament.view')" :options="views" />
    </div>
  </header>

  <UiEmpty v-if="!on && !counts" :title="t('filament.off')" :text="t(session.isAdmin ? 'filament.off_admin' : 'filament.off_text')">
    <RouterLink v-if="session.isAdmin" to="/settings/integrations">{{ t('integrations.title') }}</RouterLink>
  </UiEmpty>
  <template v-if="shown === 'statistics'">
    <UiNotice v-if="uncounted" kind="danger">
      {{ t(`errors.${uncounted}`) }}
      <UiButton :busy="counting" @click="count">{{ t('common.retry') }}</UiButton>
    </UiNotice>
    <FilamentStatistics v-if="answer" v-bind="answer" />
  </template>
  <template v-else>
    <UiNotice v-if="error" kind="danger">
      {{ t(`errors.${error}`) }}
      <UiButton :busy="busy" @click="load">{{ t('common.retry') }}</UiButton>
    </UiNotice>
    <UiEmpty v-if="spools?.length === 0" :title="t('filament.none')" :text="t('filament.elsewhere')" />

    <div v-if="spools?.length" class="room">
      <div ref="boards" class="shelves" :class="{ named: order === 'place' }">
        <section v-for="(shelf, index) in shelves" :key="shelf.place ?? index" :aria-label="shelf.place ?? t(order === 'place' ? 'filament.nowhere' : 'nav.filament')">
          <div v-if="order === 'place'" class="place">
            <h2>{{ shelf.place ?? t('filament.nowhere') }}</h2>
            <span class="muted">{{ totalOf(shelf.spools) }}</span>
          </div>
          <SpoolShelf
            :spools="shelf.spools"
            :names="short.names"
            :most="most"
            :about="about"
            :current="beside ? (chosen?.id ?? null) : undefined"
            @open="show"
          />
        </section>
      </div>
      <aside v-if="beside" :aria-label="t(chosen ? 'filament.card' : 'filament.watch')">
        <template v-if="chosen">
          <div class="head">
            <h2 aria-live="polite">{{ chosen.name }}</h2>
            <UiClose @click="close" />
          </div>
          <SpoolCard :spool="chosen" :spools="spools" />
        </template>
        <SpoolWatch v-else :spools="spools" :names="short.names" @open="showFromList" />
      </aside>
    </div>
    <SpoolDialog v-if="!beside && chosen && spools" v-model:open="visible" :spool="chosen" :spools="spools" />
  </template>
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  justify-content: space-between;
  gap: var(--space-4);
}

header .muted {
  margin-top: var(--space-2);
}

/* A sentence, whatever the language writes first. */
.about::first-letter {
  text-transform: uppercase;
}

.choices {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.shelves {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

.place {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 var(--space-3);
  margin-bottom: var(--space-3);
}

.head {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-4);
}

.place .muted {
  font-size: var(--text-sm);
}

@media (width >= 64rem) {
  .named section {
    display: grid;
    grid-template-columns: 8rem minmax(0, 1fr);
    gap: var(--space-4);
  }

  /* On the level of the first board */
  .place {
    display: grid;
    align-content: end;
    height: 8.75rem;
    margin: 0;
  }
}

@media (width >= 112rem) {
  .room {
    display: grid;
    grid-template-columns: minmax(0, 1fr) clamp(22rem, 22vw, 30rem);
    align-items: start;
    gap: var(--space-12);
  }

  aside {
    position: sticky;
    top: var(--space-6);
    display: grid;
    gap: var(--space-4);
    max-height: calc(100dvh - 2 * var(--space-6));
    padding: var(--space-6);
    overflow-y: auto;
    border-radius: var(--radius-md);
    background: var(--surface-raised);
    --surface-control: var(--surface-page);
  }
}
</style>
