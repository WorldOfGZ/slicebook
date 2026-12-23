<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Cost, type Integration, type Material, type RecentFile, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import MaterialPrices from '@/components/MaterialPrices.vue';
import SettingFields from '@/components/SettingFields.vue';
import SumBox from '@/components/SumBox.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiFieldGroups from '@/components/UiFieldGroups.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useMeasures } from '@/i18n/format';
import { materials, saved, textOf, toSend, type Typed } from '@/settings';
import { useSession } from '@/stores/session';
import { useTrial } from '@/trial';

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
  void look(one);
}

const typed = ({ fields }: Integration) => ({
  ...toSend(fields, values.value),
  ...materials(fields, values.value),
});

/** The materials that people use, for the settings that want a price for each. Read again each time. */
const used = ref<Material[]>();
async function look(one: Integration): Promise<void> {
  used.value = undefined;
  if (!one.fields.some(({ kind }) => kind === 'materials')) return;
  try {
    const found = await unwrap(api.GET('/api/v1/materials'));
    if (edited.value?.id === one.id) used.value = found;
  } catch {
    // The other settings are worth being changed without them.
  }
}
/** With those that have a price, and that no file uses any more. */
function materialsOf(prices: object): Material[] {
  const known = used.value ?? [];
  const others = Object.keys(prices).filter((name) => !known.some((one) => one.name === name));
  const unused = { files: 0, spools: 0, unpriced: 0, lowest: null, highest: null, zero: [] };
  return [...known, ...others.map((name) => ({ ...unused, name }))];
}
/** Whoever knows the spools, to say where their prices come from. */
const manager = computed(() => {
  const found = list.value.find((one) => one.enabled && one.capabilities.includes('filament_source'));
  return found && text(found, 'name');
});

/** The first group is the long one, with two columns. Those of the materials come last. */
const groups = computed(() => {
  const one = edited.value;
  if (!one) return [];
  const plain = one.fields.filter(({ kind }) => kind !== 'materials');
  const names = [...new Set(plain.map(({ group }) => group))];
  return [
    ...names.map((name, index) => ({
      name: name ?? '',
      title: name ? text(one, `group_${name}`) : undefined,
      double: index === 0,
      whole: false,
      last: index === names.length - 1,
      fields: plain.filter(({ group }) => group === name),
      materials: [] as Material[],
    })),
    ...one.fields
      .filter(({ kind }) => kind === 'materials' && used.value)
      .map(({ name, value }) => ({
        name,
        title: text(one, name),
        double: false,
        whole: true,
        last: false,
        fields: [],
        materials: materialsOf(value as object),
      }))
      .filter((group) => group.materials.length),
  ];
});

/** What the prices that are being typed make of a file: a margin means little without it. */
const { answer: example, ...trial } = useTrial<RecentFile | null>(async () => {
  const one = edited.value;
  if (!one) return null;
  return unwrap(
    api.POST('/api/v1/integrations/{integration}/example', {
      params: { path: { integration: one.id } },
      body: { settings: typed(one) },
    }),
  );
});
watch([edited, values], ([one], [before]) => {
  trial.stop();
  if (one?.id !== before?.id) example.value = undefined;
  if (one?.capabilities.includes('cost_provider')) trial.start();
});
/** Its printer is named when it has a rate of its own: the usual one, typed here, changes nothing. */
const measured = ({ basis, printer }: Cost) =>
  [
    basis.grams && grams(basis.grams),
    basis.seconds && duration(basis.seconds),
    printer && t('cost.rate_of', { printer }),
  ].filter(Boolean).join(', ');
const sums = ({ total, currency, sale }: Cost) => [
  { name: t('cost.total'), amount: money(total, currency) },
  ...(sale ? [{ name: t('cost.price'), amount: money(sale.price, currency) }] : []),
];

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
    const answer = await update(one, one.enabled || starting.value, typed(one));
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
      <UiFieldGroups :groups="groups">
        <template v-for="group in groups" :key="group.name" #[group.name]>
          <MaterialPrices
            v-if="group.whole"
            v-model="values"
            :setting="group.name"
            :materials="group.materials"
            :source="manager"
            :currency="example?.cost?.currency"
          />
          <SettingFields
            v-model="values"
            :fields="group.fields"
            :texts="edited.texts"
            :suggestions="edited.suggestions"
            :busy="saving.busy.value"
            @forget="forget(edited, $event)"
          />
          <SumBox
            v-if="example?.cost && group.last"
            :about="t('integrations.example', { file: example.name, list: measured(example.cost) })"
            :lines="sums(example.cost)"
          />
        </template>
      </UiFieldGroups>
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
</style>
