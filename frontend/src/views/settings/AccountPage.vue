<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { saveJson } from '@/browser';
import PreferencesBar from '@/components/PreferencesBar.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import { useSession } from '@/stores/session';

import TwoStepSection from './TwoStepSection.vue';

const { t } = useI18n();
const session = useSession();

const naming = useAction();
const username = ref(session.account?.username ?? '');
const renamed = ref(false);
async function rename(): Promise<void> {
  const body = { username: username.value };
  renamed.value = await naming.run(async () => {
    session.account = await unwrap(api.PATCH('/api/v1/me', { body }));
  });
}

const password = useAction();
const current = ref('');
const wanted = ref('');
const changed = ref(false);
async function changePassword(): Promise<void> {
  const body = { current_password: current.value, new_password: wanted.value };
  changed.value = await password.run(() => unwrap(api.POST('/api/v1/me/password', { body })));
  if (changed.value) current.value = wanted.value = '';
}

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

const deletion = useAction();
const deleting = ref(false);
const confirmation = ref('');
async function deleteAccount(): Promise<void> {
  const body = { password: confirmation.value };
  if (await deletion.run(() => unwrap(api.POST('/api/v1/me/delete', { body })))) session.forget();
}
</script>

<template>
  <UiSection :title="t('account.username')" :text="t('account.username_text')">
    <UiForm
      :submit="t('account.rename')"
      variant="secondary"
      :busy="naming.busy.value"
      :error="naming.error.value"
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
    <UiNotice v-if="renamed" kind="success" role="status">{{ t('common.saved') }}</UiNotice>
  </UiSection>

  <UiSection :title="t('account.password')" :text="t('account.password_text')">
    <UiForm
      :submit="t('account.change_password')"
      variant="secondary"
      :busy="password.busy.value"
      :error="password.error.value"
      @submit="changePassword"
    >
      <UiField
        v-model="current"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
      <UiField
        v-model="wanted"
        :label="t('account.new_password')"
        :hint="t('account.password_hint')"
        type="password"
        autocomplete="new-password"
        minlength="12"
        maxlength="256"
        required
      />
    </UiForm>
    <UiNotice v-if="changed" kind="success" role="status">{{ t('account.password_changed') }}</UiNotice>
  </UiSection>

  <TwoStepSection />

  <UiSection :title="t('account.browsers')" :text="t('account.browsers_text')">
    <div class="row">
      <UiButton @click="session.signOut">{{ t('account.sign_out') }}</UiButton>
      <UiButton :busy="browsers.busy.value" @click="signOutElsewhere">
        {{ t('account.sign_out_elsewhere') }}
      </UiButton>
    </div>
    <UiNotice v-if="alone" kind="success" role="status">{{ t('account.signed_out_elsewhere') }}</UiNotice>
  </UiSection>

  <UiSection :title="t('account.display')" :text="t('account.display_text')">
    <PreferencesBar />
  </UiSection>

  <UiSection :title="t('account.data')" :text="t('account.data_text')">
    <div class="row">
      <UiButton :busy="data.busy.value" @click="save">{{ t('account.export') }}</UiButton>
      <UiButton variant="danger" @click="deleting = true">{{ t('account.delete') }}</UiButton>
    </div>
    <UiDialog
      v-model:open="deleting"
      :title="t('account.delete_title')"
      :text="t('account.delete_text')"
    >
      <UiForm
        :submit="t('account.delete')"
        variant="danger"
        :busy="deletion.busy.value"
        :error="deletion.error.value"
        @submit="deleteAccount"
      >
        <UiField
          v-model="confirmation"
          :label="t('account.current_password')"
          type="password"
          autocomplete="current-password"
          required
        />
        <template #actions>
          <UiButton @click="deleting = false">{{ t('common.cancel') }}</UiButton>
        </template>
      </UiForm>
    </UiDialog>
  </UiSection>
</template>

<style scoped>
.row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
