<script setup lang="ts">
import {
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui';

import UiIcon from './UiIcon.vue';

export interface MenuItem {
  label: string;
  danger?: boolean;
  act: () => void;
}

/** What is not done often, behind three dots. The label says what it is about. */
defineProps<{ label: string; items: MenuItem[] }>();
</script>

<template>
  <DropdownMenuRoot :modal="false">
    <DropdownMenuTrigger class="trigger" :aria-label="label">
      <UiIcon name="more" />
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent align="end" :side-offset="4" :collision-padding="16">
        <div class="menu">
          <DropdownMenuItem v-for="item in items" :key="item.label" as-child @select="item.act()">
            <button type="button" :class="{ danger: item.danger }">{{ item.label }}</button>
          </DropdownMenuItem>
        </div>
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<style scoped>
.trigger {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  font-size: var(--text-lg);
  cursor: pointer;
}

.trigger .icon {
  stroke-width: 2.4;
}

.trigger:hover {
  background: var(--surface-hover);
}

.menu {
  display: grid;
  min-width: 13rem;
  padding: var(--space-1);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.menu button {
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: calc(var(--radius-sm) - var(--space-1));
  background: none;
  text-align: left;
  cursor: pointer;
}

.menu button[data-highlighted] {
  background: var(--surface-hover);
  outline: none;
}

.danger {
  color: var(--danger);
}
</style>
