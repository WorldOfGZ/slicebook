<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import EntryLayout from '@/components/EntryLayout.vue';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const session = useSession();
const { busy, error, run } = useAction();
/** For whoever runs the server. Useless to anyone else. */
const COMMAND = 'docker exec slicebook python -m slicebook';
const username = ref('');
const password = ref('');
const code = ref('');
const stay = ref(false);
/** The password was right, and the account also asks for a code. */
const second = ref(false);
const codeStep = useTemplateRef<HTMLElement>('codeStep');

async function submit(): Promise<void> {
  const body = { username: username.value, password: password.value, code: code.value || null, stay: stay.value };
  const done = await run(async () =>
    session.apply(await unwrap(api.POST('/api/v1/session', { body }))),
  );
  if (done) {
    const next = String(route.query.next ?? '/');
    // Only a page of the application: "//example.com" would be another site.
    await router.replace(/^\/(?!\/)/.test(next) ? next : '/');
  } else if (error.value === 'code_required') {
    error.value = undefined;
    second.value = true;
    await nextTick();
    codeStep.value?.querySelector('input')?.focus();
  }
}

function back(): void {
  second.value = false;
  code.value = '';
  error.value = undefined;
}
</script>

<template>
  <EntryLayout>
    <h1>{{ t('sign_in.title') }}</h1>
    <UiNotice v-if="route.query.changed !== undefined" kind="success">
      {{ t('sign_in.password_changed') }}
    </UiNotice>
    <UiForm :submit="t('sign_in.submit')" :busy="busy" :error="error" @submit="submit">
      <template v-if="!second">
        <UiField
          v-model="username"
          :label="t('account.username')"
          autocomplete="username"
          autocapitalize="none"
          spellcheck="false"
          required
        />
        <UiField
          v-model="password"
          :label="t('account.password')"
          type="password"
          autocomplete="current-password"
          required
        />
        <div>
          <UiSwitch v-model="stay" :label="t('sign_in.stay')" />
          <p class="muted hint">{{ t(stay ? 'sign_in.stay_on' : 'sign_in.stay_off') }}</p>
        </div>
      </template>
      <div v-else ref="codeStep">
        <UiField
          v-model="code"
          :label="t('sign_in.code')"
          :hint="t('sign_in.code_hint')"
          autocomplete="one-time-code"
          autocapitalize="characters"
          spellcheck="false"
          required
        />
      </div>
      <template v-if="second" #actions>
        <UiButton variant="quiet" @click="back">{{ t('common.back') }}</UiButton>
      </template>
    </UiForm>
    <details :key="String(second)">
      <summary>{{ t(second ? 'sign_in.lost_phone' : 'sign_in.forgotten') }}</summary>
      <!-- Most instances have a single account: whoever reads this runs the server. -->
      <p v-if="second">{{ t('sign_in.lost_phone_codes') }}</p>
      <p>{{ t(second ? 'sign_in.lost_phone_text' : 'sign_in.forgotten_text') }}</p>
      <UiSecret :label="t('sign_in.command')" :value="`${COMMAND} ${second ? 'two-step-off' : 'new-password'}`" />
      <p class="muted hint">{{ t(second ? 'sign_in.lost_phone_others' : 'sign_in.forgotten_others') }}</p>
    </details>
  </EntryLayout>
</template>

<style scoped>
details {
  max-width: 24rem;
}

details > * + * {
  margin-block: var(--space-3) 0;
}

.hint {
  font-size: var(--text-sm);
}
</style>
