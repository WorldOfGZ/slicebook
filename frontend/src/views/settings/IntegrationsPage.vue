<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Integration, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useSession } from '@/stores/session';

/** What Slicebook can work with. Each integration brings its own texts and its own form. */
const { t, locale } = useI18n();
const session = useSession();
const loading = useAction();
const switching = useAction();
const saving = useAction();

const list = ref<Integration[]>([]);
void loading.run(async () => {
  list.value = await unwrap(api.GET('/api/v1/integrations'));
});

function text(one: Integration, key: string): string {
  return one.texts[locale.value]?.[key] ?? one.texts.en?.[key] ?? '';
}

/** Send what changes, then learn how it went. Others see the difference at once. */
async function update(one: Integration, enabled: boolean, settings = {}): Promise<Integration> {
  const answer = await unwrap(
    api.PUT('/api/v1/integrations/{integration}', {
      params: { path: { integration: one.id } },
      body: { enabled, settings },
    }),
  );
  put(answer);
  await session.load();
  return answer;
}
function put(changed: Integration): void {
  list.value = list.value.map((one) => (one.id === changed.id ? changed : one));
}

/** The one whose form is open, whether saving switches it on, and what is typed. */
const editing = ref<string>();
const edited = computed(() => list.value.find(({ id }) => id === editing.value));
const starting = ref(false);
const values = ref<Record<string, string>>({});
/** Saved, but it does not work: the window stays, with the reason. */
const tried = ref(false);

function edit(one: Integration, start = false): void {
  editing.value = one.id;
  starting.value = start;
  tried.value = false;
  saving.error.value = undefined;
  values.value = Object.fromEntries(one.fields.map(({ name, value }) => [name, String(value ?? '')]));
}

async function flip(one: Integration, on: boolean): Promise<void> {
  // Something has to be typed first.
  if (on && one.fields.some(({ required, known }) => required && !known)) edit(one, true);
  else await switching.run(() => update(one, on));
}

async function save(): Promise<void> {
  const one = edited.value;
  if (!one) return;
  const settings: Record<string, string | number> = {};
  for (const { name, kind, known } of one.fields) {
    const typed = (values.value[name] ?? '').trim();
    if (kind === 'number') settings[name] = Number(typed.replace(',', '.')) || 0;
    // Nothing typed over a secret: it stays.
    else if (typed || kind !== 'secret' || !known) settings[name] = typed;
  }
  tried.value = false;
  await saving.run(async () => {
    const answer = await update(one, one.enabled || starting.value, settings);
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
    @update:open="editing = undefined"
  >
    <UiForm
      v-if="edited"
      :submit="t(starting ? 'integrations.save_and_start' : 'common.save')"
      :busy="saving.busy.value"
      :error="saving.error.value"
      @submit="save"
    >
      <template v-for="field in edited.fields" :key="field.name">
        <UiField
          v-model="values[field.name]"
          :label="text(edited, field.name)"
          :hint="text(edited, `${field.name}_hint`)"
          :type="field.kind === 'secret' ? 'password' : field.kind === 'url' ? 'url' : 'text'"
          :inputmode="{ number: 'decimal', url: 'url', text: undefined, secret: undefined }[field.kind]"
          :pattern="field.kind === 'number' ? '[0-9]*[.,]?[0-9]*' : undefined"
          :placeholder="field.kind === 'secret' && field.known ? t('integrations.kept') : undefined"
          :required="field.required"
          :autocomplete="field.kind === 'secret' ? 'new-password' : 'off'"
          spellcheck="false"
          maxlength="300"
        />
        <UiButton
          v-if="field.kind === 'secret' && field.known"
          class="forget"
          :busy="saving.busy.value"
          @click="forget(edited, field.name)"
        >
          {{ t('integrations.forget') }}
        </UiButton>
      </template>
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

.forget {
  justify-self: start;
}
</style>
