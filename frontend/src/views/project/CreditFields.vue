<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type CreditProposal, type Project, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiSelect from '@/components/UiSelect.vue';
import { LICENSES, RESERVED } from '@/licenses';

/** Who designed the model, its licence and its page. Files propose, and fill in nothing. */
const OTHER = 'other';

const props = defineProps<{ project?: Project }>();
const designer = defineModel<string>('designer', { required: true });
const license = defineModel<string>('license', { required: true });
const origin = defineModel<string>('origin', { required: true });
const { t } = useI18n();

const listed = (one: string) => !one || one === RESERVED || LICENSES.some((known) => known === one);
/** Whether another name is being typed: it is empty at first, as when there is none. */
const typed = ref(!listed(license.value));
const choice = computed({
  get: () => (typed.value ? OTHER : license.value),
  set: (value) => {
    typed.value = value === OTHER;
    license.value = typed.value ? '' : value;
  },
});
const choices = computed(() => [
  { value: '', label: t('credit.unknown') },
  ...LICENSES.map((value) => ({ value: value as string, label: value })),
  { value: RESERVED, label: t('credit.reserved_long') },
  { value: OTHER, label: t('credit.other') },
]);

const open = ref(!!(designer.value || license.value || origin.value));
const proposals = ref<CreditProposal[]>([]);
/** Those that would change something. */
const useful = computed(() =>
  proposals.value.filter(
    (one) =>
      (one.designer && one.designer !== designer.value) ||
      (one.license && one.license !== license.value),
  ),
);

async function ask({ id }: Project): Promise<void> {
  try {
    const request = api.GET('/api/v1/projects/{project_id}/credits', {
      params: { path: { project_id: id } },
    });
    proposals.value = await unwrap(request);
    if (proposals.value.length) open.value = true;
  } catch {
    // It can still be typed.
  }
}
if (props.project?.files.some(({ name }) => name.toLowerCase().endsWith('.3mf'))) {
  void ask(props.project);
}

function take(one: CreditProposal): void {
  if (one.designer) designer.value = one.designer;
  if (!one.license) return;
  license.value = one.license;
  typed.value = !listed(one.license);
}

const said = (one: CreditProposal) =>
  t('credit.says', { file: one.file, credit: [one.designer, one.license].filter(Boolean).join(', ') });
</script>

<template>
  <details :open="open">
    <summary>{{ t('credit.title') }}</summary>
    <div class="fields">
      <p class="muted">{{ t('credit.text') }}</p>
      <ul v-if="useful.length">
        <li v-for="one in useful" :key="one.file">
          <span>{{ said(one) }}</span>
          <UiButton :aria-label="t('common.action_on', { action: t('credit.use'), subject: said(one) })" @click="take(one)">
            {{ t('credit.use') }}
          </UiButton>
        </li>
      </ul>
      <UiField v-model="designer" :label="t('credit.designer')" maxlength="120" autocomplete="off" />
      <UiSelect v-model="choice" :label="t('credit.license')" :options="choices" />
      <UiField v-if="typed" v-model="license" :label="t('credit.license_name')" maxlength="80" autocomplete="off" />
      <UiField
        v-model="origin"
        :label="t('credit.origin')"
        :hint="t('credit.origin_hint')"
        type="url"
        pattern="https?://.+"
        maxlength="2000"
        autocomplete="off"
      />
    </div>
  </details>
</template>

<style scoped>
summary {
  padding-block: var(--space-2);
  font-weight: var(--weight-strong);
  cursor: pointer;
}

.fields {
  display: grid;
  gap: var(--space-4);
  padding-top: var(--space-2);
}

ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2) var(--space-4);
}

li span {
  flex: 1 1 12rem;
  overflow-wrap: anywhere;
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
