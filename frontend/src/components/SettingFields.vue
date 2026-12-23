<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Integration, SettingField } from '@/api/client';
import { useMeasures } from '@/i18n/format';
import { type Texts, textOf, type Typed } from '@/settings';

import UiButton from './UiButton.vue';
import UiField from './UiField.vue';

/**
 * The settings of an integration, or of a printer. The texts come with them. Those that are in
 * groups stand side by side, under the title of each group: the window has to be a wide one.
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

const TYPES = { secret: 'password', url: 'url', text: 'text', number: 'text' } as const;
const KEYBOARDS = { secret: undefined, url: 'url', text: undefined, number: 'decimal' } as const;

const groups = computed(() =>
  [...new Set(props.fields.map(({ group }) => group))].map((name) => ({
    name,
    title: name ? textOf(props.texts, locale.value, `group_${name}`) : undefined,
    fields: props.fields.filter(({ group }) => group === name),
  })),
);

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
  <div class="fields" :class="{ grouped: groups[0]?.name }">
    <div v-for="group in groups" :key="group.name ?? ''" class="group" :role="group.title && 'group'" :aria-label="group.title">
      <h3 v-if="group.title">{{ group.title }}</h3>
      <template v-for="field in group.fields" :key="field.name">
        <UiField
          :model-value="values[field.name] ?? ''"
          :label="textOf(texts, locale, field.name)"
          :hint="textOf(texts, locale, `${field.name}_hint`)"
          :type="TYPES[field.kind]"
          :inputmode="KEYBOARDS[field.kind]"
          :pattern="field.kind === 'number' ? '[0-9]*[.,]?[0-9]*' : undefined"
          :placeholder="field.kind === 'secret' && field.known ? t('integrations.kept') : undefined"
          :required="field.required"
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
        <UiButton v-if="field.kind === 'secret' && field.known" class="forget" :busy="busy" @click="emit('forget', field.name)">
          {{ t('integrations.forget') }}
        </UiButton>
      </template>
      <div v-if="group === groups.at(-1) && $slots.default" class="end"><slot /></div>
    </div>
  </div>
</template>

<style scoped>
.fields,
.group {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

.grouped {
  row-gap: var(--space-6);
}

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

/* Side by side, fields share their lines: labels, then what is typed, then hints. A label that
   needs two lines, or a longer hint, moves its neighbours as well, and never makes stairs. */
@media (width >= 40rem) {
  .grouped .group {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: var(--space-4);
  }

  .grouped h3,
  .grouped .end {
    grid-column: 1 / -1;
  }

  .grouped .field {
    grid-row: span 3;
    grid-template-rows: subgrid;
  }

  .grouped .field :deep(.label) {
    align-self: end;
  }
}

/* With room for three, the first group takes two columns and the other one the last. They share
   the same lines too. */
@media (width >= 60rem) {
  .grouped {
    /* Dense: the second group starts at the top again. */
    grid-auto-flow: row dense;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: var(--space-4) var(--space-6);
  }

  .grouped .group {
    display: contents;
  }

  .grouped h3 {
    grid-row: 1;
  }

  .grouped .group:first-child h3 {
    grid-column: 1 / span 2;
  }

  .grouped .group:first-child .field:nth-child(even) {
    grid-column: 1;
  }

  .grouped .group:first-child .field:nth-child(odd) {
    grid-column: 2;
  }

  .grouped .group:last-child > * {
    grid-column: 3;
  }

  .grouped .end {
    grid-row: span 6;
  }
}
</style>
