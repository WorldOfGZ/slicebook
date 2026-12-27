<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Articles, type Hardware, type Project, type ProjectFile, unwrap } from '@/api/client';
import { MOST, shopOf } from '@/articles';
import CostLink from '@/components/CostLink.vue';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSection from '@/components/UiSection.vue';
import { useMeasures } from '@/i18n/format';
import ArticleDialog from '@/views/articles/ArticleDialog.vue';

import AddArticles from './AddArticles.vue';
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
const { each } = useMeasures();
/** What one costs, and how a shop finds it. */
function describe(one: Hardware): string {
  const { currency } = complete.value;
  const cost = one.price === null ? t('complete.unpriced') : currency && t('complete.each', { price: each(one.price, currency) });
  // The price of a single one is at the end of its line already.
  const useful = currency && (one.price === null || one.quantity > 1);
  return [useful && cost, one.reference && t('articles.ref', { reference: one.reference })].filter(Boolean).join(', ');
}
const bought = computed(() =>
  props.project.hardware.map((one) => ({
    one,
    about: describe(one),
    amount: one.price === null ? undefined : price(one.price * one.quantity),
  })),
);
const worth = computed(() => addsUp(props.project));

const ONE = '/api/v1/projects/{project_id}/hardware/{hardware_id}';

/** Over the list: how many times a file counts, or an article. */
const adding = ref(false);
const changing = ref(false);
const removing = ref(false);
const counted = ref<ProjectFile>();
const share = ref<Share>({ quantity: 1, yields: 1 });
/** By its number: it may be described otherwise while its window is open. */
const edited = ref<string>();
const line = computed(() => props.project.hardware.find(({ id }) => id === edited.value));
const quantity = ref('1');

function count(file: ProjectFile): void {
  counted.value = file;
  share.value = { quantity: file.quantity, yields: file.yields };
  error.value = undefined;
  changing.value = true;
}

function edit(one: Hardware): void {
  counted.value = undefined;
  edited.value = one.id;
  quantity.value = String(one.quantity);
  error.value = undefined;
  changing.value = true;
}

async function change(work: () => Promise<unknown>): Promise<void> {
  if (!(await run(work))) return;
  removing.value = changing.value = false;
  emit('changed');
}
const pathOf = (one: Hardware) => ({ path: { project_id: props.project.id, hardware_id: one.id } });

function save(): Promise<void> {
  const [file, one] = [counted.value, line.value];
  if (file) {
    const params = { path: { project_id: props.project.id, file_id: file.id } };
    return change(() => unwrap(api.PATCH('/api/v1/projects/{project_id}/files/{file_id}', { params, body: share.value })));
  }
  // Someone else took it out meanwhile.
  if (!one) return change(() => Promise.resolve());
  return change(() => unwrap(api.PATCH(ONE, { params: pathOf(one), body: { quantity: Number(quantity.value) } })));
}
const remove = (one: Hardware) => change(() => unwrap(api.DELETE(ONE, { params: pathOf(one) })));
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}

/** The article itself, which is the same for every project. The window of its line stays under it. */
const describing = ref(false);
const list = ref<Articles>();
const article = computed(() => list.value?.articles.find(({ id }) => id === line.value?.article_id));
async function describeIt(): Promise<void> {
  describing.value = await run(async () => {
    list.value = await unwrap(api.GET('/api/v1/articles'));
  });
}
</script>

<template>
  <!-- What leads here from the details of a file finds it by its name. -->
  <UiSection v-if="editable || worth" id="complete" :title="t('complete.title')" tabindex="-1">
    <template #action>
      <div class="actions">
        <RouterLink v-if="project.files.length || bought.length" v-slot="{ href, navigate }" :to="`/projects/${project.id}/sheet`" custom>
          <UiButton :href="href" @click="navigate">{{ t('sheet.title') }}</UiButton>
        </RouterLink>
        <UiButton v-if="editable" @click="adding = true">{{ t('complete.add') }}</UiButton>
      </div>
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
          <span v-if="about || one.link" class="muted">
            {{ about && one.link ? `${about},` : about }}
            <a v-if="one.link" :href="one.link" target="_blank" rel="noopener noreferrer">{{ shopOf(one.link) }}</a>
          </span>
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

  <UiDialog v-model:open="changing" :title="counted?.name ?? line?.name ?? ''">
    <UiForm :submit="t('common.save')" :busy="busy" :error="removing ? undefined : error" @submit="save">
      <PartField v-if="counted" v-model="share" :objects="objectsOf(counted)" />
      <UiField v-else v-model="quantity" :label="t('complete.quantity')" type="number" inputmode="numeric" min="1" :max="MOST" required />
      <template v-if="!counted" #actions>
        <UiButton :busy="busy" @click="describeIt">{{ t('articles.edit') }}</UiButton>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('complete.remove') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <AddArticles v-if="adding" v-model:open="adding" :project="project" @changed="emit('changed')" />
  <ArticleDialog
    v-if="describing && list && article"
    v-model:open="describing"
    :article="article"
    :categories="list.categories"
    :currency="list.currency"
    @saved="emit('changed')"
  />
  <UiConfirm
    v-model:open="removing"
    :title="t('complete.delete_title', { name: line?.name })"
    :text="t('complete.delete_text')"
    :action="t('complete.remove')"
    :busy="busy"
    :error="error"
    @confirm="line && remove(line)"
  />
</template>

<style scoped>
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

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
</style>
