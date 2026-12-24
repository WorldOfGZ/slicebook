<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import type { Project } from '@/api/client';
import SlicersDialog from '@/components/SlicersDialog.vue';
import UiButton from '@/components/UiButton.vue';
import UiMenu, { type MenuItem } from '@/components/UiMenu.vue';
import { useSizes } from '@/i18n/format';
import { fitting, openIn, type Slicer, writerOf } from '@/slicers';
import { usePreferences } from '@/stores/preferences';

import { downloadVersion } from './download';
import type { Chosen } from './files';

/** Opens what is shown in a slicer of this computer. The other ways are in the menu. */
const props = defineProps<{ project: Project; chosen: Chosen }>();
const { t } = useI18n();
const size = useSizes();
const preferences = usePreferences();
const { busy, error, run } = useAction();

const slicers = computed(() => fitting(props.chosen, preferences.slicers));
const first = computed(() => slicers.value[0]);

/** Browsers do not say whether something opened: what to do when nothing does stays in sight. */
const sent = ref<Slicer>();
watch(
  () => [props.chosen.file.id, props.chosen.version.number],
  () => (sent.value = error.value = undefined),
);

const choosing = ref(false);
async function start(slicer?: Slicer): Promise<void> {
  if (!slicer) {
    choosing.value = true;
    return;
  }
  choosing.value = false;
  sent.value = undefined;
  if (!(await run(() => openIn(slicer, props.project, props.chosen)))) return;
  sent.value = slicer;
  preferences.preferSlicer(slicer.id);
}

const items = computed<MenuItem[]>(() => [
  ...slicers.value.slice(1).map((one) => ({
    label: t('slicers.open_in', { name: one.name }),
    act: () => void start(one),
  })),
  {
    label: t('common.download'),
    note: size(props.chosen.version.size),
    act: () => {
      sent.value = undefined;
      void run(() => downloadVersion(props.project, props.chosen));
    },
  },
  { label: t('slicers.choose'), apart: true, act: () => (choosing.value = true) },
]);
</script>

<template>
  <div class="opener">
    <div class="split">
      <UiButton variant="primary" :busy="busy" @click="start(first)">
        {{ first ? t('slicers.open_in', { name: first.name }) : t('slicers.open') }}
      </UiButton>
      <UiMenu main :label="t('slicers.more', { name: chosen.file.name })" :items="items" />
    </div>
    <div role="status">
      <p v-if="sent" class="muted">
        {{ t('slicers.sent', { name: sent.name }) }}
        <template v-if="sent.asks">{{ t('slicers.trust') }}</template>
      </p>
    </div>
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    <SlicersDialog v-model:open="choosing" :proposed="writerOf(chosen)?.id">
      <UiButton v-if="first" variant="primary" :busy="busy" @click="start(first)">
        {{ t('slicers.open_in', { name: first.name }) }}
      </UiButton>
    </SlicersDialog>
  </div>
</template>

<style scoped>
.opener {
  display: grid;
  flex: 1 0 100%;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
}

.split {
  display: flex;
  gap: 2px;
}

.split > .button {
  flex: 1;
  border-start-end-radius: 0;
  border-end-end-radius: 0;
}

.muted {
  font-size: var(--text-sm);
}

.error {
  color: var(--danger);
}
</style>
