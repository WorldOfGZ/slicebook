<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import AccountFields from '@/components/AccountFields.vue';
import EntryLayout from '@/components/EntryLayout.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSecret from '@/components/UiSecret.vue';
import { useSession } from '@/stores/session';

const COMMAND = 'docker exec slicebook python -m slicebook setup-code';

const { t } = useI18n();
const router = useRouter();
const session = useSession();
const { busy, error, run } = useAction();
const code = ref('');
const username = ref('');
const password = ref('');

async function submit(): Promise<void> {
  const body = { code: code.value, username: username.value, password: password.value };
  const done = await run(async () =>
    session.apply(await unwrap(api.POST('/api/v1/setup', { body }))),
  );
  if (done) await router.replace('/');
}
</script>

<template>
  <EntryLayout>
    <h1>{{ t('setup.title') }}</h1>
    <p>{{ t('setup.text') }}</p>
    <UiForm :submit="t('setup.submit')" :busy="busy" :error="error" @submit="submit">
      <UiField
        v-model="code"
        :label="t('setup.code')"
        :hint="t('setup.code_hint')"
        autocomplete="off"
        autocapitalize="characters"
        spellcheck="false"
        required
      />
      <details>
        <summary>{{ t('setup.where') }}</summary>
        <p>{{ t('setup.why') }}</p>
        <UiSecret :label="t('setup.command')" :value="COMMAND" />
      </details>
      <AccountFields v-model:username="username" v-model:password="password" />
    </UiForm>
  </EntryLayout>
</template>

<style scoped>
details[open] {
  display: grid;
  gap: var(--space-3);
}

details p {
  margin-block: var(--space-2);
}
</style>
