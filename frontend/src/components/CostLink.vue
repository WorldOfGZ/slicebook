<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Cost } from '@/api/client';

import CostDialog from './CostDialog.vue';

/** An amount, or a few words next to it, that opens what it is made of. */
const props = defineProps<{
  cost: Cost;
  text: string;
  subject: string;
  /** Of a print that was made. What to sell is for its file to say: a failed print has no price. */
  spent?: boolean;
}>();
const { t } = useI18n();

const open = ref(false);
/** A list may hold hundreds of them: a window only exists once someone wants it. */
const wanted = ref(false);
const shown = computed(() => (props.spent ? { ...props.cost, sale: null } : props.cost));
/** What came with an import may say no more than its total. */
const explained = computed(() => Object.keys(props.cost.parts).length > 0);

function show(): void {
  open.value = wanted.value = true;
}
</script>

<template>
  <button
    v-if="explained"
    type="button"
    aria-haspopup="dialog"
    :aria-label="t('common.action_on', { action: text, subject })"
    @click="show"
  >
    {{ text }}
  </button>
  <template v-else>{{ text }}</template>
  <CostDialog v-if="wanted" v-model:open="open" :cost="shown" :file="subject" />
</template>

<style scoped>
/* It stands in a line of text. A finger gets a little more, and the line stays where it is. */
button {
  margin-block: calc(-1 * var(--space-1));
  padding: var(--space-1) 0;
  border: 0;
  background: none;
  color: var(--text);
  font: inherit;
  text-align: inherit;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
</style>
