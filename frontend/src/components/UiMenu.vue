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
  /** In small, at the end of the line. */
  note?: string;
  danger?: boolean;
  /** Something else than the ones before: a line comes first. */
  apart?: boolean;
  act: () => void;
}

/**
 * What is not done often, behind three dots. The label says what it is about. With `main`, it is
 * the end of the main action, and holds the other ways to do it.
 */
defineProps<{ label: string; items: MenuItem[]; main?: boolean }>();
</script>

<template>
  <DropdownMenuRoot :modal="false">
    <DropdownMenuTrigger class="trigger" :class="{ main }" :aria-label="label">
      <UiIcon :name="main ? 'down' : 'more'" />
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent align="end" :side-offset="4" :collision-padding="16">
        <div class="menu">
          <DropdownMenuItem v-for="item in items" :key="item.label" as-child @select="item.act()">
            <button type="button" :class="{ danger: item.danger, apart: item.apart }">
              {{ item.label }}<small v-if="item.note">{{ item.note }}</small>
            </button>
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

.main {
  width: 3.25rem;
  padding-right: var(--space-1);
  border-radius: 0 var(--radius-pill) var(--radius-pill) 0;
  background: var(--action);
  color: var(--on-action);
}

.main:hover,
.main[data-state='open'] {
  background: var(--action-hover);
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
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-6);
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

small {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

/* The line is in the gap above, clear of the button that lights up. */
.apart {
  position: relative;
  margin-top: calc(var(--space-2) + 1px);
}

.apart::before {
  position: absolute;
  inset: calc(var(--space-1) * -1 - 1px) 0 auto;
  border-top: 1px solid var(--line);
  content: '';
}

.danger {
  color: var(--danger);
}
</style>
