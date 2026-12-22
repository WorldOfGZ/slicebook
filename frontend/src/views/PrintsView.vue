<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Print, PRINT_RESULTS, type PrintInProject, unwrap } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSelect from '@/components/UiSelect.vue';

/** Everything that was written down, whatever the project. */
const PAGE = 50;

const { t } = useI18n();
const { busy, error, run } = useAction();
const prints = ref<PrintInProject[]>();
const more = ref(false);
const result = ref<Print['result'] | 'all'>('all');
const results = computed(() =>
  (['all', ...PRINT_RESULTS] as const).map((value) => ({ value, label: t(`prints.${value}`) })),
);

async function load(next = false): Promise<void> {
  const known = next ? (prints.value ?? []) : [];
  const query = {
    limit: PAGE,
    before: known.at(-1)?.print.printed_at,
    result: result.value === 'all' ? undefined : result.value,
  };
  await run(async () => {
    const found = await unwrap(api.GET('/api/v1/prints', { params: { query } }));
    prints.value = [...known, ...found];
    more.value = found.length === PAGE;
  });
}
watch(result, () => load(), { immediate: true });
</script>

<template>
  <header>
    <h1>{{ t('prints.title') }}</h1>
    <UiSelect v-model="result" :label="t('prints.result')" :options="results" bare />
  </header>
  <p class="muted">{{ t('prints.text') }}</p>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <div v-if="prints" class="content">
    <PrintList :prints="prints" :empty="t('prints.empty')" />
    <UiButton v-if="more" :busy="busy" @click="load(true)">{{ t('activity.older') }}</UiButton>
  </div>
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.content {
  display: grid;
  gap: var(--space-4);
}

@media (width < 112rem) {
  .content {
    max-width: 44rem;
  }
}
</style>
