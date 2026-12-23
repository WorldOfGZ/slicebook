<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Cost, type Printer, type PrinterSettings, type PrinterSetup, unwrap } from '@/api/client';
import SettingFields from '@/components/SettingFields.vue';
import SumBox from '@/components/SumBox.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiFieldGroups from '@/components/UiFieldGroups.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useMeasures } from '@/i18n/format';
import { numbers, saved, type Sent, textOf, toSend, type Typed } from '@/settings';
import { useSession } from '@/stores/session';
import { useTrial } from '@/trial';

/**
 * The printers: those that Slicebook reads, and never sends anything to, and what each one costs.
 * For its prices, a printer needs no link: those that files name are there by themselves.
 */
const { t, locale } = useI18n();
const { hours, money, price, rate } = useMeasures();
const session = useSession();
const loading = useAction();
const { busy, error, run } = useAction();

const setup = ref<PrinterSetup>();
const load = () =>
  loading.run(async () => {
    setup.value = await unwrap(api.GET('/api/v1/printers/setup'));
    if (setup.value.printers.some(({ kind }) => kind)) now.value = await unwrap(api.GET('/api/v1/printers'));
  });
/** What each one does, and where to see it: nothing else shows that a printer at rest was found. */
const now = ref<Printer[]>([]);
function doing({ id }: PrinterSettings): string | undefined {
  const activity = now.value.find((one) => one.id === id)?.activity;
  if (!activity || activity === 'away') return undefined;
  return t(activity === 'idle' ? 'printers.rests' : 'printers.busy_now');
}
void load();

interface Row {
  id: string;
  name: string;
  files: number;
  costs: PrinterSettings['costs'];
  /** Not there yet for one that only files name. */
  printer?: PrinterSettings;
}
const rows = computed<Row[]>(() => {
  const { printers = [], named = [], costs = null } = setup.value ?? {};
  return [
    ...printers.map((printer) => ({ ...printer, printer })),
    ...named.map((one) => ({ ...one, id: `named ${one.name}`, costs })),
  ];
});
const hourly = ({ total, currency }: Cost) => money(total, currency);

/** The window: for a printer, for one that files name, or for a new one. */
const open = ref(false);
const edited = ref<PrinterSettings>();
const found = ref<string>();
const kindId = ref('');
const name = ref('');
const inFiles = ref('');
const values = ref<Typed>({});
const prices = ref<Typed>({});
/** Saved, but it does not answer: the window stays, with the reason. */
const tried = ref(false);

/** Without costs, a printer that nothing reads would be there for nothing. */
const priced = computed(() => !!setup.value?.costs);
const kind = computed(() => setup.value?.kinds.find(({ id }) => id === kindId.value));
const kinds = computed(() => [
  ...(priced.value ? [{ value: '', label: t('printers.not_linked') }] : []),
  ...(setup.value?.kinds ?? []).map(({ id, texts }) => ({ value: id, label: textOf(texts, locale.value, 'name') })),
]);
const fields = computed(() => (edited.value?.kind ? edited.value.fields : (kind.value?.fields ?? [])));
const priceFields = computed(() => (edited.value ?? setup.value)?.costs?.fields ?? []);
const groups = computed(() =>
  priced.value
    ? [
        { name: 'link', title: t('printers.link') },
        { name: 'costs', title: t('printers.costs'), double: true },
      ]
    : [{ name: 'link' }],
);

/** The names that it may have in files: those of no other printer. */
const names = computed(() => {
  const others = setup.value?.named.map((one) => one.name) ?? [];
  const known = [...new Set([edited.value?.slicer_name, ...others])].filter((one) => !!one);
  return known.map((one) => ({ value: one as string, label: one as string }));
});
/** Someone may have added it already, and called it otherwise. */
const maybeKnown = computed(() => !!found.value && !edited.value && setup.value?.printers.some(({ files }) => !files));

function edit(row?: Row): void {
  const { printer } = row ?? {};
  open.value = true;
  edited.value = printer;
  found.value = row && !printer ? row.name : undefined;
  kindId.value = row ? (printer?.kind ?? '') : (setup.value?.kinds[0]?.id ?? '');
  name.value = row?.name ?? '';
  // Kept with it, so that it still finds its files once someone calls it otherwise.
  inFiles.value = printer ? (printer.slicer_name ?? '') : (found.value ?? '');
  values.value = saved(fields.value);
  prices.value = saved(priceFields.value);
  hour.value = (row ?? setup.value)?.costs?.hour;
  tried.value = false;
  error.value = undefined;
}
watch(kindId, () => (values.value = { ...saved(fields.value), ...values.value }));

/** What an hour costs with the prices that are being typed. */
const { answer: hour, ...trial } = useTrial(() =>
  unwrap(api.POST('/api/v1/printers/hour', { body: { costs: numbers(priceFields.value, prices.value) } })),
);
watch([open, prices], ([shown], [before]) => {
  trial.stop();
  // What it starts with is known.
  if (shown && before) trial.start();
});

const about = computed(() => {
  if (!hour.value) return undefined;
  const { currency } = hour.value;
  const its: Record<string, number | undefined> = hour.value.basis;
  const typed = Object.values(prices.value).some((one) => one.trim());
  const usual = t(typed ? 'printers.usual_wear' : 'printers.usual');
  return [
    its.machine_cost && its.machine_hours
      ? t('printers.wear_own', { cost: price(its.machine_cost, currency), hours: hours(its.machine_hours) })
      : (its.machine_price || !typed) && usual,
    its.power && its.electricity_price && t('printers.power', { power: its.power, price: rate(its.electricity_price, currency) }),
  ].filter(Boolean).join(', ');
});
const sums = computed(() => {
  if (!hour.value) return [];
  const { currency, parts, total } = hour.value;
  const its: Record<string, number | undefined> = parts;
  return [
    ...(its.machine ? [{ name: t('printers.wear'), amount: money(its.machine, currency) }] : []),
    ...(its.electricity ? [{ name: t('cost.electricity'), amount: money(its.electricity, currency) }] : []),
    { name: t('printers.one_hour'), amount: money(total, currency) },
  ];
});
/** Its power was typed, and would count for nothing without a word. */
const noElectricity = computed(() => !!hour.value?.basis.power && !hour.value.basis.electricity_price);

/** Its settings, and its prices. What is not given stays as it is. */
async function send(settings: Sent, others: { slicer_name?: string; costs?: Record<string, number | null> } = {}): Promise<void> {
  tried.value = false;
  await run(async () => {
    const known = edited.value;
    const body = {
      name: name.value,
      settings,
      ...(kindId.value && !known?.kind && { kind: kindId.value }),
      costs: {},
      ...others,
    };
    edited.value = await unwrap(
      known
        ? api.PUT('/api/v1/printers/{printer_id}', { params: { path: { printer_id: known.id } }, body })
        : api.POST('/api/v1/printers', { body }),
    );
    tried.value = !!edited.value.problem;
    open.value = tried.value;
  });
  // The home page shows printers as soon as there is one.
  await Promise.all([load(), session.load()]);
}
const save = () =>
  send(
    toSend(fields.value, values.value),
    priced.value ? { slicer_name: inFiles.value, costs: numbers(priceFields.value, prices.value) } : {},
  );

/** Nothing brings its prices back: the trash is for projects. */
const removing = ref(false);
const removal = useAction();
function askToRemove(): void {
  removal.error.value = undefined;
  removing.value = true;
}
async function remove(): Promise<void> {
  const printer = edited.value;
  if (!printer) return;
  const done = await removal.run(() =>
    unwrap(api.DELETE('/api/v1/printers/{printer_id}', { params: { path: { printer_id: printer.id } } })),
  );
  if (!done) return;
  removing.value = open.value = false;
  await Promise.all([load(), session.load()]);
}
</script>

<template>
  <UiSection :title="t('printers.title')" :text="[t('printers.text'), priced && t('printers.text_costs')].filter(Boolean).join(' ')">
    <template v-if="setup" #action>
      <UiButton variant="primary" @click="edit()">{{ t('printers.add') }}</UiButton>
    </template>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <UiRows v-if="setup" :rows="rows" :empty="t('printers.empty')">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <UiStatus v-if="row.printer?.problem" kind="warning">{{ t(`integrations.problem_${row.printer.problem}`) }}</UiStatus>
        <template v-else-if="row.printer?.looked">
          <UiStatus kind="success">{{ t('integrations.works') }}</UiStatus>
          <span v-if="doing(row.printer)">{{ doing(row.printer) }}</span>
        </template>
        <span v-if="!row.printer?.kind || row.files" class="muted">
          {{ [!row.printer?.kind && t('printers.not_linked_line'), row.files && t('printers.files', row.files)].filter(Boolean).join(' ') }}
        </span>
        <template v-if="row.costs?.hour">
          <I18nT v-if="row.costs.own" keypath="printers.hour" tag="span" scope="global">
            <template #price><strong>{{ hourly(row.costs.hour) }}</strong></template>
          </I18nT>
          <span v-else-if="row.costs.hour.total" class="muted">{{ t('printers.usual_hour', { price: hourly(row.costs.hour) }) }}</span>
        </template>
      </template>
      <template #actions="{ row }">
        <UiButton
          :aria-label="t('common.action_on', { action: t('integrations.settings'), subject: row.name })"
          @click="edit(row)"
        >
          {{ t('integrations.settings') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiDialog
    v-model:open="open"
    :title="edited?.name ?? found ?? t('printers.add')"
    :text="kind ? textOf(kind.texts, locale, 'help') : t('printers.not_linked_text')"
    :wide="priced"
  >
    <UiForm :submit="t(edited || found ? 'common.save' : 'printers.add')" :busy="busy" :error="error" @submit="save">
      <UiNotice v-if="maybeKnown">{{ t('printers.other_name', { name: found }) }}</UiNotice>
      <UiFieldGroups :groups="groups">
        <template #link>
          <UiField v-model="name" :label="t('printers.name')" :hint="t('printers.name_hint')" maxlength="100" required autocomplete="off" />
          <UiSelect
            v-if="priced && names.length"
            v-model="inFiles"
            :label="t('printers.in_files')"
            :hint="t('printers.in_files_hint')"
            :options="[{ value: '', label: t('printers.in_files_same') }, ...names]"
          />
          <UiSelect v-if="!edited?.kind && kinds.length > 1" v-model="kindId" :label="t('printers.kind')" :options="kinds" />
          <SettingFields
            v-if="kind"
            v-model="values"
            :fields="fields"
            :texts="kind.texts"
            :busy="busy"
            @forget="send({ [$event]: '' })"
          />
        </template>
        <template #costs>
          <SettingFields v-model="prices" :fields="priceFields" :texts="setup?.cost_texts ?? {}" />
          <SumBox v-if="hour" :about="about" :lines="sums" total>
            <p v-if="noElectricity">{{ t('printers.no_electricity') }}</p>
          </SumBox>
        </template>
      </UiFieldGroups>
      <UiNotice v-if="tried && edited?.problem" kind="warning">
        {{ t('integrations.saved_but', { problem: t(`integrations.problem_${edited.problem}`) }) }}
      </UiNotice>
      <template v-if="edited" #actions>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('printers.remove') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('printers.remove_title', { name: edited?.name })"
    :text="[t('printers.remove_text'), priced && edited?.files && t('printers.remove_named')].filter(Boolean).join(' ')"
    :action="t('printers.remove')"
    :busy="removal.busy.value"
    :error="removal.error.value"
    @confirm="remove"
  />
</template>
