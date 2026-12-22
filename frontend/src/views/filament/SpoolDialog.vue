<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type PrintInProject, type Spool, unwrap } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import SpoolPicture from '@/components/SpoolPicture.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { drawnColor, isLow, shareOf, spareOf } from '@/spools';
import { useSession } from '@/stores/session';

/** Everything about a spool, on a card. It is moved and corrected where it is managed. */
const props = defineProps<{ spool: Spool; spools: Spool[] }>();
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { weight } = useMeasures();
const { day } = useDates();
const session = useSession();

const spare = computed(() => spareOf(props.spool, props.spools));
const facts = computed(() =>
  Object.entries({
    material: props.spool.material,
    brand: props.spool.brand,
    place: props.spool.location ?? t('filament.nowhere'),
    used: props.spool.used_at ? day(props.spool.used_at) : t('filament.never'),
    number: props.spool.id,
  }).filter(([, value]) => value),
);

/** What it was used for, for those who write their prints down. */
const SHOWN = 5;
const prints = ref<PrintInProject[]>([]);
watch(
  () => [open.value, props.spool.id],
  async ([now, id]) => {
    prints.value = [];
    if (!now || session.journal !== 'used') return;
    try {
      const query = { spool: String(id), limit: SHOWN };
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
  <UiDialog v-model:open="open" :title="spool.name">
    <div class="card">
      <SpoolPicture :spool="spool" class="drawing" />
      <div class="weight">
        <span class="left">{{ spool.left === null ? t('filament.unknown') : weight(spool.left) }}</span>
        <span v-if="spool.left !== null && spool.full" class="muted">{{ t('filament.of', { weight: weight(spool.full) }) }}</span>
        <span v-if="spool.left !== null" class="gauge" aria-hidden="true">
          <span :style="{ width: `${shareOf(spool) * 100}%`, background: drawnColor(spool.color) }" />
        </span>
        <UiStatus v-if="isLow(spool)" kind="warning">{{ t('filament.low') }}</UiStatus>
        <p v-if="spare">
          {{ t(spare.location ? 'filament.spare_at' : 'filament.spare', { weight: spare.left === null ? '?' : weight(spare.left), place: spare.location }) }}
        </p>
      </div>
    </div>
    <dl>
      <div v-for="[name, value] in facts" :key="name">
        <dt>{{ t(`filament.${name}`) }}</dt>
        <dd>{{ value }}</dd>
      </div>
    </dl>
    <template v-if="prints.length">
      <h3>{{ t('filament.prints') }}</h3>
      <PrintList :prints="prints" empty="" />
    </template>
    <p class="muted">{{ t('filament.elsewhere') }}</p>
  </UiDialog>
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

.muted {
  font-size: var(--text-sm);
}
</style>
