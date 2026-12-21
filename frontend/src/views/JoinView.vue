<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { takeSecret } from '@/browser';
import AccountFields from '@/components/AccountFields.vue';
import LinkGate from '@/components/LinkGate.vue';
import UiForm from '@/components/UiForm.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const router = useRouter();
const session = useSession();
const { busy, error, run } = useAction();
const secret = takeSecret();
const username = ref('');
const password = ref('');

async function submit(): Promise<void> {
  const body = { secret, username: username.value, password: password.value };
  const done = await run(async () =>
    session.apply(await unwrap(api.POST('/api/v1/links/join', { body }))),
  );
  if (done) await router.replace('/');
}
</script>

<template>
  <LinkGate :secret="secret" purpose="invite">
    <h1>{{ t('join.title') }}</h1>
    <p>{{ t('join.text') }}</p>
    <UiForm :submit="t('join.submit')" :busy="busy" :error="error" @submit="submit">
      <AccountFields v-model:username="username" v-model:password="password" />
    </UiForm>
  </LinkGate>
</template>
