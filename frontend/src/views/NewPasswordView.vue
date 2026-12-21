<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { takeSecret } from '@/browser';
import LinkGate from '@/components/LinkGate.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const router = useRouter();
const session = useSession();
const { busy, error, run } = useAction();
const secret = takeSecret();
const password = ref('');

async function submit(): Promise<void> {
  const body = { secret, password: password.value };
  if (await run(() => unwrap(api.POST('/api/v1/links/password', { body })))) {
    // Every browser was signed out, this one included if it was the same account.
    await session.load();
    await router.replace({ path: '/sign-in', query: { changed: '' } });
  }
}
</script>

<template>
  <LinkGate v-slot="{ username }" :secret="secret" purpose="reset">
    <h1>{{ t('new_password.title') }}</h1>
    <p>{{ t('new_password.text', { username }) }}</p>
    <UiForm :submit="t('new_password.submit')" :busy="busy" :error="error" @submit="submit">
      <!-- Lets password managers save the new password under the right name. -->
      <input class="visually-hidden" :value="username" :aria-label="t('account.username')" autocomplete="username" readonly tabindex="-1" />
      <UiField
        v-model="password"
        :label="t('account.new_password')"
        :hint="t('account.password_hint')"
        type="password"
        autocomplete="new-password"
        minlength="12"
        maxlength="256"
        required
      />
    </UiForm>
  </LinkGate>
</template>
