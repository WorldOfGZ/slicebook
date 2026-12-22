<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type TrashItem, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import { useDates, useSizes } from '@/i18n/format';

/** What was deleted and can come back, until the server erases it. */
const { t } = useI18n();
const { day } = useDates();
const size = useSizes();
const router = useRouter();
const list = useAction();
const removal = useAction();

const items = ref<TrashItem[]>();
/** What is about to be erased: one thing, or everything. */
const condemned = ref<TrashItem | 'all'>();
const one = computed(() => (condemned.value === 'all' ? undefined : condemned.value));

const load = () =>
  list.run(async () => {
    items.value = await unwrap(api.GET('/api/v1/trash'));
  });
void load();

const pathOf = (item: TrashItem) => ({ params: { path: { entry_id: item.id } } });

async function restore(item: TrashItem): Promise<void> {
  await list.run(async () => {
    const back = await unwrap(api.POST('/api/v1/trash/{entry_id}/restore', pathOf(item)));
    await router.push(`/projects/${back.project_id}`);
  });
}

function ask(what?: TrashItem | 'all'): void {
  removal.error.value = undefined;
  condemned.value = what;
}

async function erase(): Promise<void> {
  const done = await removal.run(() =>
    unwrap(
      one.value
        ? api.DELETE('/api/v1/trash/{entry_id}', pathOf(one.value))
        : api.DELETE('/api/v1/trash'),
    ),
  );
  if (!done) return;
  ask();
  await load();
}

const nameOf = (item: TrashItem) =>
  [item.title, item.printed_at && day(item.printed_at)].filter(Boolean).join(', ');

function describe(item: TrashItem): string {
  const kind = item.project
    ? t('trash.in_project', { kind: t(`trash.${item.kind}`), project: item.project })
    : t(`trash.${item.kind}`);
  return item.size ? [kind, size(item.size)].join(', ') : kind;
}
</script>

<template>
  <header>
    <RouterLink to="/projects"><UiIcon name="back" />{{ t('library.title') }}</RouterLink>
    <h1>{{ t('trash.title') }}</h1>
  </header>
  <UiNotice v-if="list.error.value" kind="danger">{{ t(`errors.${list.error.value}`) }}</UiNotice>
  <UiEmpty v-if="items?.length === 0" :title="t('trash.empty')" :text="t('trash.empty_text')" />
  <div v-else-if="items" class="content">
    <UiRows :rows="items" empty="">
      <template #default="{ row }">
        <strong>{{ nameOf(row) }}</strong>
        <span class="muted">{{ describe(row) }}</span>
        <span class="muted">{{ t('trash.dates', { deleted: day(row.deleted_at), erased: day(row.erased_at) }) }}</span>
      </template>
      <template #actions="{ row }">
        <UiButton
          :busy="list.busy.value"
          :aria-label="t('common.action_on', { action: t('trash.restore'), subject: nameOf(row) })"
          @click="restore(row)"
        >
          {{ t('trash.restore') }}
        </UiButton>
        <UiButton
          variant="danger-quiet"
          :aria-label="t('common.action_on', { action: t('trash.erase'), subject: nameOf(row) })"
          @click="ask(row)"
        >
          {{ t('trash.erase') }}
        </UiButton>
      </template>
    </UiRows>
    <UiButton variant="danger-quiet" @click="ask('all')">{{ t('trash.erase_all') }}</UiButton>
  </div>

  <UiConfirm
    :open="!!condemned"
    :title="one ? t('trash.erase_title', { title: nameOf(one) }) : t('trash.erase_all_title')"
    :text="t('trash.erase_text')"
    :action="t(one ? 'trash.erase' : 'trash.erase_all')"
    :busy="removal.busy.value"
    :error="removal.error.value"
    @update:open="ask()"
    @confirm="erase"
  />
</template>

<style scoped>
header a {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: var(--touch);
  text-decoration: none;
}

.content {
  display: grid;
  gap: var(--space-4);
}

.content > .button {
  justify-self: start;
  margin-left: calc(var(--space-6) * -1);
}

@media (width < 112rem) {
  .content {
    max-width: 44rem;
  }
}
</style>
