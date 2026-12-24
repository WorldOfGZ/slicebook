<script setup lang="ts">
import { computed, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Print, type Project, unwrap } from '@/api/client';
import CostLink from '@/components/CostLink.vue';
import { useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import { added } from './spent';

/** What one object came to, what the prints of a project cost together, and the part that gave nothing. */
const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: []; complete: [] }>();
const { t } = useI18n();
const { duration, money, together, weight } = useMeasures();
const { busy, error, run } = useAction();
const session = useSession();

/** The last one first. */
const prints = computed(() => [...props.project.prints].reverse());

const sum = (all: readonly Print[], of: (print: Print) => number | null | undefined) =>
  all.reduce((total, one) => total + (of(one) ?? 0), 0);
const spent = (all: readonly Print[]) => sum(all, ({ cost }) => cost?.total);

/** The one of today: amounts of two currencies do not add up. */
const currency = computed(() => prints.value.find(({ cost }) => cost)?.cost?.currency);
const counted = computed(() => prints.value.filter(({ cost }) => cost && cost.currency === currency.value));
const total = computed(() => spent(counted.value));
/** What all of it is made of: often the filament is not the most of it. */
const everything = computed(() => added(counted.value.flatMap(({ cost }) => cost ?? [])));
const price = (value: number) => (currency.value ? money(value, currency.value) : '');

const about = computed(() => {
  const all = counted.value;
  // A sum that lacks one of them would be wrong, and nobody would know.
  const whole = (of: (print: Print) => number | null) => (all.every((one) => of(one) !== null) ? sum(all, of) : 0);
  const [seconds, grams] = [whole((one) => one.seconds), whole((one) => one.grams)];
  const parts = [t('prints.count', all.length), seconds && duration(seconds), grams && weight(grams)].filter(Boolean);
  return parts.map((part, at) => (at < parts.length - 1 ? `${part}, ` : part));
});

/** What gave something, then what did not: the prints that failed, and of the others the objects that did. */
const shares = computed(() => {
  const lost = sum(counted.value, (one) => one.lost_cost);
  const objects = sum(counted.value, (one) => one.failed_pieces.length);
  const whole = (result: Print['result']) =>
    counted.value.filter((one) => one.result === result && !one.failed_pieces.length && one.lost_cost).length;
  const said = [
    objects && t('prints.lost_objects', objects),
    whole('partial') && t('prints.lost_partial', whole('partial')),
    whole('failed') && t('prints.lost_failed', whole('failed')),
  ];
  // Cents that were rounded one print after the other.
  const good = Math.max(0, total.value - lost);
  return [
    { lost: false, cost: good, said: t('prints.for_good') },
    { lost: true, cost: lost, said: said.filter(Boolean).join(', ') },
  ].filter(({ cost }) => cost >= 0.005);
});
/** When everything came out well, there is nothing to compare. */
const lost = computed(() => shares.value.some((one) => one.lost));

/** More names would push the prints away. */
const NAMED = 4;
/** What the first object waits for. Someone who thinks that it is complete can then see why it is not. */
const missing = computed(() => {
  const parts = props.project.made?.missing.map(({ name, file, plate }) => name ?? (plate ? t('prints.missing_plate', { file, plate }) : file));
  const names = [...new Set(parts)];
  const more = names.length - NAMED;
  return more > 1 ? t('files.objects_more', { names: names.slice(0, NAMED).join(', '), n: more }) : together(names);
});
const object = computed(() => {
  const { made, complete } = props.project;
  if (!made) return undefined;
  if (!made.objects) return { is: t('prints.complete_object', 1), worth: t('prints.none_yet'), about: t('prints.missing', { list: missing.value }) };
  if (made.each === null) return { is: t('prints.complete_object', made.objects), worth: String(made.objects), about: t('prints.unknown_cost') };
  const about = [t('prints.objects_made', made.objects), complete.hardware && t('prints.no_hardware')].filter(Boolean).join(', ');
  return { is: t('prints.each_object'), worth: money(made.each, made.currency), about };
});

const left = computed(() => prints.value.length - counted.value.length);
/** Those that were written down before anything worked costs out. Without a time nor a weight, nothing will. */
const unpriced = computed(() =>
  session.features.includes('cost_provider') ? prints.value.filter((one) => !one.cost && (one.seconds || one.grams)).length : 0,
);
const card = useTemplateRef<HTMLElement>('card');
async function priceThem(): Promise<void> {
  const params = { path: { project_id: props.project.id } };
  if (!(await run(() => unwrap(api.POST('/api/v1/projects/{project_id}/prints/costs', { params }))))) return;
  // The button goes away: who used a keyboard stays here.
  card.value?.focus({ preventScroll: true });
  emit('changed');
}
</script>

<template>
  <!-- With a single print, its line already says it. -->
  <div v-if="prints.length > 1 && (total || (editable && unpriced))" ref="card" class="spent" tabindex="-1">
    <div v-if="total" class="two">
      <p v-if="object" class="head">
        <span class="muted">{{ object.is }}</span>
        <strong>{{ object.worth }}</strong>
        <span class="muted">{{ object.about }}</span>
        <button v-if="editable && !project.made?.objects" type="button" @click="emit('complete')">{{ t('complete.see') }}</button>
      </p>
      <p class="head">
        <span class="muted">{{ t('prints.spent') }}</span>
        <strong>{{ price(total) }}</strong>
        <span class="muted"><span v-for="part in about" :key="part" class="part">{{ part }}</span></span>
        <span v-if="everything" class="see"><CostLink :cost="everything" :text="t('cost.see')" :subject="t('prints.spent')" /></span>
      </p>
    </div>
    <template v-if="lost">
      <div class="bar" aria-hidden="true">
        <span v-for="one in shares" :key="one.said" :class="{ lost: one.lost }" :style="{ flexGrow: (100 * one.cost) / total }" />
      </div>
      <ul class="two">
        <li v-for="one in shares" :key="one.said" :class="{ lost: one.lost }">
          <strong>{{ price(one.cost) }}</strong>
          <span class="muted">{{ one.said }}</span>
        </li>
      </ul>
    </template>
    <p v-if="left" class="muted">
      {{ total ? t('prints.spent_without', { n: left, currency }, left) : t('prints.without_cost', left) }}
      <button v-if="editable && unpriced" type="button" :disabled="busy" @click="priceThem">{{ t('prints.price_them') }}</button>
    </p>
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
  </div>
</template>

<style scoped>
.spent {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  padding: var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

.two {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.head {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.head strong {
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  line-height: 1.2;
}

/* A number stays with its unit. */
.part {
  display: inline-block;
  white-space: pre;
}

.bar {
  display: flex;
  gap: 2px;
  height: 0.625rem;
  overflow: hidden;
  border-radius: var(--radius-pill);
}

/* A small part stays in sight. */
.bar span {
  min-width: 0.25rem;
  flex-basis: 0;
  background: var(--text);
}

.bar .lost {
  background: var(--danger);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: 0.625rem minmax(0, 1fr);
  /* Both start at the same height, even when one of them needs a second line. */
  align-content: start;
  gap: 0 var(--space-2);
}

/* In the middle of the first line, however many there are. */
li::before {
  height: 0.625rem;
  margin-top: calc((1lh - 0.625rem) / 2);
  border-radius: 2px;
  background: currentColor;
  content: '';
}

li strong {
  font-weight: var(--weight-strong);
}

li .muted {
  grid-column: 2;
}

li.lost {
  color: var(--danger);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

/* As high as the button of the other column. */
.see {
  display: grid;
  align-content: center;
  min-height: 1.75rem;
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

button {
  justify-self: start;
  min-height: 1.75rem;
  padding: 0;
  border: 0;
  background: none;
  color: var(--text);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
  text-align: left;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

button:disabled {
  text-decoration: none;
  cursor: default;
}

.error {
  color: var(--danger);
  font-size: var(--text-sm);
}
</style>
