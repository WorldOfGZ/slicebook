<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type TwoStepSecret, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiQrCode from '@/components/UiQrCode.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const session = useSession();
const { busy, error, run } = useAction();

/** With so few recovery codes, one more lost phone could be one too many. */
const FEW = 2;

/** The window in use: turning on, then reading the recovery codes, or turning off. */
const step = ref<'scan' | 'codes' | 'off'>();
const secret = ref<TwoStepSecret>();
const recoveryCodes = ref('');
const code = ref('');
const password = ref('');

function close(): void {
  step.value = secret.value = error.value = undefined;
  recoveryCodes.value = code.value = password.value = '';
}

async function prepare(): Promise<void> {
  const ready = await run(async () => {
    secret.value = await unwrap(api.POST('/api/v1/me/two-step/secret'));
  });
  if (ready) step.value = 'scan';
}

async function turnOn(): Promise<void> {
  const body = {
    secret: secret.value?.secret ?? '',
    code: code.value,
    password: password.value,
  };
  const done = await run(async () => {
    const answer = await unwrap(api.POST('/api/v1/me/two-step', { body }));
    recoveryCodes.value = answer.recovery_codes.join('\n');
    await session.load();
  });
  if (done) step.value = 'codes';
}

async function turnOff(): Promise<void> {
  const body = { password: password.value };
  const done = await run(async () => {
    await unwrap(api.POST('/api/v1/me/two-step/off', { body }));
    await session.load();
  });
  if (done) close();
}
</script>

<template>
  <UiSetting
    :name="t('two_step.title')"
    :action="t(session.account?.two_step ? 'two_step.disable' : 'two_step.enable')"
    :busy="busy"
    :error="step ? undefined : error"
    @act="session.account?.two_step ? (step = 'off') : prepare()"
  >
    <template #help><HelpTip topic="two_step" :subject="t('two_step.title')" /></template>
    <UiStatus v-if="session.account?.two_step" :kind="session.account.recovery_codes_left > FEW ? 'success' : 'warning'">
      {{ t(session.account.recovery_codes_left > FEW ? 'two_step.on' : 'two_step.few', { count: session.account.recovery_codes_left }) }}
    </UiStatus>
    <template v-else>{{ t('two_step.off') }}</template>
    <template v-if="session.account?.two_step" #actions>
      <UiButton :busy="busy" @click="prepare">{{ t('two_step.replace') }}</UiButton>
    </template>
  </UiSetting>

  <UiDialog
    :open="step === 'scan'"
    :title="t('two_step.turn_on')"
    :text="t('two_step.scan')"
    @update:open="close"
  >
    <template v-if="secret">
      <UiQrCode :value="secret.address" :label="t('two_step.qr')" />
      <a :href="secret.address">{{ t('two_step.same_device') }}</a>
      <UiSecret :label="t('two_step.by_hand')" :value="secret.secret" :lines="1" />
    </template>
    <UiForm :submit="t('two_step.turn_on')" :busy="busy" :error="error" @submit="turnOn">
      <UiField
        v-model="code"
        :label="t('two_step.code')"
        inputmode="numeric"
        autocomplete="one-time-code"
        required
      />
      <UiField
        v-model="password"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
    </UiForm>
  </UiDialog>

  <UiDialog
    :open="step === 'codes'"
    :title="t('two_step.codes_title')"
    :text="t('two_step.codes_text')"
    @update:open="close"
  >
    <UiSecret :label="t('two_step.codes')" :value="recoveryCodes" :lines="10" />
    <template #actions>
      <UiButton variant="primary" @click="close">{{ t('two_step.codes_saved') }}</UiButton>
    </template>
  </UiDialog>

  <UiDialog
    :open="step === 'off'"
    :title="t('two_step.turn_off')"
    :text="t('two_step.turn_off_text')"
    @update:open="close"
  >
    <UiForm
      :submit="t('two_step.turn_off')"
      variant="danger"
      :busy="busy"
      :error="error"
      @submit="turnOff"
    >
      <UiField
        v-model="password"
        :label="t('account.current_password')"
        type="password"
        autocomplete="current-password"
        required
      />
      <template #actions>
        <UiButton @click="close">{{ t('common.cancel') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>
