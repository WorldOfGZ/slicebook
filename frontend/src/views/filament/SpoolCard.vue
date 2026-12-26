<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type PrintInProject, type Spool, unwrap } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import SpoolPicture from '@/components/SpoolPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { barOf } from '@/looks';
import { havePlaces, isLow, shareOf } from '@/spools';
import { useSession } from '@/stores/session';

import { useSpare } from './spare';
import SpoolSettings from './SpoolSettings.vue';
import SpoolUse from './SpoolUse.vue';

/** Everything about a spool. It is moved and corrected where it is managed. */
const props = defineProps<{ spool: Spool; spools: Spool[] }>();
const { t } = useI18n();
const { weight } = useMeasures();
const { day } = useDates();
const session = useSession();

const spareText = useSpare();
const spare = computed(() => spareText(props.spool, props.spools));
const look = computed(() => props.spool.look);
const facts = computed(() =>
  Object.entries({
    material: props.spool.material,
    brand: props.spool.brand,
    // The drawing says it to those who can see it.
    colors: look.value && look.value.colors.length > 0 &&
      t(look.value.side_by_side ? 'filament.side_by_side' : 'filament.in_turn', { n: look.value.colors.length }),
    finish: look.value?.finishes.map((one) => t(`finish.${one}`)).join(', '),
    place: props.spool.location ?? (havePlaces(props.spools) && t('filament.nowhere')),
    used: props.spool.used_at ? day(props.spool.used_at) : t('filament.never'),
    number: props.spool.number,
  }).filter(([, value]) => value),
);

/** For those who follow what things cost: it is corrected there. */
const zero = computed(() => props.spool.zero_price && session.features.includes('cost_provider'));

/** What it was used for, for those who write their prints down. */
const SHOWN = 5;
const prints = ref<PrintInProject[]>([]);
watch(
  () => props.spool.id,
  async (id) => {
    prints.value = [];
    if (session.journal !== 'used') return;
    try {
      const query = { spool: id, limit: SHOWN };
      const found = await unwrap(api.GET('/api/v1/prints', { params: { query } }));
      if (props.spool.id === id) prints.value = found;
    } catch {
      // The rest of the card says enough.
    }
  },
  { immediate: true },
);
</script>

<template>
  <div class="card">
    <SpoolPicture :spool="spool" class="drawing" />
    <div class="weight">
      <span class="left">{{ spool.left === null ? t('filament.unknown') : weight(spool.left) }}</span>
      <span v-if="spool.left !== null && spool.full" class="muted">{{ t('filament.of', { weight: weight(spool.full) }) }}</span>
      <span v-if="spool.left !== null" class="gauge" aria-hidden="true">
        <span :style="{ width: `${shareOf(spool) * 100}%`, background: barOf(spool) }" />
      </span>
      <UiStatus v-if="isLow(spool)" kind="warning">{{ t('filament.low') }}</UiStatus>
      <p v-if="spare">{{ spare }}</p>
    </div>
  </div>
  <dl>
    <div v-for="[name, value] in facts" :key="name">
      <dt>{{ t(`filament.${name}`) }}</dt>
      <dd>{{ value }}</dd>
    </div>
  </dl>
  <UiStatus v-if="zero" kind="warning">
    {{ t('filament.zero', { source: spool.source ?? t('filament.manager') }) }}
  </UiStatus>
  <template v-if="session.journal === 'used'">
    <SpoolSettings :spool="spool" />
    <SpoolUse :spool="spool" />
  </template>
  <template v-if="prints.length">
    <h3>{{ t('filament.prints') }}</h3>
    <PrintList :prints="prints" empty="" />
  </template>
  <!-- The page may be on the home network only: it opens where the browser can reach it. -->
  <UiButton v-if="spool.page && spool.source" class="manage" :href="spool.page" target="_blank" rel="noopener noreferrer">
    {{ t('filament.open', { name: spool.source }) }}
  </UiButton>
  <p v-else class="muted">{{ t('filament.elsewhere') }}</p>
</template>

<style scoped>
.card {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  align-items: center;
  gap: var(--space-4);
}

/* Without the margin that the picture leaves around its shadow */
.drawing {
  margin: calc(var(--space-6) * -1) 0 calc(var(--space-8) * -1) calc(var(--space-4) * -1);
}

.weight {
  display: grid;
  gap: var(--space-1);
}

.left {
  font-size: var(--text-xl);
  font-stretch: var(--stretch-display);
  font-weight: var(--weight-title);
  line-height: 1.1;
}

.gauge {
  height: var(--space-2);
  margin-block: var(--space-1);
  overflow: hidden;
  border-radius: var(--radius-pill);
  background: var(--surface-page);
}

.gauge > span {
  display: block;
  height: 100%;
  border-radius: var(--radius-pill);
}

dl {
  margin: 0;
}

dl > div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

dt {
  color: var(--text-muted);
}

dd {
  margin: 0;
  font-weight: var(--weight-strong);
  text-align: right;
  overflow-wrap: anywhere;
}

.manage {
  justify-self: start;
}

.muted {
  font-size: var(--text-sm);
}
</style>
