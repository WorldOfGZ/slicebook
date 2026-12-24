<script setup lang="ts">
import { computed, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Article, type Hardware, type Project, type ProjectFile, unwrap } from '@/api/client';
import CostLink from '@/components/CostLink.vue';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSection from '@/components/UiSection.vue';

import { addsUp, isSum, objectsOf, type Share, useComplete } from './complete';
import { currentOf } from './files';
import PartField from './PartField.vue';

/** What it takes to make the object with all its parts: its prints, and what is bought for it. */
const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();
const { complete, price, taking, all } = useComplete(() => props.project);

/** What someone took out comes last, so that it can be put back from here. */
const files = computed(() => [
  ...complete.value.files.flatMap((one) => {
    const file = props.project.files.find(({ id }) => id === one.file_id);
    if (!file) return [];
    const version = currentOf(file);
    const amount = price(one.total);
    // The cost of one print, which is what the window of its details explains.
    const cost = amount ? version?.cost : undefined;
    const several = file.quantity > 1 && file.yields === 1 && cost;
    const takes = [taking(one.seconds, one.grams), several && t('complete.each', { price: price(cost.total) })].filter(Boolean).join(', ');
    const about = [takes, file.yields > 1 && t('complete.makes', { n: file.yields })].filter(Boolean).join('. ');
    return [{ file, about, amount, cost, title: t('files.name_version', { name: file.name, number: version?.number }) }];
  }),
  ...props.project.files
    .filter(({ role, quantity }) => role === 'sliced' && !quantity)
    .map((file) => ({ file, about: t('files.no_part'), amount: undefined, cost: undefined, title: file.name })),
]);
const bought = computed(() =>
  props.project.hardware.map((one) => ({
    one,
    about: complete.value.currency && (one.price == null ? t('complete.unpriced') : one.quantity > 1 && t('complete.each', { price: price(one.price) })),
    amount: one.price == null ? undefined : price(one.price * one.quantity),
  })),
);
const worth = computed(() => addsUp(props.project));

const HARDWARE = '/api/v1/projects/{project_id}/hardware';
const ONE = `${HARDWARE}/{hardware_id}` as const;

/** Over the list: how many times a file counts, or an article. */
const changing = ref(false);
const removing = ref(false);
const counted = ref<ProjectFile>();
const edited = ref<Hardware>();
const share = ref<Share>({ quantity: 1, yields: 1 });
const name = ref('');
const quantity = ref('1');
const each = ref('');
/** What was typed in other projects, to type it again in one go. */
const articles = ref<Article[]>([]);
const listId = useId();

function count(file: ProjectFile): void {
  counted.value = file;
  share.value = { quantity: file.quantity, yields: file.yields };
  error.value = undefined;
  changing.value = true;
}

function edit(one?: Hardware): void {
  counted.value = undefined;
  edited.value = one;
  name.value = one?.name ?? '';
  quantity.value = String(one?.quantity ?? 1);
  each.value = one?.price?.toString() ?? '';
  error.value = undefined;
  changing.value = true;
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
  removing.value = changing.value = false;
  emit('changed');
}
const pathOf = (one: Hardware) => ({ path: { project_id: props.project.id, hardware_id: one.id } });

function save(): Promise<void> {
  const [file, one] = [counted.value, edited.value];
  if (file) {
    const params = { path: { project_id: props.project.id, file_id: file.id } };
    return change(() => unwrap(api.PATCH('/api/v1/projects/{project_id}/files/{file_id}', { params, body: share.value })));
  }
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
  <!-- What leads here from the details of a file finds it by its name. -->
  <UiSection v-if="editable || worth" id="complete" :title="t('complete.title')" tabindex="-1">
    <template v-if="editable" #action>
      <UiButton @click="edit()">{{ t('complete.add') }}</UiButton>
    </template>
    <ul v-if="files.length || bought.length">
      <li v-for="{ file, about, amount, cost, title } in files" :key="file.id">
        <span class="times">{{ t('complete.times', { n: file.quantity }) }}</span>
        <span class="text">
          <FileName :name="file.name" />
          <span class="muted">{{ about }}</span>
        </span>
        <span class="amount">
          <CostLink v-if="amount && cost" :cost="cost" :text="amount" :subject="title" />
          <template v-else>{{ amount }}</template>
        </span>
        <UiButton
          v-if="editable"
          :aria-label="t('common.action_on', { action: t('common.change'), subject: file.name })"
          @click="count(file)"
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
      <li v-if="worth && (isSum(project) || price(complete.price)) && (all || price(complete.total))" class="total">
        <span class="text">
          <strong>{{ t('complete.total') }}</strong>
          <span v-if="all" class="muted">{{ all }}</span>
        </span>
        <strong class="amount">{{ price(complete.total) }}</strong>
      </li>
      <li v-if="worth && price(complete.price)" class="total sale">
        <span class="text">{{ t('files.price') }}</span>
        <strong class="amount">{{ price(complete.price) }}</strong>
      </li>
    </ul>
    <p v-if="!bought.length" class="muted">{{ t('complete.empty') }}</p>
  </UiSection>

  <UiDialog v-model:open="changing" :title="counted?.name ?? t(edited ? 'complete.edit' : 'complete.add')">
    <UiForm v-if="counted" :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <PartField v-model="share" :objects="objectsOf(counted)" />
    </UiForm>
    <UiForm v-else :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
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
  border-bottom: 1px solid var(--line);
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
