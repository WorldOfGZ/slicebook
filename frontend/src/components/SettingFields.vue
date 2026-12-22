<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { SettingField } from '@/api/client';
import { type Texts, textOf, type Typed } from '@/settings';

import UiButton from './UiButton.vue';
import UiField from './UiField.vue';

/** The settings of an integration, or of a printer. The texts come with them. */
defineProps<{ fields: SettingField[]; texts: Texts; busy?: boolean }>();
const values = defineModel<Typed>({ required: true });
const emit = defineEmits<{ forget: [name: string] }>();
const { t, locale } = useI18n();

const TYPES = { secret: 'password', url: 'url', text: 'text', number: 'text' } as const;
const KEYBOARDS = { secret: undefined, url: 'url', text: undefined, number: 'decimal' } as const;
</script>

<template>
  <template v-for="{ name, kind, required, known } in fields" :key="name">
    <UiField
      :model-value="values[name] ?? ''"
      :label="textOf(texts, locale, name)"
      :hint="textOf(texts, locale, `${name}_hint`)"
      :type="TYPES[kind]"
      :inputmode="KEYBOARDS[kind]"
      :pattern="kind === 'number' ? '[0-9]*[.,]?[0-9]*' : undefined"
      :placeholder="kind === 'secret' && known ? t('integrations.kept') : undefined"
      :required="required"
      :autocomplete="kind === 'secret' ? 'new-password' : 'off'"
      spellcheck="false"
      maxlength="300"
      @update:model-value="values = { ...values, [name]: $event }"
    />
    <UiButton v-if="kind === 'secret' && known" class="forget" :busy="busy" @click="emit('forget', name)">
      {{ t('integrations.forget') }}
    </UiButton>
  </template>
</template>

<style scoped>
.forget {
  justify-self: start;
}
</style>
