<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type Comparison, type Details, type SettingChange, unwrap } from '@/api/client';
import FileName from '@/components/FileName.vue';

import ChangeList from './ChangeList.vue';
import { useSlicing } from './slicing';

/** The settings that are not the same in two versions of a file, and only those. */
const props = defineProps<{
  projectId: string;
  fileId: string;
  number: number;
  since: number;
  details: Details;
  previous: Details;
  /** Among other changes, which have a title already. */
  bare?: boolean;
}>();
const { t } = useI18n();
const { changes, between } = useSlicing();

const rows = computed(() => changes(props.details, props.previous));

/** Those that Slicebook has no word for are read in both files, when someone looks. */
const compared = ref<Comparison>();
const reading = ref(false);
watch(
  () => [props.projectId, props.fileId, props.number, props.since] as const,
  async ([project_id, file_id, number, since], _, onCleanup) => {
    let late = false;
    onCleanup(() => (late = true));
    compared.value = undefined;
    reading.value = true;
    const found = await unwrap(
      api.GET('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/settings', {
        params: { path: { project_id, file_id, number }, query: { since } },
      }),
    ).catch(() => undefined);
    if (late) return;
    compared.value = found;
    reading.value = false;
  },
  { immediate: true },
);

const others = computed<SettingChange[]>(() => {
  const said = new Set(rows.value.map(({ subject }) => subject));
  return compared.value?.changes.filter(({ subject }) => !subject || !said.has(subject)) ?? [];
});
/** One object, or a part of its height. */
const whose = ({ object, bottom, top }: SettingChange) => {
  const heights = between({ bottom, top });
  return object ? t('slicing.of_object', { object: heights ? `${object}, ${heights}` : object }) : heights;
};
/** Some files only say what was changed from their profile. */
const nothing = computed(() => (compared.value?.partial ? t('slicing.as_profile') : '-'));
const count = computed(() => others.value.length + (compared.value?.more ?? 0));
const conclusion = computed(() => {
  if (reading.value) return t('slicing.reading');
  if (!compared.value?.comparable) return t('slicing.not_compared');
  if (count.value) return '';
  return t(rows.value.length ? 'slicing.same_rest' : 'slicing.same_all');
});
</script>

<template>
  <component :is="bare ? 'div' : 'section'" class="changes" :aria-label="bare ? undefined : t('slicing.changes')">
    <h3 v-if="!bare && (rows.length || count)">{{ t('slicing.changes') }}</h3>
    <ChangeList :rows="rows" />
    <details v-if="count" :open="!rows.length">
      <summary>{{ t(rows.length ? 'slicing.more_changes' : 'slicing.only_others', count) }}</summary>
      <dl>
        <div v-for="(change, index) in others" :key="index">
          <dt class="raw"><code><FileName :name="change.name" /></code>{{ ' ' }}{{ whose(change) }}</dt>
          <dd v-if="change.before === null && change.after === null" class="long">{{ t('slicing.not_shown') }}</dd>
          <dd v-else><span class="old">{{ change.before === '' ? nothing : (change.before ?? '-') }}</span>{{ ' ' }}<span aria-hidden="true">{{ t('files.arrow') }}</span>{{ ' ' }}{{ change.after === '' ? nothing : (change.after ?? '-') }}</dd>
        </div>
      </dl>
      <p v-if="compared?.more">{{ t('slicing.more_left', { n: compared.more }) }}</p>
    </details>
    <p class="muted" role="status">{{ conclusion }}</p>
  </component>
</template>

<style scoped>
.changes,
dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
}

.changes {
  font-size: var(--text-sm);
}

h3 {
  font-size: var(--text-md);
}

dl {
  margin: 0;
}

dl > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-4);
}

dt {
  flex: none;
  color: var(--text-muted);
}

/* Some are longer than a phone is wide: the value first takes the place that it needs. */
.raw {
  flex: 1 1 0;
  min-width: 0;
}

.raw + dd {
  max-width: 60%;
}

code {
  font-family: var(--font-mono);
}

dd {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  font-weight: var(--weight-strong);
  text-align: right;
}

.old,
.long {
  color: var(--text-muted);
  font-weight: normal;
}

.old {
  text-decoration: line-through;
}

details dl {
  margin-top: var(--space-2);
}

details p {
  margin-top: var(--space-2);
}

[role='status']:empty {
  display: none;
}
</style>
