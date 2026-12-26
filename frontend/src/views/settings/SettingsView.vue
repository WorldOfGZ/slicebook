<script setup lang="ts">
import { computed, onMounted, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';

import UpdateLabel from '@/components/UpdateLabel.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const session = useSession();
const pages = computed(() => [
  { to: '/settings', name: 'account' },
  { to: '/settings/shares', name: 'shares' },
  { to: '/settings/tokens', name: 'tokens' },
  ...(session.isAdmin
    ? [
        { to: '/settings/people', name: 'people' },
        { to: '/settings/printers', name: 'printers' },
        { to: '/settings/integrations', name: 'integrations' },
        { to: '/settings/import', name: 'import' },
        { to: '/settings/backup', name: 'backup' },
        { to: '/settings/server', name: 'server' },
        { to: '/settings/activity', name: 'activity' },
        { to: '/settings/logs', name: 'logs' },
      ]
    : []),
  { to: '/settings/about', name: 'about' },
]);

/** On a phone the list is wider than the screen: keep the current page in sight. */
const route = useRoute();
const menu = useTemplateRef<HTMLElement>('menu');
function showCurrent(): void {
  const link = menu.value?.querySelector('[aria-current="page"]');
  link?.scrollIntoView({ block: 'nearest', inline: 'center' });
}
onMounted(showCurrent);
watch(() => route.path, showCurrent, { flush: 'post' });
</script>

<template>
  <header>
    <h1>{{ t('nav.settings') }}</h1>
    <!-- At the top of every page on a computer -->
    <UpdateLabel class="update" />
  </header>
  <div class="settings">
    <nav ref="menu" :aria-label="t('nav.settings')">
      <RouterLink v-for="page in pages" :key="page.to" :to="page.to">
        {{ t(`settings.${page.name}`) }}
      </RouterLink>
    </nav>
    <div class="sections"><RouterView /></div>
  </div>
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.settings,
.sections {
  display: grid;
  gap: var(--space-6);
  min-width: 0;
}

/* On a phone the list scrolls sideways rather than taking the first screen. */
nav {
  display: flex;
  gap: var(--space-2);
  margin-inline: calc(var(--gutter) * -1);
  padding-inline: var(--gutter);
  overflow-x: auto;
}

nav a {
  flex: none;
  display: flex;
  align-items: center;
  min-height: var(--touch);
  padding-inline: var(--space-4);
  border-radius: var(--radius-pill);
  text-decoration: none;
}

nav a:hover {
  background: var(--surface-hover);
}

nav a.router-link-exact-active {
  background: var(--action);
  color: var(--on-action);
  font-weight: var(--weight-strong);
}

.sections {
  align-content: start;
  gap: var(--space-10);
}

@media (width >= 64rem) {
  .update {
    display: none;
  }

  .settings {
    grid-template-columns: 13rem minmax(0, 44rem);
    gap: var(--space-12);
  }

  nav {
    flex-direction: column;
    gap: var(--space-1);
    margin-inline: calc(var(--space-4) * -1) 0;
    padding: 0;
    overflow: visible;
  }
}

@media (width >= 112rem) {
  .settings {
    grid-template-columns: 13rem minmax(0, 1fr);
  }
}
</style>
