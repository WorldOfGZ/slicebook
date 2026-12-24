<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import { useSession } from '@/stores/session';
import { useNews } from '@/updates';

import SearchBox from './SearchBox.vue';
import UiButton from './UiButton.vue';
import UiIcon from './UiIcon.vue';
import UpdateLabel from './UpdateLabel.vue';

/**
 * Main navigation: at the top of a computer screen, under the thumb on a phone. Search and signing
 * out stay at the top, the latter out of reach of a hurried thumb.
 */
const { t } = useI18n();
const session = useSession();
const news = useNews();
const pages = computed(() => [
  { to: '/', name: 'home', icon: 'home' as const },
  { to: '/projects', name: 'projects', icon: 'projects' as const },
  // Only when an integration knows the spools, and for those who may use them.
  ...(session.features.includes('filament_source') && session.account?.role !== 'viewer'
    ? [{ to: '/filament', name: 'filament', icon: 'filament' as const }]
    : []),
  // Only for those who write prints down.
  ...(session.journal === 'used'
    ? [{ to: '/prints', name: 'prints', icon: 'prints' as const }]
    : []),
  { to: '/settings', name: 'settings', icon: 'settings' as const },
]);
</script>

<template>
  <header>
    <RouterLink to="/" class="wordmark">slicebook</RouterLink>
    <nav :aria-label="t('nav.main')">
      <RouterLink v-for="page in pages" :key="page.to" :to="page.to">
        <UiIcon :name="page.icon" />{{ t(`nav.${page.name}`) }}
        <!-- Leads to the label, which is there on a small screen -->
        <span v-if="news && page.name === 'settings'" class="dot">
          <span class="visually-hidden">{{ t(`updates.${news.kind}`, { version: news.version }) }}</span>
        </span>
      </RouterLink>
    </nav>
    <UpdateLabel class="update" />
    <SearchBox />
    <UiButton variant="quiet" class="leave" @click="session.signOut">
      {{ t('account.sign_out') }}
    </UiButton>
  </header>
</template>

<style scoped>
header {
  position: relative;
  /* The results of a search come over the page. */
  z-index: 2;
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-3) var(--gutter) 0;
}

a {
  text-decoration: none;
}

/* The text, not the button around it, lines up with the edge of the page. */
.leave {
  flex: none;
  margin-right: calc(var(--space-3) * -1);
  padding-inline: var(--space-3);
}

nav {
  position: fixed;
  z-index: 1;
  inset: auto 0 0;
  display: grid;
  grid-auto-columns: minmax(0, 1fr);
  grid-auto-flow: column;
  padding-bottom: env(safe-area-inset-bottom);
  /* The versions of a file have the same grey, and pass right above. */
  border-top: 1px solid var(--line);
  background: var(--surface-raised);
}

nav a {
  position: relative;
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

.dot {
  position: absolute;
  top: var(--space-2);
  left: calc(50% + var(--space-3));
  width: var(--space-2);
  height: var(--space-2);
  border-radius: 50%;
  background: var(--text);
}

.update {
  display: none;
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
  header {
    gap: var(--space-8);
  }

  nav {
    position: static;
    display: flex;
    gap: var(--space-6);
    border: 0;
    background: none;
  }

  nav a {
    min-height: var(--touch);
    font-size: var(--text-md);
  }

  nav a.router-link-active {
    font-weight: var(--weight-title);
  }

  nav .icon,
  .dot {
    display: none;
  }

  .update {
    display: block;
  }
}

/* The label of a new version takes the room that the search field has on the smallest computers. */
@media (64rem <= width < 80rem) {
  header:has(> .update button),
  header:has(> .update button) nav {
    gap: var(--space-4);
  }
}
</style>
