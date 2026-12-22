<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { saveJson } from '@/browser';
import NewPasswordField from '@/components/NewPasswordField.vue';
import PreferencesBar from '@/components/PreferencesBar.vue';
import SlicersDialog from '@/components/SlicersDialog.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import { hasSlicers, SLICERS } from '@/slicers';
import { usePreferences } from '@/stores/preferences';
import { useSession } from '@/stores/session';

import TwoStepSetting from './TwoStepSetting.vue';

const { t } = useI18n();
const session = useSession();

/** The window in use. Its form always opens empty, or with the current name. */
const opened = ref<'name' | 'password' | 'delete'>();
const form = useAction();
const username = ref('');
const current = ref('');
const wanted = ref('');

function show(name?: typeof opened.value): void {
  opened.value = name;
  form.error.value = undefined;
  username.value = session.account?.username ?? '';
  current.value = wanted.value = '';
}

async function rename(): Promise<void> {
  const body = { username: username.value };
  const done = await form.run(async () => {
    session.account = await unwrap(api.PATCH('/api/v1/me', { body }));
  });
  if (done) show();
}

const changed = ref(false);
async function changePassword(): Promise<void> {
  const body = { current_password: current.value, new_password: wanted.value };
  changed.value = await form.run(() => unwrap(api.POST('/api/v1/me/password', { body })));
  if (changed.value) show();
}

async function deleteAccount(): Promise<void> {
  const body = { password: current.value };
  if (await form.run(() => unwrap(api.POST('/api/v1/me/delete', { body })))) session.forget();
}

const preferences = usePreferences();
const choosing = ref(false);
const slicers = computed(() =>
  SLICERS.filter(({ id }) => preferences.slicers.includes(id)).map(({ name }) => name).join(', '),
);

const browsers = useAction();
const alone = ref(false);
async function signOutElsewhere(): Promise<void> {
  alone.value = await browsers.run(() => unwrap(api.DELETE('/api/v1/me/other-sessions')));
}

const data = useAction();
function save(): void {
  void data.run(async () => {
    const all = await unwrap(api.GET('/api/v1/me/export'));
    saveJson(`slicebook-${all.account.username}.json`, all);
  });
}
</script>

<template>
  <UiSection :title="t('account.signing_in')" rows>
    <UiSetting :name="t('account.username')" :action="t('common.change')" @act="show('name')">
      {{ session.account?.username }}
    </UiSetting>
    <UiSetting
      :name="t('account.password')"
      :action="t('common.change')"
      :done="changed ? t('account.password_changed') : undefined"
      @act="show('password')"
    >
      {{ t('account.password_text') }}
    </UiSetting>
    <TwoStepSetting />
    <UiSetting
      :name="t('account.browsers')"
      :action="t('account.sign_out_elsewhere')"
      :busy="browsers.busy.value"
      :error="browsers.error.value"
      :done="alone ? t('account.signed_out_elsewhere') : undefined"
      @act="signOutElsewhere"
    >
      {{ t('account.browsers_text') }}
    </UiSetting>
  </UiSection>

  <UiSection :title="t('account.display')" rows>
    <PreferencesBar />
    <UiSetting v-if="hasSlicers()" :name="t('slicers.title')" :action="t('common.change')" @act="choosing = true">
      {{ slicers || t('slicers.none') }}
    </UiSetting>
  </UiSection>
  <SlicersDialog v-model:open="choosing" />

  <UiSection :title="t('account.data')" rows>
    <UiSetting
      :name="t('account.export')"
      :action="t('common.download')"
      :busy="data.busy.value"
      :error="data.error.value"
      @act="save"
    >
      {{ t('account.export_text') }}
    </UiSetting>
    <UiSetting :name="t('account.own')" :action="t('common.delete')" danger @act="show('delete')">
      {{ t('account.own_text') }}
    </UiSetting>
  </UiSection>

  <UiDialog
    :open="opened === 'name'"
    :title="t('account.rename')"
    :text="t('account.username_text')"
    @update:open="show()"
  >
    <UiForm
      :submit="t('common.save')"
      :busy="form.busy.value"
      :error="form.error.value"
      @submit="rename"
    >
      <UiField
        v-model="username"
        :label="t('account.username')"
        :hint="t('account.username_hint')"
        autocomplete="username"
        autocapitalize="none"
        spellcheck="false"
        pattern="[A-Za-z0-9._@+\-]+"
        minlength="2"
        maxlength="64"
        required
      />
    </UiForm>
  </UiDialog>

  <UiDialog
    :open="opened === 'password'"
    :title="t('account.change_password')"
    :text="t('account.password_text')"
    @update:open="show()"
  >
    <UiForm
      :submit="t('common.save')"
      :busy="form.busy.value"
      :error="form.error.value"
      @submit="changePassword"
    >
      <UiField
        v-model="current"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
      <NewPasswordField
        v-model="wanted"
        :label="t('account.new_password')"
        :username="session.account?.username ?? ''"
      />
    </UiForm>
  </UiDialog>

  <UiDialog
    :open="opened === 'delete'"
    :title="t('account.delete_title')"
    :text="t('account.delete_text')"
    @update:open="show()"
  >
    <UiForm
      :submit="t('account.delete')"
      variant="danger"
      :busy="form.busy.value"
      :error="form.error.value"
      @submit="deleteAccount"
    >
      <UiField
        v-model="current"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
      <template #actions>
        <UiButton @click="show()">{{ t('common.cancel') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>
