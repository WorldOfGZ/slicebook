<script setup lang="ts">
import { computed } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import type { Cost, FilamentLook } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useMeasures } from '@/i18n/format';
import { swatchOf } from '@/looks';
import { shortNames } from '@/spools';

/**
 * What a sliced file costs, and apart from it what it would sell for. Each amount comes with the
 * numbers that it is made of, so that anyone can check it.
 */
const props = defineProps<{ cost: Cost; file: string }>();
const open = defineModel<boolean>('open', { required: true });
const { t, te } = useI18n();
const { duration, grams, hours, money, percent, price, rate } = useMeasures();

interface Line {
  name: string;
  amount: string;
  how?: string;
  /** What it is made of, when there are several things, or one that has a colour. */
  parts?: { name?: string | null; color: string | null; look?: FilamentLook | null; amount?: string; how: string }[];
  warning?: string;
}
type Values = Record<string, string | number | false | undefined>;

const basis = computed<Record<string, number | undefined>>(() => props.cost.basis);
const at = (value?: number) => !!value && rate(value, props.cost.currency);
const share = (value?: number) => !!value && percent(value);
const lasting = (seconds?: number) => !!seconds && duration(seconds);
const amount = (value: number) => money(value, props.cost.currency);

/** Left out when one of its numbers is not known, as in what was imported. */
const how = (key: string, values: Values) =>
  Object.values(values).every(Boolean) ? t(`cost.${key}`, values as Record<string, string>) : undefined;

const known = computed(() => {
  const { printer } = props.cost;
  const { weight, time } = { weight: basis.value.grams, time: lasting(basis.value.seconds) };
  return [weight && grams(weight), time, printer && t('cost.rate_of', { printer })].filter(Boolean).join(', ');
});

/** Each filament at its own price: the one of its spool, or else where the price comes from. */
const filaments = computed(() => {
  const { filaments: found = [], currency } = props.cost;
  const spools = found.map(({ name }, id) => ({ id: String(id), name: name ?? '', brand: null }));
  const { names } = shortNames(spools.filter(({ name }) => name));
  return found.map((one, id) => ({
    name: names.get(String(id)) ?? one.material,
    color: one.color,
    look: one.look ?? null,
    // One alone costs what the line says already.
    amount: found.length > 1 ? money(one.price, currency) : undefined,
    how: [
      t('cost.filament_how', { weight: grams(one.grams), price: money(one.price_per_kg, currency) }),
      one.price_of !== 'spool' && t(`cost.price_of_${one.price_of}`),
    ].filter(Boolean).join(', '),
    zero: one.zero_price,
  }));
});
const zeros = computed(() => filaments.value.filter(({ zero }) => zero).map(({ name }) => name).join(', '));

const costs = computed<Line[]>(() => {
  const its = basis.value;
  const time = lasting(its.seconds);
  const reasons: Record<string, string | undefined> = {
    filament: how('filament_how', { weight: !!its.grams && grams(its.grams), price: at(its.filament_price) }),
    electricity: how('electricity_how', { power: its.power, time, price: at(its.electricity_price) }),
    machine: its.machine_cost && its.machine_hours
      ? how('machine_own', {
          time,
          price: at(its.machine_price),
          cost: price(its.machine_cost, props.cost.currency),
          hours: hours(its.machine_hours),
        })
      : how('machine_how', { time, price: at(its.machine_price) }),
    preparation: how('preparation_how', { time: lasting((its.minutes ?? 0) * 60), price: at(its.hourly_price) }),
    failures: how('failures_how', { share: share(its.failures) }),
  };
  return Object.entries(props.cost.parts).map(([name, value]) => ({
    name: te(`cost.${name}`) ? t(`cost.${name}`) : name,
    amount: amount(value),
    ...(name === 'filament' && filaments.value.length
      ? {
          parts: filaments.value,
          warning: zeros.value && t('filament.zero_of', { source: t('filament.manager'), names: zeros.value }),
        }
      : { how: reasons[name] }),
  }));
});

/** A price with no margin, or with no tax, needs one line less. */
const sale = computed<Line[]>(() => {
  const { sale: found, total } = props.cost;
  if (!found) return [];
  const { margin, tax } = found;
  const formula = how('price_how', { cost: amount(total), share: share(basis.value.margin) });
  const lines: Line[] = [];
  if (margin) {
    const key = tax ? 'margin_how' : 'margin_how_alone';
    lines.push({ name: t('cost.margin'), amount: amount(margin), how: how(key, { share: share(basis.value.margin) }) });
  }
  if (margin && tax) lines.push({ name: t('cost.before_tax'), amount: amount(found.before_tax), how: formula });
  if (tax) lines.push({ name: t('cost.tax'), amount: amount(tax), how: how('tax_how', { share: share(basis.value.tax) }) });
  return [...lines, { name: t('cost.price'), amount: amount(found.price), how: margin && !tax ? formula : undefined }];
});

const blocks = computed(() => [
  { title: t('cost.costs'), lines: [...costs.value, { name: t('cost.total'), amount: amount(props.cost.total) }] as Line[] },
  ...(sale.value.length ? [{ title: t('cost.sale'), lines: sale.value }] : []),
]);
</script>

<template>
  <UiDialog
    v-model:open="open"
    :title="t(cost.sale ? 'cost.title' : 'cost.costs')"
    :text="t('cost.about', { file, list: known })"
    :wide="!!cost.sale"
  >
    <div class="blocks">
      <section v-for="{ title, lines } in blocks" :key="title" :aria-label="title">
        <!-- Alone, it would say the title of the window again. -->
        <h3 v-if="cost.sale">{{ title }}</h3>
        <dl>
          <div v-for="line in lines" :key="line.name">
            <dt>{{ line.name }}</dt>
            <dd class="amount">{{ line.amount }}</dd>
            <dd v-if="line.how" class="muted">{{ line.how }}</dd>
            <dd v-for="(part, index) in line.parts" :key="index" class="muted part">
              <span v-if="part.color" class="color" :style="{ background: swatchOf(part) }" />
              <I18nT v-if="part.name" keypath="cost.filament_named" tag="span" class="of" scope="global">
                <template #name><span class="name">{{ part.name }}</span></template>
                <template #how>{{ part.how }}</template>
              </I18nT>
              <span v-else class="of">{{ part.how }}</span>
              <span v-if="part.amount">{{ part.amount }}</span>
            </dd>
            <dd v-if="line.warning" class="warning"><UiStatus kind="warning">{{ line.warning }}</UiStatus></dd>
          </div>
        </dl>
      </section>
    </div>
  </UiDialog>
</template>

<style scoped>
.blocks {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-6) var(--space-10);
}

@media (width >= 40rem) {
  .blocks {
    grid-auto-columns: minmax(0, 1fr);
    grid-auto-flow: column;
    grid-template-columns: none;
  }
}

h3 {
  margin-bottom: var(--space-2);
  font-size: var(--text-md);
}

dl,
dd {
  margin: 0;
}

dl > div {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: baseline;
  column-gap: var(--space-4);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

.amount {
  font-weight: var(--weight-strong);
}

.muted,
.warning {
  grid-column: 1 / -1;
  font-size: var(--text-sm);
}

.part {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  margin-top: var(--space-1);
}

.of {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}

.name {
  color: var(--text);
}

.color {
  flex: none;
  width: 0.75rem;
  height: 0.75rem;
  border: 1px solid var(--line-control);
  border-radius: 3px;
}

.warning {
  margin-top: var(--space-1);
}

/* What the others add up to */
dl > div:last-child {
  border-color: var(--line-control);
  font-weight: var(--weight-strong);
}

dl > div:last-child .amount {
  font-size: var(--text-lg);
}

dl > div:last-child .muted {
  font-weight: normal;
}
</style>
