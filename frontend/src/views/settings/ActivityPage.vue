<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { type Activity, api, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates } from '@/i18n/format';

const PAGE = 50;

const { t, te } = useI18n();
const { moment } = useDates();
const { busy, error, run } = useAction();
const entries = ref<Activity[]>([]);
const more = ref(false);

async function load(): Promise<void> {
  await run(async () => {
    const query = { before: entries.value.at(-1)?.id, limit: PAGE };
    const page = await unwrap(api.GET('/api/v1/activity', { params: { query } }));
    entries.value.push(...page);
    more.value = page.length === PAGE;
  });
}
void load();

function describe({ actor, target, detail, address }: Activity): string {
  const known = detail && te(`activity.details.${detail}`) ? t(`activity.details.${detail}`) : detail;
  return [
    actor ?? t('activity.nobody'),
    target && t('activity.target', { name: target }),
    known,
    address,
  ]
    .filter(Boolean)
    .join(', ');
}
</script>

<template>
  <UiSection :title="t('settings.activity')" :text="t('activity.text')">
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <UiRows :rows="entries" empty="">
      <template #default="{ row }">
        <strong>{{ t(`activity.actions.${row.action}`) }}</strong>
        <span class="muted">{{ describe(row) }}</span>
      </template>
      <template #actions="{ row }">
        <time class="muted" :datetime="row.created_at">{{ moment(row.created_at) }}</time>
      </template>
    </UiRows>
    <div v-if="more">
      <UiButton :busy="busy" @click="load">{{ t('activity.older') }}</UiButton>
    </div>
  </UiSection>
</template>
