<script setup lang="ts">
import { useI18n } from 'vue-i18n';

/** Tags of a project. Each one leads to those that share it. */
defineProps<{ tags: string[] }>();
const { t } = useI18n();
</script>

<template>
  <ul :aria-label="t('project.tags')">
    <li v-for="tag in tags" :key="tag">
      <RouterLink :to="{ path: '/projects', query: { tag } }">{{ tag }}</RouterLink>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

a {
  display: flex;
  align-items: center;
  min-height: 2rem;
  padding: 0 var(--space-3);
  border-radius: var(--radius-pill);
  background: var(--surface-raised);
  font-size: var(--text-sm);
  text-decoration: none;
}

a:hover {
  background: var(--surface-hover);
}
</style>
