<script setup lang="ts">
import { computed, inject } from 'vue';
import { useI18n } from 'vue-i18n';

import { localeName } from '@/i18n';
import { localesKey } from '@/i18n/locales';
import { type Theme, THEMES, usePreferences } from '@/stores/preferences';

import HelpTip from './HelpTip.vue';
import UiSelect from './UiSelect.vue';
import UiSetting from './UiSetting.vue';

/** Rows of the settings, or compact for the header of the pages seen before signing in. */
const props = defineProps<{ compact?: boolean }>();

const { t, locale } = useI18n();
const preferences = usePreferences();
const locales = inject(localesKey);

const languages = computed(
  () => locales?.available.map((code) => ({ value: code, label: localeName(code) })) ?? [],
);
const themes = computed(() =>
  THEMES.map((value) => ({
    value,
    label: t(
      props.compact && value === 'system' ? 'preferences.theme_auto' : `preferences.theme_${value}`,
    ),
  })),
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
  <div v-if="compact" class="preferences">
    <UiSelect v-model="language" :label="t('preferences.language')" :options="languages" icon="language" />
    <UiSelect v-model="theme" :label="t('preferences.theme')" :options="themes" icon="theme" />
  </div>
  <template v-else>
    <UiSetting :name="t('preferences.language')">
      {{ t('preferences.text') }}
      <template #actions>
        <UiSelect v-model="language" :label="t('preferences.language')" :options="languages" bare />
      </template>
    </UiSetting>
    <UiSetting :name="t('preferences.theme')">
      <template #help><HelpTip topic="theme" :subject="t('preferences.theme')" /></template>
      {{ t('preferences.text') }}
      <template #actions>
        <UiSelect v-model="theme" :label="t('preferences.theme')" :options="themes" bare />
      </template>
    </UiSetting>
  </template>
</template>

<style scoped>
.preferences {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-4);
}
</style>
