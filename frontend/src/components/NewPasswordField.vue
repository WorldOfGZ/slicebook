<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { LEVELS, loadEstimate, MIN_LENGTH } from '@/strength';

import UiField from './UiField.vue';

/** Choose a password, and see how strong it is. Advice only: the length is the one rule. */
const props = defineProps<{ label: string; username: string }>();
const password = defineModel<string>({ required: true });
const { t, locale } = useI18n();

const estimate = shallowRef<Awaited<ReturnType<typeof loadEstimate>>>();
watch(
  password,
  async () => {
    // Without the estimator the form still works, only without advice.
    estimate.value = await loadEstimate(locale.value).catch(() => undefined);
  },
  { once: true },
);

const level = computed(() =>
  password.value.length < MIN_LENGTH
    ? undefined
    : estimate.value?.(password.value, [props.username, 'slicebook']),
);
const filled = computed(() => (level.value ? LEVELS.indexOf(level.value) + 1 : 0));
const verdict = computed(() => {
  if (level.value) return t(`account.strength.${level.value}`);
  const short = password.value && password.value.length < MIN_LENGTH;
  return short ? t('account.strength.short') : '';
});
</script>

<template>
  <UiField
    v-model="password"
    :label="label"
    :hint="t('account.password_hint', { min: MIN_LENGTH })"
    type="password"
    autocomplete="new-password"
    :minlength="MIN_LENGTH"
    maxlength="256"
    required
  >
    <template #below>
      <div class="strength" :class="level">
        <span v-for="(name, index) in LEVELS" :key="name" class="bar" :class="{ filled: index < filled }" />
        <p role="status">
          <template v-if="verdict">
            <span class="visually-hidden">{{ t('account.strength.label') }}</span>
            {{ verdict }}
          </template>
        </p>
      </div>
    </template>
  </UiField>
</template>

<style scoped>
.strength {
  display: grid;
  /* The verdict keeps its place, so that the bars do not move while typing. */
  grid-template-columns: repeat(3, 1fr) minmax(5rem, auto);
  align-items: center;
  gap: var(--space-1);
  color: var(--text-muted);
}

.weak {
  color: var(--danger);
}

.medium {
  color: var(--warning);
}

.strong {
  color: var(--success);
}

.bar {
  height: var(--space-1);
  border-radius: var(--radius-pill);
  background: var(--line);
}

.bar.filled {
  background: currentcolor;
}

p {
  min-height: 1lh;
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
  text-align: end;
}
</style>
