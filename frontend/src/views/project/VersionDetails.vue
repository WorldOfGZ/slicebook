<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Project, Version } from '@/api/client';
import CostDialog from '@/components/CostDialog.vue';
import HelpTip from '@/components/HelpTip.vue';
import type { Difference, Shown } from '@/components/ObjectViewer.vue';
import { useDates, useMeasures, useSizes } from '@/i18n/format';

import { addsUp, useComplete } from './complete';
import { type Chosen, madeFrom, totals } from './files';
import SlicingCard from './SlicingCard.vue';
import SlicingChanges from './SlicingChanges.vue';

/** What is known about a version, or what changed since an older one. */
const props = defineProps<{
  project: Project;
  chosen: Chosen;
  since?: Version;
  difference?: Difference;
  /** Measured on the object on screen, before the server knows it. */
  shape?: Shown['shape'];
}>();
/** Asks for what the whole object takes. */
const emit = defineEmits<{ complete: [] }>();
const { t } = useI18n();
const { moment } = useDates();
const size = useSizes();
const { size: dimensions, volume, millimetres, grams, duration, money } = useMeasures();

const version = computed(() => props.chosen.version);
const twin = computed(() =>
  props.chosen.file.versions.find(
    ({ sha256, number }) => sha256 === version.value.sha256 && number !== version.value.number,
  ),
);

type Text = string | false | null | undefined;
interface Row {
  name: string;
  value: string;
  /** Before the change. */
  old?: string;
  /** Leads to where it comes from. */
  link?: { text: string; act: () => void };
}
const row = (name: string, value: Text): Row[] =>
  value ? [{ name: t(`files.${name}`), value }] : [];

const uses = computed(() =>
  madeFrom(props.project, props.chosen)
    .map(({ file: { name }, version: { number } }) => t('files.name_version', { name, number }))
    .join(', '),
);
/** The cost, then the price for those who sell. The last of them leads to the details. */
const pricing = ref(false);
const priced = computed<Row[]>(() => {
  const { cost } = version.value;
  if (!cost) return [];
  const rows = [
    ...row('cost', money(cost.total, cost.currency)),
    ...row('price', cost.sale && money(cost.sale.price, cost.currency)),
  ];
  const explained = Object.keys(cost.parts).length > 0;
  const link = { text: t('cost.see'), act: () => void (pricing.value = true) };
  return rows.map((one, at) => (explained && at === rows.length - 1 ? { ...one, link } : one));
});
/** What the object takes with all its parts, under what this file does. */
const { complete, price, all } = useComplete(() => props.project);
const whole = computed<Row[]>(() => {
  const worth = addsUp(props.project);
  if (props.chosen.file.role !== 'sliced' || !(worth || props.project.role !== 'viewer')) return [];
  const cost = worth && price(complete.value.total);
  const name = t(cost ? 'complete.cost' : 'complete.row');
  return [{ name, value: cost || (worth ? all.value : ''), link: { text: t('complete.see'), act: () => emit('complete') } }];
});
const title = computed(() => t('files.name_version', { name: props.chosen.file.name, number: version.value.number }));
/** What matters of the print, then the rest. */
const print = computed<Row[]>(() => {
  const { details } = version.value;
  const { seconds, grams: weight } = totals(version.value);
  const shape = props.shape ?? version.value.shape;
  return [
    ...row('dimensions', shape && dimensions(shape)),
    ...row('volume', shape && volume(shape.volume)),
    ...row('time', !!seconds && duration(seconds)),
    ...row('weight', !!weight && grams(weight)),
    ...priced.value,
    ...whole.value,
    ...row('printer', details?.printer),
  ];
});
const rest = computed<Row[]>(() => {
  const { details, author, size: bytes, created_at, sent_as } = version.value;
  return [
    ...row('layer_height', !details?.slicing && !!details?.layer_height && millimetres(details.layer_height)),
    ...row('slicer', details?.slicer),
    ...row('program', details?.program),
    ...row('variant', details?.variant),
    ...row('material', details?.material),
    ...row('mass', !!details?.mass && grams(details.mass)),
    ...row('used_in', uses.value),
    ...row('role', t(`files.role_${props.chosen.file.role}`)),
    ...row('size', size(bytes)),
    ...row('sent', moment(created_at)),
    ...row('sent_as', sent_as),
    ...row('sender', props.project.members.length > 1 && author),
    ...row('content', !!twin.value && t('files.same_as', { number: twin.value.number })),
  ];
});

/** Both versions, when their settings can be compared. */
const settings = computed(() => {
  const old = props.since;
  const [details, previous] = [version.value.details, old?.details];
  return old && details?.slicing && previous?.slicing && { since: old.number, details, previous };
});

/** Two values, or a single "unchanged". */
function change(name: string, now: Text, then: Text): Row[] {
  if (now === then) return row(name, now && t('files.unchanged'));
  return [{ name: t(`files.${name}`), value: now || '-', old: then || '-' }];
}

const changed = computed<Row[]>(() => {
  const old = props.since;
  if (!old) return [];
  const [now, then] = [totals(version.value), totals(old)];
  const [details, previous] = [version.value.details, old.details];
  const { difference } = props;
  const layer = (of: typeof details) => !!of?.layer_height && millimetres(of.layer_height);
  const time = ({ seconds }: typeof now) => !!seconds && duration(seconds);
  const costing = ({ cost }: typeof old) => !!cost && money(cost.total, cost.currency);
  const weight = ({ grams: value }: typeof now) => !!value && grams(value);
  return [
    ...(difference
      ? [
          ...change('volume', volume(difference.after.volume), volume(difference.before.volume)),
          ...change('dimensions', dimensions(difference.after), dimensions(difference.before)),
        ]
      : []),
    ...change('time', time(now), time(then)),
    ...change('weight', weight(now), weight(then)),
    ...change('cost', costing(version.value), costing(old)),
    ...change('printer', details?.printer ?? false, previous?.printer ?? false),
    ...(settings.value ? [] : change('layer_height', layer(details), layer(previous))),
    ...change('size', size(version.value.size), size(old.size)),
  ];
});

/** In two lists when the settings of the print stand between them. */
const lists = computed<Row[][]>(() => {
  if (props.since) return [changed.value];
  return version.value.details?.slicing ? [print.value, rest.value] : [[...print.value, ...rest.value]];
});

const variants = computed(() => version.value.details?.variants ?? []);
const personal = computed(() =>
  (version.value.details?.personal ?? []).map((kind) => t(`personal.${kind}`)).join(', '),
);
</script>

<template>
  <div class="details">
    <template v-for="(rows, at) in lists" :key="at">
      <SlicingCard v-if="at && version.details" :details="version.details" :file="title" />
      <dl v-if="rows.length || at === lists.length - 1">
        <template v-if="since && difference">
          <div>
            <dt><span class="mark added" />{{ t('files.added') }}</dt>
            <dd>{{ volume(difference.added) }}</dd>
          </div>
          <div>
            <dt><span class="mark removed" />{{ t('files.removed') }}</dt>
            <dd>{{ volume(difference.removed) }}</dd>
          </div>
        </template>
        <div v-for="{ name, value, old, link } in rows" :key="name">
          <dt>{{ name }}</dt>
          <dd>
            <template v-if="old"><span class="old">{{ old }}</span>{{ ' ' }}<span aria-hidden="true">{{ t('files.arrow') }}</span>{{ ' ' }}</template>{{ value }}
            <button v-if="link" type="button" @click="link.act">{{ link.text }}</button>
          </dd>
        </div>
        <template v-if="!since && at === lists.length - 1">
          <slot />
          <div>
            <dt>{{ t('files.hash') }}</dt>
            <dd><code>{{ version.sha256 }}</code></dd>
          </div>
        </template>
      </dl>
    </template>
    <SlicingChanges
      v-if="settings"
      v-bind="settings"
      :project-id="project.id"
      :file-id="chosen.file.id"
      :number="version.number"
    />
    <details v-if="variants.length && !since">
      <summary>{{ t('files.variants', { n: variants.length }) }}</summary>
      <ul><li v-for="name in variants" :key="name">{{ name }}</li></ul>
    </details>
    <p v-if="version.analysis === 'pending'" class="muted">{{ t('files.reading') }}</p>
    <p v-if="version.analysis === 'failed'" class="muted">{{ t('files.unreadable') }}</p>
    <p v-if="version.analysis === 'away'" class="muted">{{ t('files.away') }}</p>
    <p v-if="personal && !since" class="personal">
      <span>{{ t('personal.contains', { list: personal }) }}</span>
      <HelpTip :topic="chosen.file.cleaned ? 'personal' : 'personal_stays'" :subject="t('personal.title')" />
    </p>
    <CostDialog
      v-if="version.cost"
      v-model:open="pricing"
      :cost="version.cost"
      :file="title"
    />
  </div>
</template>

<style scoped>
.details {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
}

dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
  margin: 0;
}

dl,
details,
.muted,
.personal {
  font-size: var(--text-sm);
}

ul {
  margin: var(--space-2) 0 0;
  padding-left: var(--space-6);
}

/* A name stands on the first line of a value that has several. */
dl :deep(> div) {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-4);
}

dl :deep(dt) {
  display: flex;
  flex: none;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-muted);
}

dl :deep(dd) {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  overflow-wrap: anywhere;
  font-weight: var(--weight-strong);
  text-align: right;
  text-overflow: ellipsis;
}

/* Those of the slot have the same */
dl :deep(dd button) {
  min-height: 1.75rem;
  padding: 0;
  border: 0;
  background: none;
  font-weight: inherit;
  text-align: right;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

dl :deep(dd button:disabled) {
  text-decoration: none;
  cursor: default;
}

dd > button {
  display: block;
  margin-left: auto;
}

.old {
  color: var(--text-muted);
  font-weight: normal;
  text-decoration: line-through;
}

code {
  font-family: var(--font-mono);
  font-weight: normal;
  white-space: nowrap;
  user-select: all;
}

.mark {
  width: 0.875rem;
  height: 0.875rem;
  border: 1px solid var(--change);
  border-radius: 3px;
}

.added {
  background: var(--change);
}

.removed {
  background: var(--change-removed);
}

.personal {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-muted);
}
</style>
