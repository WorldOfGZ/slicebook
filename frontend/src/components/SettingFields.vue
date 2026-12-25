<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Integration, SettingField } from '@/api/client';
import { useMeasures } from '@/i18n/format';
import { type Texts, textOf, type Typed } from '@/settings';

import UiButton from './UiButton.vue';
import UiConfirm from './UiConfirm.vue';
import UiField from './UiField.vue';

/**
 * The settings of an integration, or of a printer. The texts come with them. They have no box of
 * their own: the form, or the group (UiFieldGroups), places them among its other fields.
 */
const props = defineProps<{
  fields: SettingField[];
  texts: Texts;
  busy?: boolean;
  suggestions?: Integration['suggestions'];
}>();
const values = defineModel<Typed>({ required: true });
const emit = defineEmits<{ forget: [name: string] }>();
const { t, locale } = useI18n();
const { percent } = useMeasures();

type Kind = SettingField['kind'];
/** The prices of materials have their own fields (MaterialPrices). */
const TYPES: Partial<Record<Kind, string>> = { secret: 'password', url: 'url' };
const KEYBOARDS: Partial<Record<Kind, 'url' | 'decimal'>> = { url: 'url', number: 'decimal' };

/** A password that is saved is never shown: an empty field leaves it as it is. */
const kept = ({ kind, known }: SettingField) => kind === 'secret' && known;

/** The password that is about to be erased. */
const condemned = ref<string>();
function forget(): void {
  if (condemned.value) emit('forget', condemned.value);
  condemned.value = undefined;
}

const type = (name: string, value: string) => (values.value = { ...values.value, [name]: value });

/** What the application knows and proposes. It says so, and types nothing by itself. */
function proposed({ name, suggestion }: SettingField) {
  const found = suggestion && props.suggestions?.[suggestion];
  if (!found) return undefined;
  const text = t(`integrations.suggestion_${suggestion}`, { n: found.count, value: percent(found.value) });
  return { text, value: String(found.value), taken: Number(values.value[name]) === found.value };
}
</script>

<template>
  <template v-for="field in fields" :key="field.name">
    <UiField
      :model-value="values[field.name] ?? ''"
      :label="textOf(texts, locale, field.name)"
      :hint="textOf(texts, locale, `${field.name}_hint`)"
      :type="TYPES[field.kind] ?? 'text'"
      :inputmode="KEYBOARDS[field.kind]"
      :pattern="field.kind === 'number' ? '[0-9]*[.,]?[0-9]*' : undefined"
      :placeholder="kept(field) ? t('integrations.kept') : undefined"
      :required="field.required && !kept(field)"
      :autocomplete="field.kind === 'secret' ? 'new-password' : 'off'"
      spellcheck="false"
      maxlength="300"
      @update:model-value="type(field.name, $event)"
    >
      <template v-if="proposed(field)" #after>
        <p class="proposed">
          {{ proposed(field)?.text }}
          <button v-if="!proposed(field)?.taken" type="button" @click="type(field.name, proposed(field)?.value ?? '')">
            {{ t('integrations.take') }}
          </button>
        </p>
      </template>
    </UiField>
    <UiButton v-if="kept(field) && !field.required" class="forget" :busy="busy" @click="condemned = field.name">
      {{ t('integrations.forget') }}
    </UiButton>
  </template>
  <UiConfirm
    :open="!!condemned"
    :title="t('integrations.forget_title')"
    :text="t('integrations.forget_text')"
    :action="t('integrations.forget')"
    @update:open="condemned = undefined"
    @confirm="forget"
  />
</template>

<style scoped>
.forget {
  justify-self: start;
}

.proposed {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.proposed button {
  padding: 0;
  border: 0;
  background: none;
  color: var(--text);
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
</style>
