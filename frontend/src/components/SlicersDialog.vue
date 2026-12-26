<script setup lang="ts">
import { ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { SLICERS } from '@/slicers';
import { usePreferences } from '@/stores/preferences';

import SlicerSetup from './SlicerSetup.vue';
import UiButton from './UiButton.vue';
import UiDialog from './UiDialog.vue';
import UiSwitch from './UiSwitch.vue';

/** Which slicers this computer has: a browser cannot tell. What follows the choice goes inside. */
const open = defineModel<boolean>('open', { required: true });
const props = defineProps<{
  /** The one that wrote the file at hand, for who has not chosen any yet. */
  proposed?: string;
}>();
const { t } = useI18n();
const preferences = usePreferences();
/** The other way round has a window of its own, which takes the place of this one. */
const sending = ref(false);

watch(open, (now) => {
  sending.value = false;
  if (now && !preferences.slicers.length && props.proposed) preferences.setSlicer(props.proposed, true);
});
</script>

<template>
  <UiDialog :open="open && !sending" :title="t('slicers.title')" :text="t('slicers.text')" @update:open="open = false">
    <ul>
      <li v-for="{ id, name, opens, asks } in SLICERS" :key="id">
        <span>
          <strong>{{ name }}</strong>
          <span v-if="!opens.test('a.stl')" class="muted">{{ t('slicers.only_3mf') }}</span>
          <span v-if="asks" class="muted">{{ t('slicers.asks') }}</span>
        </span>
        <UiSwitch
          :model-value="preferences.slicers.includes(id)"
          :label="t(preferences.slicers.includes(id) ? 'slicers.installed' : 'slicers.absent')"
          :subject="name"
          @update:model-value="preferences.setSlicer(id, $event)"
        />
      </li>
    </ul>
    <p class="muted">{{ t('slicers.others') }}</p>
    <div class="actions"><slot /></div>
    <section>
      <h3>{{ t('from_slicer.title') }}</h3>
      <p>{{ t('from_slicer.text') }}</p>
      <div><UiButton @click="sending = true">{{ t('from_slicer.set_up') }}</UiButton></div>
    </section>
  </UiDialog>
  <!-- People go back and forth between it and their slicer: a click next to it does not close it. -->
  <UiDialog :open="open && sending" :title="t('from_slicer.title')" kept @update:open="open = false">
    <SlicerSetup />
  </UiDialog>
</template>

<style scoped>
ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  min-height: var(--touch);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li > span {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.actions:empty {
  display: none;
}

section {
  display: grid;
  gap: var(--space-2);
  padding-top: var(--space-4);
  border-top: 1px solid var(--line);
}
</style>
