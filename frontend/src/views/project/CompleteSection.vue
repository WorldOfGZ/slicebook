<script setup lang="ts">
import { computed, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type Hardware, type Project, type ProjectFile, unwrap } from '@/api/client';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSection from '@/components/UiSection.vue';
import { useMeasures } from '@/i18n/format';

/** What it takes to make the object with all its parts: its prints, and what is bought for it. */
const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: []; count: [file: ProjectFile] }>();
const { t } = useI18n();
const { duration, weight, money } = useMeasures();
const { busy, error, run } = useAction();

const complete = computed(() => props.project.complete);
const price = (value?: number | null) => {
  const { currency } = complete.value;
  return currency && value !== null && value !== undefined ? money(value, currency) : undefined;
};
const taking = (seconds: number, grams: number) =>
  [seconds && duration(seconds), grams && weight(grams)].filter(Boolean).join(', ');

const files = computed(() =>
  complete.value.files.flatMap((one) => {
    const file = props.project.files.find(({ id }) => id === one.file_id);
    return file ? [{ file, times: file.quantity, about: taking(one.seconds, one.grams), amount: price(one.total) }] : [];
  }),
);
const bought = computed(() =>
  props.project.hardware.map((one) => ({
    one,
    about: complete.value.currency && (one.price == null ? t('complete.unpriced') : one.quantity > 1 && t('complete.each', { price: price(one.price) })),
    amount: one.price == null ? undefined : price(one.price * one.quantity),
  })),
);
/** A single print says all of it already. */
const worth = computed(() => bought.value.length > 0 || files.value.length > 1 || files.value.some(({ times }) => times > 1));
const all = computed(() => {
  const sum = (of: 'seconds' | 'grams') => complete.value.files.reduce((total, one) => total + one[of], 0);
  return taking(sum('seconds'), sum('grams'));
});
/** What is sliced, and that someone took out. */
const leftOut = computed(() =>
  props.project.files.filter(({ role, quantity }) => role === 'sliced' && !quantity).map(({ name }) => name).join(', '),
);

const HARDWARE = '/api/v1/projects/{project_id}/hardware';
const ONE = `${HARDWARE}/{hardware_id}` as const;

const open = ref(false);
const removing = ref(false);
const edited = ref<Hardware>();
const name = ref('');
const quantity = ref('1');
const each = ref('');
/** What was typed in other projects, to type it again in one go. */
const articles = ref<Article[]>([]);
const listId = useId();

function edit(one?: Hardware): void {
  edited.value = one;
  name.value = one?.name ?? '';
  quantity.value = String(one?.quantity ?? 1);
  each.value = one?.price?.toString() ?? '';
  error.value = undefined;
  open.value = true;
  // The list is a help: without it, one types.
  void unwrap(api.GET('/api/v1/hardware')).then((found) => (articles.value = found), () => undefined);
}

/** A name that is known brings its price, unless one was typed. */
function choose(typed: string): void {
  name.value = typed;
  const known = articles.value.find((one) => one.name === typed);
  if (known?.price && !each.value) each.value = String(known.price);
}

async function change(work: () => Promise<unknown>): Promise<void> {
  if (!(await run(work))) return;
  removing.value = open.value = false;
  emit('changed');
}
const pathOf = (one: Hardware) => ({ path: { project_id: props.project.id, hardware_id: one.id } });

function save(): Promise<void> {
  const one = edited.value;
  // A field that is empty gives an empty text, and a number once something is typed in it.
  const body = {
    name: name.value,
    quantity: Number(quantity.value),
    price: String(each.value) === '' ? null : Number(each.value),
  };
  return change(() =>
    one
      ? unwrap(api.PUT(ONE, { params: pathOf(one), body }))
      : unwrap(api.POST(HARDWARE, { params: { path: { project_id: props.project.id } }, body })),
  );
}
const remove = (one: Hardware) => change(() => unwrap(api.DELETE(ONE, { params: pathOf(one) })));
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}
</script>

<template>
  <UiSection v-if="worth || editable" :title="t('complete.title')">
    <template v-if="editable" #action>
      <UiButton @click="edit()">{{ t('complete.add') }}</UiButton>
    </template>
    <p v-if="!worth" class="muted">{{ t('complete.empty') }}</p>
    <ul v-else>
      <li v-for="{ file, times, about, amount } in files" :key="file.id">
        <span class="times">{{ t('complete.times', { n: times }) }}</span>
        <span class="text">
          <FileName :name="file.name" />
          <span class="muted">{{ about }}</span>
        </span>
        <span class="amount">{{ amount }}</span>
        <UiButton
          v-if="editable"
          :aria-label="t('common.action_on', { action: t('common.change'), subject: file.name })"
          @click="emit('count', file)"
        >
          {{ t('common.change') }}
        </UiButton>
      </li>
      <li v-for="{ one, about, amount } in bought" :key="one.id">
        <span class="times">{{ t('complete.times', { n: one.quantity }) }}</span>
        <span class="text">
          <span>{{ one.name }}</span>
          <span v-if="about" class="muted">{{ about }}</span>
        </span>
        <span class="amount">{{ amount }}</span>
        <UiButton
          v-if="editable"
          :aria-label="t('common.action_on', { action: t('common.change'), subject: one.name })"
          @click="edit(one)"
        >
          {{ t('common.change') }}
        </UiButton>
      </li>
      <li v-if="all || price(complete.total)" class="total">
        <span class="text">
          <strong>{{ t('complete.total') }}</strong>
          <span v-if="all" class="muted">{{ all }}</span>
        </span>
        <strong class="amount">{{ price(complete.total) }}</strong>
      </li>
      <li v-if="price(complete.price)" class="total sale">
        <span class="text">{{ t('files.price') }}</span>
        <strong class="amount">{{ price(complete.price) }}</strong>
      </li>
    </ul>
    <p v-if="worth && leftOut" class="muted">{{ t('complete.left_out', { names: leftOut }) }}</p>
  </UiSection>

  <UiDialog v-model:open="open" :title="t(edited ? 'complete.edit' : 'complete.add')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <UiField
        :model-value="name"
        :label="t('complete.name')"
        :list="listId"
        maxlength="120"
        required
        autocomplete="off"
        @update:model-value="choose"
      />
      <datalist :id="listId">
        <option v-for="one in articles" :key="one.name" :value="one.name" />
      </datalist>
      <div class="numbers">
        <UiField v-model="quantity" :label="t('complete.quantity')" type="number" inputmode="numeric" min="1" max="9999" required />
        <UiField
          v-if="complete.currency"
          v-model="each"
          :label="t('complete.price', { currency: complete.currency })"
          :hint="t('complete.price_hint')"
          type="number"
          inputmode="decimal"
          min="0"
          max="100000"
          step="any"
        />
      </div>
      <template v-if="edited" #actions>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('common.delete') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('complete.delete_title', { name: edited?.name })"
    :text="t('complete.delete_text')"
    :action="t('common.delete')"
    :busy="busy"
    :error="error"
    @confirm="edited && remove(edited)"
  />
</template>

<style scoped>
/* A list to buy and to print from: how many, of what, and for how much, each in its column. */
ul {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  column-gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  --button-side: var(--space-4);

  display: grid;
  grid-template-columns: subgrid;
  grid-column: 1 / -1;
  /* Texts and button on one line, whatever their size and whatever stands under the name. */
  align-items: baseline;
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
}

.times,
.amount {
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.times {
  color: var(--text-muted);
}

.text {
  display: grid;
  min-width: 0;
  overflow-wrap: anywhere;
}

.muted {
  font-size: var(--text-sm);
}

.total {
  border-color: var(--line-control);
}

.total .text {
  grid-column: 1 / 3;
}

.total .amount {
  font-size: var(--text-lg);
}

.sale {
  padding-top: 0;
  border: 0;
}

strong {
  font-weight: var(--weight-strong);
}

/* As in UiFieldGroups: a label on two lines, or a hint, never makes stairs. */
.numbers {
  --field-span: span 3;
  --field-lines: subgrid;
  --field-label: end;

  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-1) var(--space-3);
}
</style>
