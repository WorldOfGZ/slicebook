<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Spool, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSegments from '@/components/UiSegments.vue';
import { useMeasures } from '@/i18n/format';
import { byColor, byPlace, byWeight, havePlaces, shortNames } from '@/spools';
import { useSession } from '@/stores/session';

import SpoolCard from './SpoolCard.vue';
import SpoolDialog from './SpoolDialog.vue';
import SpoolShelf from './SpoolShelf.vue';
import SpoolWatch from './SpoolWatch.vue';

/** The spools at hand, on their shelves. Only there when an integration knows them. */
const { t } = useI18n();
const { weight } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();

const on = computed(() => session.features.includes('filament_source'));
const spools = ref<Spool[]>();
async function load(): Promise<void> {
  if (!on.value) return;
  await run(async () => {
    spools.value = await unwrap(api.GET('/api/v1/spools'));
  });
}
void load();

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
const room = window.matchMedia('(width >= 112rem)');
const beside = ref(room.matches);
const measure = () => (beside.value = room.matches);
room.addEventListener('change', measure);
onBeforeUnmount(() => room.removeEventListener('change', measure));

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
      <p v-if="spools?.length" class="muted">{{ summary }}</p>
    </div>
    <UiSegments v-if="spools?.length" v-model="order" :label="t('filament.order')" :options="orders" />
  </header>

  <UiEmpty v-if="!on" :title="t('filament.off')" :text="t(session.isAdmin ? 'filament.off_admin' : 'filament.off_text')">
    <RouterLink v-if="session.isAdmin" to="/settings/integrations">{{ t('integrations.title') }}</RouterLink>
  </UiEmpty>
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
          <button type="button" class="close" :aria-label="t('common.close')" @click="close"><UiIcon name="close" /></button>
        </div>
        <SpoolCard :spool="chosen" :spools="spools" />
      </template>
      <SpoolWatch v-else :spools="spools" :names="short.names" @open="showFromList" />
    </aside>
  </div>
  <SpoolDialog v-if="!beside && chosen && spools" v-model:open="visible" :spool="chosen" :spools="spools" />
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

.close {
  display: grid;
  flex: none;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  margin: calc(var(--space-3) * -1);
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  cursor: pointer;
}

.close:hover {
  background: var(--surface-hover);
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
