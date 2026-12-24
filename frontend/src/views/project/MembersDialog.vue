<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type Member, type Project, PROJECT_ROLES, type ProjectRole, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useSession } from '@/stores/session';

/** Who can see a project. Its owners decide. */
const props = defineProps<{ project: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ changed: [project: Project] }>();
const { t } = useI18n();
const router = useRouter();
const session = useSession();
const change = useAction();
const addition = useAction();

const username = ref('');
const role = ref<ProjectRole>('viewer');
const isOwner = computed(() => props.project.role === 'owner');
const roles = computed(() =>
  PROJECT_ROLES.map((value) => ({ value, label: t(`members.${value}`) })),
);
const params = computed(() => ({ path: { project_id: props.project.id } }));

/** What takes rights away, and waits for an answer. */
const asked = ref<{ member: Member; what: 'take_out' | 'leave' | 'step_down'; role?: ProjectRole }>();
/** The role chosen in a list, until it is given or refused. The list then shows the one that holds. */
const chosen = ref<{ id: string; role: ProjectRole }>();
function ask(question?: typeof asked.value): void {
  change.error.value = undefined;
  if (!question) chosen.value = undefined;
  asked.value = question;
}

watch(open, () => {
  username.value = '';
  ask();
  addition.error.value = undefined;
});

async function set(name: string, given: ProjectRole): Promise<void> {
  const body = { username: name, role: given };
  const request = api.PUT('/api/v1/projects/{project_id}/members', { params: params.value, body });
  emit('changed', await unwrap(request));
}

async function add(): Promise<void> {
  if (await addition.run(() => set(username.value, role.value))) username.value = '';
}

const isMe = (member: Member) => member.user_id === session.account?.id;

/** Applied at once, unless one could not take it back. */
async function give(member: Member, role: ProjectRole): Promise<void> {
  chosen.value = { id: member.user_id, role };
  if (isMe(member) && !session.isAdmin) return ask({ member, what: 'step_down', role });
  await change.run(() => set(member.username, role));
  chosen.value = undefined;
}

async function confirm(): Promise<void> {
  const { member, role } = asked.value ?? {};
  if (!member) return;
  if (await change.run(() => (role ? set(member.username, role) : remove(member)))) ask();
}

async function remove(member: Member): Promise<void> {
  const path = { ...params.value.path, user_id: member.user_id };
  await unwrap(api.DELETE('/api/v1/projects/{project_id}/members/{user_id}', { params: { path } }));
  if (isMe(member) && !session.isAdmin) {
    await router.replace('/projects');
    return;
  }
  const request = api.GET('/api/v1/projects/{project_id}', { params: params.value });
  emit('changed', await unwrap(request));
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('members.title')" :text="t('members.text')">
    <UiNotice v-if="change.error.value && !asked" kind="danger">{{ t(`errors.${change.error.value}`) }}</UiNotice>
    <ul>
      <li v-for="member in project.members" :key="member.user_id">
        <strong>{{ member.username }}</strong>
        <UiSelect
          v-if="isOwner"
          :model-value="chosen?.id === member.user_id ? chosen.role : member.role"
          :label="t('members.role_of', { name: member.username })"
          :options="roles"
          bare
          @update:model-value="give(member, $event)"
        />
        <span v-else class="muted">{{ t(`members.${member.role}`) }}</span>
        <UiButton
          v-if="isOwner || isMe(member)"
          :aria-label="t('members.remove', { name: member.username })"
          @click="ask({ member, what: isMe(member) ? 'leave' : 'take_out' })"
        >
          {{ t(isMe(member) ? 'members.leave' : 'members.take_out') }}
        </UiButton>
      </li>
    </ul>
    <UiForm
      v-if="isOwner"
      :submit="t('members.add')"
      :busy="addition.busy.value"
      :error="addition.error.value"
      @submit="add"
    >
      <UiField
        v-model="username"
        :label="t('members.username')"
        :hint="t('members.username_hint')"
        maxlength="64"
        required
        autocomplete="off"
        autocapitalize="none"
        spellcheck="false"
      />
      <UiSelect v-model="role" :label="t('members.role')" :options="roles" />
    </UiForm>
  </UiDialog>
  <UiConfirm
    :open="!!asked"
    :title="t(`members.${asked?.what ?? 'leave'}_title`, { name: asked?.member.username })"
    :text="t(asked?.what === 'leave' && session.isAdmin ? 'members.leave_admin' : `members.${asked?.what ?? 'leave'}_text`)"
    :action="t(`members.${asked?.what ?? 'leave'}`)"
    :busy="change.busy.value"
    :error="change.error.value"
    @update:open="ask()"
    @confirm="confirm"
  />
</template>

<style scoped>
ul {
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  --button-side: var(--space-4);

  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li strong {
  flex: 1 1 6rem;
  min-width: 0;
}
</style>
