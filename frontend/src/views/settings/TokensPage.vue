<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Scope, type Token, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useDates } from '@/i18n/format';
import { useSession } from '@/stores/session';

const DAYS = ['30', '90', '365', 'never'] as const;

const { t } = useI18n();
const { day } = useDates();
const session = useSession();
const list = useAction();
const creation = useAction();

const tokens = ref<Token[]>([]);
const name = ref('');
const scope = ref<Scope>('read');
const days = ref<(typeof DAYS)[number]>('90');
const secret = ref('');

const scopes = computed(() =>
  (['read', 'write', ...(session.isAdmin ? ['admin'] : [])] as Scope[]).map((value) => ({
    value,
    label: t(`tokens.scope_${value}`),
  })),
);
const lifetimes = computed(() => DAYS.map((value) => ({ value, label: t(`tokens.days_${value}`) })));

async function load(): Promise<void> {
  await list.run(async () => {
    tokens.value = await unwrap(api.GET('/api/v1/me/tokens'));
  });
}
void load();

async function create(): Promise<void> {
  const body = {
    name: name.value,
    scope: scope.value,
    days: days.value === 'never' ? null : Number(days.value),
  };
  const done = await creation.run(async () => {
    secret.value = (await unwrap(api.POST('/api/v1/me/tokens', { body }))).secret;
  });
  if (done) name.value = '';
  await load();
}

async function revoke(token: Token): Promise<void> {
  const params = { path: { token_id: token.id } };
  await list.run(() => unwrap(api.DELETE('/api/v1/me/tokens/{token_id}', { params })));
  if (!list.error.value) await load();
}

function describe(token: Token): string {
  const expired = token.expires_at !== null && new Date(token.expires_at) <= new Date();
  const life = token.expires_at
    ? t(expired ? 'tokens.expired' : 'tokens.expires', { date: day(token.expires_at) })
    : t('tokens.lasting');
  const use = token.last_used_at
    ? t('tokens.used', { date: day(token.last_used_at) })
    : t('tokens.unused');
  return [t(`tokens.scope_${token.scope}`), life, use].join(', ');
}
</script>

<template>
  <UiSection :title="t('tokens.title')" :text="t('tokens.text')">
    <UiNotice v-if="list.error.value" kind="danger">{{ t(`errors.${list.error.value}`) }}</UiNotice>
    <UiRows :rows="tokens" :empty="t('tokens.empty')">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <span class="muted">{{ describe(row) }}</span>
      </template>
      <template #actions="{ row }">
        <UiButton :aria-label="t('tokens.revoke_one', { name: row.name })" @click="revoke(row)">
          {{ t('common.revoke') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiSection :title="t('tokens.new')">
    <UiSecret v-if="secret" :label="t('tokens.secret')" :value="secret" />
    <UiForm
      :submit="t('tokens.create')"
      :busy="creation.busy.value"
      :error="creation.error.value"
      @submit="create"
    >
      <UiField v-model="name" :label="t('tokens.name')" :hint="t('tokens.name_hint')" maxlength="100" required />
      <UiSelect v-model="scope" :label="t('tokens.scope')" :options="scopes" />
      <UiSelect v-model="days" :label="t('tokens.lifetime')" :options="lifetimes" />
    </UiForm>
  </UiSection>
</template>
