<script setup lang="ts">
import PreferencesBar from '@/components/PreferencesBar.vue';
</script>

<template>
  <main>
    <RouterView />
  </main>
  <footer>
    <PreferencesBar />
  </footer>
</template>

<style>
#app {
  display: grid;
  grid-template-rows: 1fr auto;
  min-height: 100dvh;
}

#app > main,
#app > footer {
  padding: var(--space-6) max(var(--space-4), env(safe-area-inset-left));
}

#app > footer {
  border-top: 1px solid var(--line);
}
</style>
