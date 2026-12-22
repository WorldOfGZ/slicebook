<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Printer, type PrinterSettings, type PrinterSetup, unwrap } from '@/api/client';
import SettingFields from '@/components/SettingFields.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiStatus from '@/components/UiStatus.vue';
import { saved, textOf, toSend, type Typed } from '@/settings';
import { useSession } from '@/stores/session';

/** The printers that Slicebook reads. It never sends them anything. */
const { t, locale } = useI18n();
const session = useSession();
const loading = useAction();
const { busy, error, run } = useAction();

const setup = ref<PrinterSetup>();
const load = () =>
  loading.run(async () => {
    setup.value = await unwrap(api.GET('/api/v1/printers/setup'));
    if (setup.value.printers.length) now.value = await unwrap(api.GET('/api/v1/printers'));
  });
/** What each one does, and where to see it: nothing else shows that a printer at rest was found. */
const now = ref<Printer[]>([]);
function doing({ id }: PrinterSettings): string | undefined {
  const activity = now.value.find((one) => one.id === id)?.activity;
  if (!activity || activity === 'away') return undefined;
  return t(activity === 'idle' ? 'printers.rests' : 'printers.busy_now');
}
void load();

/** The window: for a printer, or for a new one. */
const open = ref(false);
const edited = ref<PrinterSettings>();
const kindId = ref('');
const name = ref('');
const values = ref<Typed>({});
/** Saved, but it does not answer: the window stays, with the reason. */
const tried = ref(false);

const kind = computed(() => setup.value?.kinds.find(({ id }) => id === kindId.value));
const kinds = computed(() =>
  (setup.value?.kinds ?? []).map(({ id, texts }) => ({ value: id, label: textOf(texts, locale.value, 'name') })),
);
const fields = computed(() => edited.value?.fields ?? kind.value?.fields ?? []);

function edit(printer?: PrinterSettings): void {
  open.value = true;
  edited.value = printer;
  kindId.value = printer?.kind ?? setup.value?.kinds[0]?.id ?? '';
  name.value = printer?.name ?? '';
  values.value = saved(fields.value);
  tried.value = false;
  error.value = undefined;
}

async function send(settings: Record<string, string | number>): Promise<void> {
  tried.value = false;
  await run(async () => {
    const body = { name: name.value, settings };
    const known = edited.value;
    edited.value = await unwrap(
      known
        ? api.PUT('/api/v1/printers/{printer_id}', { params: { path: { printer_id: known.id } }, body })
        : api.POST('/api/v1/printers', { body: { ...body, kind: kindId.value } }),
    );
    tried.value = !!edited.value.problem;
    open.value = tried.value;
  });
  // The home page shows printers as soon as there is one.
  await Promise.all([load(), session.load()]);
}

async function remove(): Promise<void> {
  const printer = edited.value;
  if (!printer) return;
  const done = await run(() =>
    unwrap(api.DELETE('/api/v1/printers/{printer_id}', { params: { path: { printer_id: printer.id } } })),
  );
  if (!done) return;
  open.value = false;
  await Promise.all([load(), session.load()]);
}
</script>

<template>
  <UiSection :title="t('printers.title')" :text="t('printers.text')">
    <template v-if="setup" #action>
      <UiButton variant="primary" @click="edit()">{{ t('printers.add') }}</UiButton>
    </template>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <UiRows v-if="setup" :rows="setup.printers" :empty="t('printers.empty')">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <UiStatus v-if="row.problem" kind="warning">{{ t(`integrations.problem_${row.problem}`) }}</UiStatus>
        <template v-else-if="row.looked">
          <UiStatus kind="success">{{ t('integrations.works') }}</UiStatus>
          <span v-if="doing(row)">{{ doing(row) }}</span>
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
    :title="edited?.name ?? t('printers.add')"
    :text="kind && textOf(kind.texts, locale, 'help')"
  >
    <UiForm
      :submit="t(edited ? 'common.save' : 'printers.add')"
      :busy="busy"
      :error="error"
      @submit="send(toSend(fields, values))"
    >
      <UiSelect v-if="!edited && kinds.length > 1" v-model="kindId" :label="t('printers.kind')" :options="kinds" />
      <UiField v-model="name" :label="t('printers.name')" :hint="t('printers.name_hint')" maxlength="100" required autocomplete="off" />
      <SettingFields
        v-if="kind"
        v-model="values"
        :fields="fields"
        :texts="kind.texts"
        :busy="busy"
        @forget="send({ [$event]: '' })"
      />
      <UiNotice v-if="tried && edited?.problem" kind="warning">
        {{ t('integrations.saved_but', { problem: t(`integrations.problem_${edited.problem}`) }) }}
      </UiNotice>
      <template v-if="edited" #actions>
        <UiButton variant="danger-quiet" :busy="busy" @click="remove">{{ t('printers.remove') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>
