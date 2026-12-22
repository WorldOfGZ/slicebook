<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { useSession } from '@/stores/session';

import UiDialog from './UiDialog.vue';
import UiField from './UiField.vue';
import UiForm from './UiForm.vue';

/**
 * Asks for the password again when the server wants it: a browser that was left open must not give
 * access to others. What was asked then goes on by itself. Only there while it is needed.
 */
const { t } = useI18n();
const session = useSession();
const { busy, error, run } = useAction();
const password = ref('');

async function confirm(): Promise<void> {
  const body = { password: password.value };
  if (await run(() => unwrap(api.POST('/api/v1/me/confirm', { body })))) session.answer(true);
}
</script>

<template>
  <UiDialog open :title="t('confirm.title')" :text="t('confirm.text')" @update:open="session.answer(false)">
    <UiForm :submit="t('confirm.submit')" :busy="busy" :error="error" @submit="confirm">
      <!-- For the application that keeps the passwords. -->
      <input class="visually-hidden" type="text" autocomplete="username" tabindex="-1" aria-hidden="true" readonly :value="session.account?.username" />
      <UiField
        v-model="password"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
    </UiForm>
  </UiDialog>
</template>
