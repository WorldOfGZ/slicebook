<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ProjectSize } from '@/api/client';
import SumBox from '@/components/SumBox.vue';
import UiDialog from '@/components/UiDialog.vue';
import { useSizes } from '@/i18n/format';

/** What a project takes on the disks, which opens what it is made of. */
const props = defineProps<{ size: ProjectSize }>();
const { t } = useI18n();
const write = useSizes();

const open = ref(false);
const total = computed(() => write(props.size.total));
const PARTS = ['files', 'documents', 'other_versions', 'photos', 'notes', 'pictures'] as const;
const lines = computed(() => [
  ...PARTS.filter((part) => props.size[part]).map((part) => ({
    name: t(`sizes.${part}`),
    amount: write(props.size[part]),
  })),
  { name: t('sizes.total'), amount: total.value },
]);
</script>

<template>
  <button
    type="button"
    aria-haspopup="dialog"
    :aria-label="t('common.action_on', { action: total, subject: t('sizes.title') })"
    @click="open = true"
  >
    {{ total }}
  </button>
  <UiDialog v-model:open="open" :title="t('sizes.title')" :text="t('sizes.text')">
    <SumBox :lines="lines" total />
  </UiDialog>
</template>

<style scoped>
/* It stands in a title, as an amount in a line of text (CostLink). */
button {
  margin-block: calc(-1 * var(--space-1));
  padding: var(--space-1) 0;
  border: 0;
  background: none;
  color: var(--text);
  font: inherit;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
</style>
