<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import { deedOf, RESERVED } from '@/licenses';

/** Who designed a model, its licence and its page, in one line. Nothing when nobody wrote them. */
const props = defineProps<{ of: { designer: string; license: string; origin: string } }>();
const { t } = useI18n();
/** Out of the links: the line reads as a sentence, and only the names are underlined. */
const COMMA = ', ';

const parts = computed(() => {
  const { designer, license, origin } = props.of;
  const said = [
    designer && { text: t('credit.by', { name: designer }) },
    license && { text: license === RESERVED ? t('credit.reserved') : license, href: deedOf(license) },
    origin && { text: t('credit.page'), href: origin },
  ].filter((part) => !!part);
  return said.map((part, index) =>
    index ? part : { ...part, text: part.text.charAt(0).toUpperCase() + part.text.slice(1) },
  );
});
</script>

<template>
  <p v-if="parts.length" class="credit">
    <template v-for="(part, index) in parts" :key="index">
      <template v-if="index">{{ COMMA }}</template>
      <a v-if="part.href" :href="part.href" target="_blank" rel="noopener noreferrer">{{ part.text }}</a>
      <template v-else>{{ part.text }}</template>
    </template>
  </p>
</template>

<style scoped>
.credit {
  color: var(--text-muted);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}
</style>
