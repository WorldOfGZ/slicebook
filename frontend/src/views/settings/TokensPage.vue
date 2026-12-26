<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type ProjectSummary, type Scope, type Token, unwrap } from '@/api/client';
import SlicerSetup from '@/components/SlicerSetup.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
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
const creating = ref(false);
const name = ref('');
const scope = ref<Scope>('read');
const days = ref<(typeof DAYS)[number]>('90');
const secret = ref('');
/** The only project it reaches, or 'all'. */
const project = ref('all');
const projects = ref<ProjectSummary[]>([]);

const scopes = computed(() =>
  (['send', 'read', 'write', ...(session.isAdmin ? ['admin'] : [])] as Scope[]).map((value) => ({
    value,
    label: t(`tokens.scope_${value}`),
  })),
);
const lifetimes = computed(() => DAYS.map((value) => ({ value, label: t(`tokens.days_${value}`) })));

const reaches = computed(() => [
  { value: 'all', label: t('tokens.reach_all') },
  ...projects.value.map(({ id, title }) => ({ value: id, label: title })),
]);

async function load(): Promise<void> {
  await list.run(async () => {
    tokens.value = await unwrap(api.GET('/api/v1/me/tokens'));
    projects.value = await unwrap(api.GET('/api/v1/projects'));
  });
}
void load();

/** Open the window, or close it: the secret is then gone for good. */
function show(open: boolean): void {
  creating.value = open;
  creation.error.value = undefined;
  name.value = secret.value = '';
  project.value = 'all';
}

async function create(): Promise<void> {
  const body = {
    name: name.value,
    scope: scope.value,
    days: days.value === 'never' ? null : Number(days.value),
    project_id: project.value === 'all' ? null : project.value,
  };
  await creation.run(async () => {
    secret.value = (await unwrap(api.POST('/api/v1/me/tokens', { body }))).secret;
  });
  await load();
}

/** The token that is about to be revoked. */
const condemned = ref<Token>();
const removal = useAction();
function ask(token?: Token): void {
  removal.error.value = undefined;
  condemned.value = token;
}
async function revoke(): Promise<void> {
  const params = { path: { token_id: condemned.value?.id ?? '' } };
  if (!(await removal.run(() => unwrap(api.DELETE('/api/v1/me/tokens/{token_id}', { params }))))) return;
  ask();
  await load();
}

function describe(token: Token): string {
  const expired = token.expires_at !== null && new Date(token.expires_at) <= new Date();
  const life = token.expires_at
    ? t(expired ? 'tokens.expired' : 'tokens.expires', { date: day(token.expires_at) })
    : t('tokens.lasting');
  const use = token.last_used_at
    ? t('tokens.used', { date: day(token.last_used_at) })
    : t('tokens.unused');
  const limit = projects.value.find(({ id }) => id === token.project_id);
  const only = limit ? [t('tokens.only', { title: limit.title })] : [];
  return [t(`tokens.scope_${token.scope}`), ...only, life, use].join(', ');
}
</script>

<template>
  <UiSection :title="t('tokens.title')" :text="t('tokens.text')">
    <template #action>
      <UiButton variant="primary" @click="show(true)">{{ t('tokens.new') }}</UiButton>
    </template>
    <UiNotice v-if="list.error.value" kind="danger">{{ t(`errors.${list.error.value}`) }}</UiNotice>
    <UiRows :rows="tokens" :empty="t('tokens.empty')">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <span class="muted">{{ describe(row) }}</span>
      </template>
      <template #actions="{ row }">
        <UiButton :aria-label="t('tokens.revoke_one', { name: row.name })" @click="ask(row)">
          {{ t('common.revoke') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiConfirm
    :open="!!condemned"
    :title="t('tokens.revoke_title', { name: condemned?.name })"
    :text="t('tokens.revoke_text')"
    :action="t('common.revoke')"
    :busy="removal.busy.value"
    :error="removal.error.value"
    @update:open="ask()"
    @confirm="revoke"
  />

  <UiDialog :open="creating" :title="t('tokens.new')" @update:open="show(false)">
    <template v-if="secret">
      <SlicerSetup v-if="scope === 'send'" :secret="secret" />
      <UiSecret v-else :label="t('tokens.secret')" :value="secret" />
      <div>
        <UiButton variant="primary" @click="show(false)">{{ t('tokens.copied') }}</UiButton>
      </div>
    </template>
    <UiForm
      v-else
      :submit="t('tokens.create')"
      :busy="creation.busy.value"
      :error="creation.error.value"
      @submit="create"
    >
      <UiField v-model="name" :label="t('tokens.name')" :hint="t('tokens.name_hint')" maxlength="100" required />
      <UiSelect v-model="scope" :label="t('tokens.scope')" :options="scopes" />
      <UiSelect
        v-if="projects.length"
        v-model="project"
        :label="t('tokens.reach')"
        :hint="scope === 'send' ? t('tokens.send_reach') : undefined"
        :options="reaches"
      />
      <UiSelect v-model="days" :label="t('tokens.lifetime')" :options="lifetimes" />
    </UiForm>
  </UiDialog>
</template>
