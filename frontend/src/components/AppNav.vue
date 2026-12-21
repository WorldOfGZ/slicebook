<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiIcon from './UiIcon.vue';

/** Main navigation: at the top of a computer screen, under the thumb on a phone. */
const { t } = useI18n();
const PAGES = [
  { to: '/', name: 'home', icon: 'home' },
  { to: '/settings', name: 'settings', icon: 'settings' },
] as const;
</script>

<template>
  <header>
    <RouterLink to="/" class="wordmark">slicebook</RouterLink>
    <nav :aria-label="t('nav.main')">
      <RouterLink v-for="page in PAGES" :key="page.to" :to="page.to">
        <UiIcon :name="page.icon" />{{ t(`nav.${page.name}`) }}
      </RouterLink>
    </nav>
  </header>
</template>

<style scoped>
header {
  display: flex;
  align-items: center;
  gap: var(--space-8);
  padding: var(--space-3) var(--gutter) 0;
}

a {
  text-decoration: none;
}

nav {
  position: fixed;
  z-index: 1;
  inset: auto 0 0;
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  padding-bottom: env(safe-area-inset-bottom);
  background: var(--surface-raised);
}

nav a {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 2px;
  min-height: 3.75rem;
  font-size: var(--text-xs);
}

nav .icon {
  font-size: 1.5rem;
}

nav a.router-link-active {
  font-weight: 700;
}

nav a.router-link-active .icon {
  fill: var(--action);
}

:global(#app:has(> header > nav) > main) {
  padding-bottom: 6rem;
}

@media (width >= 64rem) {
  nav {
    position: static;
    display: flex;
    gap: var(--space-6);
    background: none;
  }

  nav a {
    min-height: var(--touch);
    font-size: var(--text-md);
  }

  nav a.router-link-active {
    font-weight: var(--weight-title);
  }

  nav .icon {
    display: none;
  }
}
</style>
