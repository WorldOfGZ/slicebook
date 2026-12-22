<script setup lang="ts">
import { watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { SLICERS } from '@/slicers';
import { usePreferences } from '@/stores/preferences';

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

watch(open, (now) => {
  if (now && !preferences.slicers.length && props.proposed) preferences.setSlicer(props.proposed, true);
});
</script>

<template>
  <UiDialog v-model:open="open" :title="t('slicers.title')" :text="t('slicers.text')">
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
</style>
