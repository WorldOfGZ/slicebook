<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Share, unwrap } from '@/api/client';
import { useDates } from '@/i18n/format';

import UiButton from './UiButton.vue';
import UiNotice from './UiNotice.vue';
import UiRows from './UiRows.vue';

/** Public links, with what is needed to recognise those that can go. */
defineProps<{ shares: Share[]; withProject?: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { day } = useDates();
const { busy, error, run } = useAction();

const titleOf = ({ file_name: name, number }: Share) =>
  name ? t('files.name_version', { name, number }) : t('shares.project');

function describe(share: Share): string {
  const { downloads, max_downloads: max } = share;
  return [
    t('shares.created', { date: day(share.created_at) }),
    !share.works
      ? t('shares.dead')
      : share.expires_at
        ? t('shares.until', { date: day(share.expires_at) })
        : t('shares.lasting'),
    share.has_password && t('shares.protected'),
    max ? t('shares.downloads_of', { n: downloads, max }) : t('shares.downloads', downloads),
  ]
    .filter(Boolean)
    .join(', ');
}

async function revoke(share: Share): Promise<void> {
  const params = { path: { project_id: share.project_id, share_id: share.id } };
  const done = await run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/shares/{share_id}', { params })),
  );
  if (done) emit('changed');
}
</script>

<template>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <UiRows :rows="shares" :empty="t('shares.empty')">
    <template #default="{ row }">
      <RouterLink v-if="withProject" :to="`/projects/${row.project_id}`">{{ row.project }}</RouterLink>
      <strong>{{ row.name || titleOf(row) }}</strong>
      <span v-if="row.name" class="muted">{{ titleOf(row) }}</span>
      <span class="muted">{{ describe(row) }}</span>
    </template>
    <template #actions="{ row }">
      <UiButton
        :busy="busy"
        :aria-label="t('shares.revoke_one', { name: row.name || titleOf(row) })"
        @click="revoke(row)"
      >
        {{ t('shares.revoke') }}
      </UiButton>
    </template>
  </UiRows>
</template>
