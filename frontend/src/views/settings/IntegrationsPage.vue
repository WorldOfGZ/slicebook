<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Cost, type Integration, type RecentFile, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import SettingFields from '@/components/SettingFields.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useMeasures } from '@/i18n/format';
import { saved, textOf, toSend, type Typed } from '@/settings';
import { useSession } from '@/stores/session';

/** What Slicebook can work with. Each integration brings its own texts and its own form. */
const { t, locale } = useI18n();
const { duration, grams, money } = useMeasures();
const session = useSession();
const loading = useAction();
const switching = useAction();
const saving = useAction();

const list = ref<Integration[]>([]);
void loading.run(async () => {
  list.value = await unwrap(api.GET('/api/v1/integrations'));
  await Promise.all([count(), price()]);
});

/** How many spools were found, to see at once that they are the right ones, and what they are for. */
const spools = ref<number>();
const knowsSpools = (one: Integration) =>
  one.enabled && !one.state?.problem && one.capabilities.includes('filament_source');
async function count(): Promise<void> {
  spools.value = undefined;
  if (session.journal === 'off' || !list.value.some(knowsSpools)) return;
  try {
    spools.value = (await unwrap(api.GET('/api/v1/spools'))).length;
  } catch {
    // Its state says why, the next time it is asked.
  }
}

/** Where costs are seen, with one of them as an example: nothing else says it. */
const priced = ref<RecentFile | null>();
const knowsCosts = (one: Integration) => one.enabled && one.capabilities.includes('cost_provider');
async function price(): Promise<void> {
  priced.value = undefined;
  if (!list.value.some(knowsCosts)) return;
  try {
    const found = await unwrap(api.GET('/api/v1/recent-files', { params: { query: { role: 'sliced', limit: 50 } } }));
    priced.value = found.find(({ cost }) => cost) ?? null;
  } catch {
    // The integration works all the same.
  }
}

const costOf = ({ total, currency, sale }: Cost) =>
  sale
    ? t('cost.short_sale', { price: money(total, currency), sale: money(sale.price, currency) })
    : t('cost.short', { price: money(total, currency) });

const text = (one: Integration, key: string) => textOf(one.texts, locale.value, key);

/** Send what changes, then learn how it went. Others see the difference at once. */
async function update(one: Integration, enabled: boolean, settings = {}): Promise<Integration> {
  const answer = await unwrap(
    api.PUT('/api/v1/integrations/{integration}', {
      params: { path: { integration: one.id } },
      body: { enabled, settings },
    }),
  );
  put(answer);
  await Promise.all([session.load(), count(), price()]);
  return answer;
}
function put(changed: Integration): void {
  list.value = list.value.map((one) => (one.id === changed.id ? changed : one));
}

/** The one whose form is open, whether saving switches it on, and what is typed. */
const editing = ref<string>();
const edited = computed(() => list.value.find(({ id }) => id === editing.value));
const starting = ref(false);
const values = ref<Typed>({});
/** Saved, but it does not work: the window stays, with the reason. */
const tried = ref(false);

function edit(one: Integration, start = false): void {
  editing.value = one.id;
  starting.value = start;
  tried.value = false;
  saving.error.value = undefined;
  values.value = saved(one.fields);
}

/** What the prices that are being typed make of a file: a margin means little without it. */
const example = ref<RecentFile | null>();
const PAUSE = 300;
let typing = 0;
/** The last question. The answer to another one comes too late to be shown. */
let asked = 0;
watch([edited, values], ([one], [before]) => {
  clearTimeout(typing);
  asked += 1;
  if (one?.id !== before?.id) example.value = undefined;
  if (one?.capabilities.includes('cost_provider')) typing = window.setTimeout(() => void work(one, asked), PAUSE);
});
onBeforeUnmount(() => clearTimeout(typing));

async function work(one: Integration, question: number): Promise<void> {
  let found: RecentFile | null | undefined;
  try {
    found = await unwrap(
      api.POST('/api/v1/integrations/{integration}/example', {
        params: { path: { integration: one.id } },
        body: { settings: toSend(one.fields, values.value) },
      }),
    );
  } catch {
    // Not typed to the end yet: saving says what is wrong.
  }
  if (question === asked) example.value = found;
}
const measured = ({ basis }: Cost) =>
  [basis.seconds && duration(basis.seconds), basis.grams && grams(basis.grams)].filter(Boolean).join(', ');

async function flip(one: Integration, on: boolean): Promise<void> {
  // Something has to be typed first.
  if (on && one.fields.some(({ required, known }) => required && !known)) edit(one, true);
  else await switching.run(() => update(one, on));
}

async function save(): Promise<void> {
  const one = edited.value;
  if (!one) return;
  tried.value = false;
  await saving.run(async () => {
    const answer = await update(one, one.enabled || starting.value, toSend(one.fields, values.value));
    tried.value = !!answer.state?.problem;
    starting.value = false;
    if (!tried.value) editing.value = undefined;
  });
}

const forget = (one: Integration, name: string) =>
  saving.run(() => update(one, one.enabled, { [name]: '' }));

const again = (one: Integration) =>
  switching.run(async () => {
    put(
      await unwrap(
        api.POST('/api/v1/integrations/{integration}/check', {
          params: { path: { integration: one.id } },
        }),
      ),
    );
    await count();
  });
</script>

<template>
  <UiSection :title="t('integrations.title')" :text="t('integrations.text')" rows>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <UiSetting
      v-for="one in list"
      :key="one.id"
      :name="text(one, 'name')"
      :action="t('integrations.settings')"
      @act="edit(one)"
    >
      <template #help><HelpTip :text="text(one, 'help')" :subject="text(one, 'name')" /></template>
      <span class="summary">{{ text(one, 'summary') }}</span>
      <template v-if="one.enabled">
        <UiStatus v-if="one.state?.problem" kind="warning">
          {{ t(`integrations.problem_${one.state.problem}`) }}
        </UiStatus>
        <UiStatus v-else-if="one.outgoing && one.state" kind="success">{{ t('integrations.works') }}</UiStatus>
        <span v-if="spools !== undefined && knowsSpools(one)" class="summary">{{ t('integrations.spools', spools) }}</span>
        <template v-if="priced !== undefined && knowsCosts(one)">
          <span class="summary">{{ t('integrations.costs') }}</span>
          <RouterLink v-if="priced?.cost" class="summary" :to="{ path: `/projects/${priced.project_id}`, query: { file: priced.file_id } }">
            {{ t('integrations.costs_example', { file: priced.name, cost: costOf(priced.cost) }) }}
          </RouterLink>
          <span v-else class="summary">{{ t('integrations.costs_none') }}</span>
        </template>
      </template>
      <template #actions>
        <UiButton v-if="one.enabled && one.state?.problem" :busy="switching.busy.value" @click="again(one)">
          {{ t('common.retry') }}
        </UiButton>
        <UiSwitch
          :model-value="one.enabled"
          :label="t(one.enabled ? 'integrations.on' : 'integrations.off')"
          :subject="text(one, 'name')"
          :disabled="switching.busy.value"
          @update:model-value="flip(one, $event)"
        />
      </template>
    </UiSetting>
    <UiNotice v-if="switching.error.value" kind="danger">{{ t(`errors.${switching.error.value}`) }}</UiNotice>
  </UiSection>

  <UiDialog
    :open="!!edited"
    :title="edited ? text(edited, 'name') : ''"
    :text="edited && text(edited, 'help')"
    :wide="edited?.fields.some(({ group }) => group)"
    @update:open="editing = undefined"
  >
    <UiForm
      v-if="edited"
      :submit="t(starting ? 'integrations.save_and_start' : 'common.save')"
      :busy="saving.busy.value"
      :error="saving.error.value"
      @submit="save"
    >
      <SettingFields
        v-model="values"
        :fields="edited.fields"
        :texts="edited.texts"
        :suggestions="edited.suggestions"
        :busy="saving.busy.value"
        @forget="forget(edited, $event)"
      >
        <div v-if="example?.cost" class="example">
          <p class="summary">{{ t('integrations.example', { file: example.name, list: measured(example.cost) }) }}</p>
          <dl>
            <div>
              <dt>{{ t('cost.total') }}</dt>
              <dd>{{ money(example.cost.total, example.cost.currency) }}</dd>
            </div>
            <div v-if="example.cost.sale">
              <dt>{{ t('cost.price') }}</dt>
              <dd>{{ money(example.cost.sale.price, example.cost.currency) }}</dd>
            </div>
          </dl>
        </div>
      </SettingFields>
      <UiNotice v-if="tried && edited.state?.problem" kind="warning">
        {{ t('integrations.saved_but', { problem: t(`integrations.problem_${edited.state.problem}`) }) }}
      </UiNotice>
    </UiForm>
  </UiDialog>
</template>

<style scoped>
.summary {
  display: block;
}

.example,
.example dl {
  display: grid;
  gap: var(--space-1);
  margin: 0;
}

.example {
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-page);
}

.example .summary {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.example dl > div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
}

dd {
  margin: 0;
  font-weight: var(--weight-strong);
}
</style>
