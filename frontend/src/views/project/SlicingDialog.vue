<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Details } from '@/api/client';
import FileName from '@/components/FileName.vue';
import UiDialog from '@/components/UiDialog.vue';

import { useSlicing } from './slicing';

/** Every setting that Slicebook knows of a sliced file, and what departs from its profile. */
const props = defineProps<{ details: Details; file: string }>();
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { groups, between } = useSlicing();

const its = computed(() => props.details.slicing);
const shown = computed(() => groups(props.details));
const marked = computed(() => new Set(its.value?.changed));
/** Kept as the slicer writes them: nobody could translate hundreds of them. */
const raw = computed(() => [
  ...(Object.keys(its.value?.others ?? {}).length
    ? [{ title: t('slicing.others'), about: '', settings: its.value?.others }]
    : []),
  ...(its.value?.objects ?? []).map((one) => ({
    title: t('slicing.objects'),
    about: [one.names.join(', '), between(one)].filter(Boolean).join(', '),
    settings: one.settings,
  })),
]);
</script>

<template>
  <UiDialog v-model:open="open" :title="t('slicing.title')" :text="file" wide>
    <div v-if="its?.profile || its?.partial" class="profile">
      <template v-if="its.profile">
        <span class="muted">{{ t('slicing.profile') }}</span>
        <strong>{{ its.profile }}</strong>
      </template>
      <span v-if="its.based_on" class="muted">{{ t('slicing.based_on', { name: its.based_on }) }}</span>
      <span v-if="its.changed.length" class="muted">{{ t('slicing.departs') }}</span>
      <span v-if="its.partial" class="muted">{{ t('slicing.partial') }}</span>
    </div>
    <div class="groups">
      <section v-for="{ title, settings } in shown" :key="title" :aria-label="title">
        <h3>{{ title }}</h3>
        <dl>
          <div v-for="({ subject, name, parts, more }, index) in settings" :key="index">
            <dt>{{ name }}</dt>
            <dd>
              <template v-if="marked.has(subject)"><span class="mark">{{ t('slicing.marked') }}</span>{{ ' ' }}</template>{{ parts.join(', ') }}
              <span v-if="more" class="more">{{ more }}</span>
            </dd>
          </div>
        </dl>
      </section>
    </div>
    <section v-for="({ title, about, settings }, index) in raw" :key="index" :aria-label="about || title">
      <h3>{{ title }}</h3>
      <p v-if="about" class="muted">{{ about }}</p>
      <dl>
        <div v-for="(value, name) in settings" :key="name">
          <dt class="raw"><code><FileName :name="String(name)" /></code></dt>
          <dd :class="{ long: value === null }">{{ value ?? t('slicing.not_shown') }}</dd>
        </div>
      </dl>
    </section>
  </UiDialog>
</template>

<style scoped>
.profile {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  overflow-wrap: anywhere;
}

.muted,
dl {
  font-size: var(--text-sm);
}

strong {
  font-weight: var(--weight-strong);
}

section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
}

.groups section {
  break-inside: avoid;
}

@media (width >= 40rem) {
  .groups {
    columns: 2;
    column-gap: var(--space-10);
  }
}

h3 {
  font-size: var(--text-sm);
}

dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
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

.more {
  display: block;
}

.more,
.long {
  color: var(--text-muted);
  font-weight: normal;
}

.mark {
  display: inline-block;
  margin-right: var(--space-1);
  padding-inline: var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--text);
  color: var(--surface-raised);
  font-size: var(--text-xs);
}
</style>
