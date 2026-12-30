<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { type Account, api, type Link, type Role, unwrap } from '@/api/client';
import { saveJson } from '@/browser';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates } from '@/i18n/format';
import { useSession } from '@/stores/session';

const ROLES = ['member', 'viewer', 'admin'] as const satisfies Role[];

const { t } = useI18n();
const { moment } = useDates();
const session = useSession();
const list = useAction();
const invitation = useAction();
const change = useAction();

const people = ref<Account[]>([]);
const links = ref<Link[]>([]);
const roles = computed(() => ROLES.map((value) => ({ value, label: t(`roles.${value}`) })));

async function load(): Promise<void> {
  await list.run(async () => {
    [people.value, links.value] = await Promise.all([
      unwrap(api.GET('/api/v1/users')),
      unwrap(api.GET('/api/v1/links')),
    ]);
  });
}
void load();

const describe = (account: Account) =>
  [
    t(`roles.${account.role}`),
    t(account.two_step ? 'people.two_step' : 'people.no_two_step'),
  ].join(', ');

/** Only the browser knows the address of the instance: the server gives the rest. */
async function createLink(body: { role?: Role; user_id?: string }): Promise<string> {
  const { path } = await unwrap(api.POST('/api/v1/links', { body }));
  return window.location.origin + path;
}

const inviting = ref(false);
const role = ref<Role>('member');
const address = ref('');
/** Goes up with each window: an answer that comes late is not for the one that is open now. */
let turn = 0;
function showInvitation(open: boolean): void {
  turn++;
  inviting.value = open;
  invitation.error.value = undefined;
  address.value = '';
}
async function invite(): Promise<void> {
  const mine = turn;
  await invitation.run(async () => {
    const made = await createLink({ role: role.value });
    if (mine === turn) address.value = made;
  });
  await load();
}

const nameOf = ({ username, role: given }: Link) =>
  username ? t('people.password_for', { name: username }) : t('people.invitation_for', { role: t(`roles.${given ?? 'viewer'}`) });

/** The link that is about to be revoked. */
const condemned = ref<Link>();
const removal = useAction();
function ask(link?: Link): void {
  removal.error.value = undefined;
  condemned.value = link;
}
async function withdraw(): Promise<void> {
  const params = { path: { link_id: condemned.value?.id ?? '' } };
  if (!(await removal.run(() => unwrap(api.DELETE('/api/v1/links/{link_id}', { params }))))) return;
  ask();
  await load();
}

/** The account whose window is open, and what was asked about it. The rest waits for an answer. */
const managed = ref<Account>();
const newRole = ref<Role>('member');
const passwordLink = ref('');
const asked = ref<'delete' | 'disable' | 'two_step'>();

function manage(account?: Account): void {
  managed.value = account;
  newRole.value = account?.role ?? 'member';
  passwordLink.value = '';
  consider();
}
function consider(what?: typeof asked.value): void {
  asked.value = what;
  change.error.value = undefined;
}

async function apply(work: (params: { path: { user_id: string } }) => Promise<unknown>, close = true) {
  const params = { path: { user_id: managed.value?.id ?? '' } };
  const done = await change.run(() => work(params));
  await load();
  if (done && close) manage();
}

const update = (body: { role?: Role; active?: boolean }) =>
  apply((params) => unwrap(api.PATCH('/api/v1/users/{user_id}', { params, body })));
const turnTwoStepOff = () =>
  apply((params) => unwrap(api.DELETE('/api/v1/users/{user_id}/two-step', { params })));
const remove = () =>
  apply((params) => unwrap(api.DELETE('/api/v1/users/{user_id}', { params })));
/** Who cannot sign in cannot ask for it: an administrator does, and hands it over. */
const takeData = () =>
  apply(async (params) => {
    const all = await unwrap(api.POST('/api/v1/users/{user_id}/export', { params }));
    saveJson(`slicebook-${all.account.username}.json`, all);
  }, false);
/** Each with its text, its button, and what it does. */
const questions = {
  delete: { text: 'people.delete_text', action: 'people.delete', act: remove },
  disable: { text: 'people.disable_text', action: 'people.disable', act: () => update({ active: false }) },
  two_step: { text: 'people.two_step_text', action: 'two_step.turn_off', act: turnTwoStepOff },
};
const question = computed(() => asked.value && questions[asked.value]);
const makePasswordLink = () =>
  apply(async ({ path }) => {
    const made = await createLink({ user_id: path.user_id });
    // Another account may be open by now, and would be given the link of this one.
    if (managed.value?.id === path.user_id) passwordLink.value = made;
  }, false);
</script>

<template>
  <UiSection :title="t('people.title')">
    <template #action>
      <UiButton variant="primary" @click="showInvitation(true)">{{ t('people.invite') }}</UiButton>
    </template>
    <UiNotice v-if="list.error.value" kind="danger">{{ t(`errors.${list.error.value}`) }}</UiNotice>
    <UiRows :rows="people" empty="">
      <template #default="{ row }">
        <strong>{{ row.username }}</strong>
        <span class="muted">{{ describe(row) }}</span>
        <UiStatus v-if="!row.active" kind="warning">{{ t('people.disabled') }}</UiStatus>
      </template>
      <template #actions="{ row }">
        <span v-if="row.id === session.account?.id" class="muted">{{ t('people.you') }}</span>
        <UiButton v-else :aria-label="t('people.manage_one', { name: row.username })" @click="manage(row)">
          {{ t('people.manage') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiDialog
    :open="inviting"
    :title="t('people.invite')"
    :text="t('people.invite_text')"
    @update:open="showInvitation(false)"
  >
    <template v-if="address">
      <UiSecret :label="t('people.link')" :value="address" />
      <div>
        <UiButton variant="primary" @click="showInvitation(false)">{{ t('people.copied') }}</UiButton>
      </div>
    </template>
    <UiForm
      v-else
      :submit="t('people.create_link')"
      :busy="invitation.busy.value"
      :error="invitation.error.value"
      @submit="invite"
    >
      <UiSelect v-model="role" :label="t('people.role')" :options="roles" />
      <p class="muted">{{ t(`roles.${role}_text`) }}</p>
    </UiForm>
  </UiDialog>

  <UiSection v-if="links.length" :title="t('people.pending')" :text="t('people.pending_text')">
    <UiRows :rows="links" empty="">
      <template #default="{ row }">
        <strong>{{ nameOf(row) }}</strong>
        <span class="muted">{{ t('people.until', { date: moment(row.expires_at) }) }}</span>
      </template>
      <template #actions="{ row }">
        <UiButton @click="ask(row)">{{ t('common.revoke') }}</UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiDialog
    :open="!!managed"
    :title="managed?.username ?? ''"
    :text="question && t(question.text)"
    @update:open="manage()"
  >
    <template v-if="managed && !question">
      <UiForm
        :submit="t('people.change_role')"
        variant="secondary"
        :busy="change.busy.value"
        :error="change.error.value"
        @submit="update({ role: newRole })"
      >
        <UiSelect v-model="newRole" :label="t('people.role')" :options="roles" />
        <p class="muted">{{ t(`roles.${newRole}_text`) }}</p>
      </UiForm>
      <UiSecret v-if="passwordLink" :label="t('people.password_link')" :value="passwordLink" />
      <div class="more">
        <UiButton v-if="!passwordLink" @click="makePasswordLink">{{ t('people.new_password') }}</UiButton>
        <UiButton v-if="managed.two_step" @click="consider('two_step')">{{ t('two_step.turn_off') }}</UiButton>
        <UiButton @click="managed.active ? consider('disable') : update({ active: true })">
          {{ t(managed.active ? 'people.disable' : 'people.enable') }}
        </UiButton>
        <UiButton v-if="!managed.active" @click="takeData">{{ t('people.data') }}</UiButton>
        <UiButton variant="danger" @click="consider('delete')">{{ t('people.delete') }}</UiButton>
      </div>
    </template>
    <UiNotice v-if="question && change.error.value" kind="danger">
      {{ t(`errors.${change.error.value}`) }}
    </UiNotice>
    <template v-if="question" #actions>
      <UiButton @click="consider()">{{ t('common.cancel') }}</UiButton>
      <UiButton variant="danger" :busy="change.busy.value" @click="question.act">{{ t(question.action) }}</UiButton>
    </template>
  </UiDialog>

  <UiConfirm
    :open="!!condemned"
    :title="t('people.revoke_title')"
    :text="[condemned && `${nameOf(condemned)}.`, t('people.revoke_text')].filter(Boolean).join(' ')"
    :action="t('common.revoke')"
    :busy="removal.busy.value"
    :error="removal.error.value"
    @update:open="ask()"
    @confirm="withdraw"
  />
</template>

<style scoped>
.more {
  display: grid;
  gap: var(--space-2);
}

@media (width >= 40rem) {
  .more {
    display: flex;
    flex-wrap: wrap;
  }
}
</style>
