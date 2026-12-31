<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Losses, type PoorerFile, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import UiStatus from '@/components/UiStatus.vue';

/** The files that say less since an update had them read again (docs/adr/0055). */
const PATH = '/api/v1/library/losses';

const { t, n } = useI18n();
const { busy, error, run } = useAction();
const found = ref<Losses>();
const rows = computed(() => (found.value?.files ?? []).map((one) => ({ ...one, id: `${one.file_id}/${one.number}` })));
const count = computed(() => rows.value.length + (found.value?.more ?? 0));

/** Files are read by the server, whoever looks: ask again until none is left. */
const PACE = 2000;
let again = 0;
function follow(now: Losses): void {
  clearTimeout(again);
  found.value = now;
  if (now.pending) again = window.setTimeout(look, PACE);
}
const look = () => run(async () => follow(await unwrap(api.GET(PATH))));
onBeforeUnmount(() => clearTimeout(again));
void look();

const readAgain = () => run(async () => follow(await unwrap(api.POST(PATH))));

const asking = ref(false);
const emptying = useAction();
async function empty(): Promise<void> {
  const done = await emptying.run(async () => follow(await unwrap(api.DELETE(PATH))));
  if (done) asking.value = false;
}
const menu = computed(() => [{ label: t('losses.empty'), act: () => (asking.value = true) }]);

/** Each thing once, with its plates. Only a 3MF has several: elsewhere, the number would make one wonder. */
function missing({ file, lost }: PoorerFile): string {
  const several = /\.3mf$/i.test(file);
  return [...new Set(lost.map(({ what }) => what))]
    .map((what) => {
      const name = t(`losses.${what}`);
      const plates = lost.flatMap((one) => (one.what === what && one.plate ? [one.plate] : []));
      return several && plates.length ? t('losses.on_plate', { what: name, numbers: plates.join(', ') }, plates.length) : name;
    })
    .join(', ');
}
</script>

<template>
  <UiSection :title="t('losses.title')" :text="t('losses.text')">
    <template v-if="count" #menu><UiMenu :label="t('losses.menu')" :items="menu" /></template>
    <template v-if="count" #action>
      <UiButton :busy="busy" :disabled="!!found?.pending" @click="readAgain">{{ t('losses.again') }}</UiButton>
    </template>
    <UiNotice v-if="error" kind="danger" role="alert">{{ t(`errors.${error}`) }}</UiNotice>
    <div v-if="found" role="status">
      <UiStatus v-if="count" kind="warning">{{ t('losses.some', { n: n(count) }, count) }}</UiStatus>
      <UiStatus v-else-if="!found.pending" kind="success">{{ t('losses.none') }}</UiStatus>
      <p v-if="found.pending" class="muted">{{ t('losses.pending', { n: n(found.pending) }, found.pending) }}</p>
    </div>
    <template v-if="count">
      <I18nT keypath="losses.why" tag="p" scope="global">
        <template #logs><RouterLink to="/settings/logs">{{ t('losses.logs') }}</RouterLink></template>
      </I18nT>
      <UiRows :rows="rows" empty="">
        <template #default="{ row }">
          <strong class="file">{{ t('files.name_version', { name: row.file, number: row.number }) }}</strong>
          <span>{{ t('losses.missing', { what: missing(row) }) }}</span>
          <RouterLink :to="{ path: `/projects/${row.project_id}`, query: { file: row.file_id } }">{{ row.project }}</RouterLink>
        </template>
      </UiRows>
      <p v-if="found?.more" class="muted">{{ t('losses.more', { n: n(found.more) }) }}</p>
    </template>
  </UiSection>
  <UiConfirm
    v-model:open="asking"
    :title="t('losses.empty')"
    :text="t('losses.empty_text')"
    :action="t('losses.empty')"
    :busy="emptying.busy.value"
    :error="emptying.error.value"
    @confirm="empty"
  />
</template>

<style scoped>
.file {
  overflow-wrap: anywhere;
}

.muted {
  font-size: var(--text-sm);
}
</style>
