<script setup lang="ts">
import { computed, inject } from 'vue';
import { useI18n } from 'vue-i18n';

import { localeName } from '@/i18n';
import { localesKey } from '@/i18n/locales';
import { type Theme, THEMES, usePreferences } from '@/stores/preferences';

import HelpTip from './HelpTip.vue';
import UiSelect from './UiSelect.vue';

const { t, locale } = useI18n();
const preferences = usePreferences();
const locales = inject(localesKey);

const languages = computed(
  () => locales?.available.map((code) => ({ value: code, label: localeName(code) })) ?? [],
);
const themes = computed(() =>
  THEMES.map((value) => ({ value, label: t(`preferences.theme_${value}`) })),
);

const language = computed({
  get: () => locale.value,
  set: (code: string) => {
    preferences.setLocale(code);
    void locales?.setLocale(code);
  },
});
const theme = computed({
  get: () => preferences.theme,
  set: (value: Theme) => preferences.setTheme(value),
});
</script>

<template>
  <div class="preferences">
    <UiSelect v-model="language" :label="t('preferences.language')" :options="languages" />
    <UiSelect v-model="theme" :label="t('preferences.theme')" :options="themes">
      <template #help><HelpTip topic="theme" :subject="t('preferences.theme')" /></template>
    </UiSelect>
  </div>
</template>

<style scoped>
.preferences {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}
</style>
