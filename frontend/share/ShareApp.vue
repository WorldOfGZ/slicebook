<script setup lang="ts">
import { useI18n } from 'vue-i18n';

const { t } = useI18n();
document.title = `${t('share.missing_title')} - Slicebook`;
</script>

<template>
  <main class="notice">
    <h1>{{ t('share.missing_title') }}</h1>
    <p>{{ t('share.missing_text') }}</p>
  </main>
</template>

<style scoped>
.notice {
  display: grid;
  align-content: center;
  gap: var(--space-3);
  max-width: 34rem;
  min-height: 100dvh;
  margin-inline: auto;
  padding: var(--space-6) var(--space-4);
}

.notice p {
  color: var(--text-muted);
}
</style>
