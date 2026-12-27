<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type ErrorCode, type Project, type Sheet, type Spool, unwrap } from '@/api/client';
import { shopOf } from '@/articles';
import ArticlePicture from '@/components/ArticlePicture.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import SpoolFace from '@/components/SpoolFace.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiPaper from '@/components/UiPaper.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSegments from '@/components/UiSegments.vue';
import UiStepper from '@/components/UiStepper.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import UiTick from '@/components/UiTick.vue';
import { isLocal, sheetAddressOf } from '@/label';
import { useScreen } from '@/screen';
import { useSession } from '@/stores/session';

import { BOXES, type BuyLine, freeBox, MOST, type PrintLine, touched, useSheet } from './sheet';
import SheetPaper from './SheetPaper.vue';

/** What is left to print and to buy for some objects of a project, with boxes to tick (docs/adr/0049). */
const { t } = useI18n();
const session = useSession();
const route = useRoute();
const id = computed(() => String(route.params.id));
const loading = useAction();

const project = ref<Project>();
const sheet = ref<Sheet>();
const spools = ref<Spool[]>();
const away = ref(false);

/** What was asked of the server, one thing after the other. Only the last answer says how things are now. */
let turn = 0;
let queue: Promise<unknown> = Promise.resolve();

async function load(): Promise<void> {
  const mine = turn;
  const path = { project_id: id.value };
  await loading.run(async () => {
    const [one, its] = await Promise.all([
      unwrap(api.GET('/api/v1/projects/{project_id}', { params: { path } })),
      unwrap(api.GET('/api/v1/projects/{project_id}/sheet', { params: { path } })),
    ]);
    if (path.project_id !== id.value) return;
    project.value = one;
    if (mine === turn) sheet.value = its;
  });
}
async function loadSpools(): Promise<void> {
  if (!session.features.includes('filament_source')) return;
  try {
    spools.value = await unwrap(api.GET('/api/v1/spools'));
    away.value = false;
  } catch {
    // The rest does not need them.
    away.value = true;
  }
}
void loadSpools();
watch(
  id,
  () => {
    turn += 1;
    project.value = sheet.value = undefined;
    void load();
  },
  { immediate: true },
);

const saving = useAction();
/** It stays until the next change: another one may have been on its way. */
const wrong = ref<ErrorCode>();
function change(work: () => Promise<Sheet>): void {
  turn += 1;
  const mine = turn;
  wrong.value = undefined;
  queue = queue.then(async () => {
    const done = await saving.run(async () => {
      const found = await work();
      if (mine === turn) sheet.value = found;
    });
    if (done) return;
    wrong.value = saving.error.value;
    // What was shown before the answer is not how things are.
    if (mine === turn) await load();
  });
}

/** Someone goes from one to six in one go. */
const PAUSE = 250;
const typed = ref<number>();
let timer = 0;
let waiting: (() => void) | undefined;
/** Send it now, whether or not someone is done. */
function count(): void {
  clearTimeout(timer);
  waiting?.();
  waiting = undefined;
}
const objects = computed({
  get: () => typed.value ?? sheet.value?.objects ?? 1,
  set: (value) => {
    typed.value = value;
    const path = { project_id: id.value };
    waiting = () => {
      change(() => unwrap(api.PUT('/api/v1/projects/{project_id}/sheet', { params: { path }, body: { objects: value } })));
      void queue.then(() => {
        if (typed.value === value) typed.value = undefined;
      });
    };
    clearTimeout(timer);
    timer = window.setTimeout(count, PAUSE);
  },
});

/** Someone may have ticked the paper version, or been in front of the printer with a phone. */
function look(): void {
  if (document.visibilityState !== 'visible' || typed.value !== undefined) return;
  void queue.then(load);
  void loadSpools();
}
document.addEventListener('visibilitychange', look);
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', look);
  count();
});

const { prints, buys, printed, bought, toPrint, toBuy } = useSheet(project, sheet, spools);
const editable = computed(() => !!project.value && project.value.role !== 'viewer');
const done = computed(() => printed.value.done + bought.value.done);
const all = computed(() => printed.value.all + bought.value.all);

function tick(line: PrintLine, box: number | undefined, on: boolean): void {
  if (!sheet.value || !box) return;
  const { file_id, plate } = line;
  const path = { project_id: id.value };
  sheet.value = touched(sheet.value, line, box, on);
  change(() => unwrap(api.PUT('/api/v1/projects/{project_id}/sheet/prints', { params: { path }, body: { file_id, plate, box, ticked: on } })));
}
/** For a line of many prints, which are a number. */
const recount = (line: PrintLine, now: number) =>
  now > line.ticked.length ? tick(line, freeBox(line), true) : tick(line, line.ticked.at(-1), false);

function have({ article, filament }: BuyLine, on: boolean): void {
  const now = sheet.value;
  if (!now) return;
  const path = { project_id: id.value };
  if (article) {
    const have = on ? article.needed : 0;
    sheet.value = { ...now, articles: now.articles.map((one) => (one.hardware_id === article.id ? { ...one, have } : one)) };
    const params = { path: { ...path, hardware_id: article.id } };
    change(() => unwrap(api.PUT('/api/v1/projects/{project_id}/sheet/articles/{hardware_id}', { params, body: { have } })));
  } else if (filament) {
    const body = { filament: filament.key, grams: on ? filament.grams : 0 };
    sheet.value = { ...now, filaments: [...now.filaments.filter((one) => one.filament !== filament.key), body] };
    change(() => unwrap(api.PUT('/api/v1/projects/{project_id}/sheet/filaments', { params: { path }, body })));
  }
}

const clearing = useAction();
const asking = ref(false);
function ask(): void {
  clearing.error.value = undefined;
  asking.value = true;
}
async function clear(): Promise<void> {
  await queue;
  const path = { project_id: id.value };
  const cleared = await clearing.run(() => unwrap(api.DELETE('/api/v1/projects/{project_id}/sheet/ticks', { params: { path } })));
  if (!cleared) return;
  asking.value = false;
  wrong.value = undefined;
  await load();
}

const base = computed(() => session.publicAddress ?? window.location.origin);
/** On paper, an address of this computer would lead nowhere. */
const address = computed(() => (isLocal(base.value) ? undefined : sheetAddressOf(base.value, id.value)));
const paper = useTemplateRef<InstanceType<typeof UiPaper>>('paper');
async function print(): Promise<void> {
  count();
  await queue;
  await paper.value?.print();
}

const wide = useScreen('(width >= 64rem)');
type Side = 'print' | 'buy';
const side = ref<Side>('print');
const sides = computed(() => [
  { value: 'print' as const, label: t('planned.title') },
  { value: 'buy' as const, label: t('sheet.to_buy') },
]);
const menu = computed(() => [
  { label: t('sheet.print'), act: () => void print() },
  ...(editable.value && done.value ? [{ label: t('sheet.clear'), act: ask }] : []),
]);
</script>

<template>
  <UiEmpty v-if="loading.error.value && !project" :title="t('project.unavailable')" :text="t(`errors.${loading.error.value}`)">
    <UiButton v-if="loading.error.value === 'network'" :busy="loading.busy.value" @click="load">{{ t('common.retry') }}</UiButton>
    <RouterLink to="/projects">{{ t('project.back') }}</RouterLink>
  </UiEmpty>

  <div v-if="project && sheet" class="page">
    <header>
      <RouterLink :to="`/projects/${id}`" class="back"><UiIcon name="back" />{{ project.title }}</RouterLink>
      <div class="top">
        <h1>{{ t('sheet.title') }}</h1>
        <UiMenu v-if="!wide && all" :label="t('sheet.menu')" :items="menu" />
        <div v-if="all" class="objects">
          <UiStepper
            v-if="editable"
            v-model="objects"
            :label="t('sheet.objects_label')"
            :text="t('sheet.objects', objects)"
            :less="t('sheet.less')"
            :more="t('sheet.more')"
            :min="1"
            :max="MOST"
          />
          <strong v-else>{{ t('sheet.objects', objects) }}</strong>
          <span v-if="!wide" class="muted">{{ t('sheet.done', { done, all }) }}</span>
        </div>
        <div v-if="wide && all" class="actions">
          <UiButton v-if="editable && done" @click="ask">{{ t('sheet.clear') }}</UiButton>
          <UiButton variant="primary" @click="print">{{ t('sheet.print') }}</UiButton>
        </div>
      </div>
      <UiProgress v-if="wide && all" class="progress" :label="t('sheet.progress')" :value="done / all" />
    </header>

    <UiNotice v-if="wrong" kind="danger"><span role="alert">{{ t(`errors.${wrong}`) }}</span></UiNotice>
    <UiNotice v-if="all && done === all && editable" kind="success">{{ t('sheet.finished') }}</UiNotice>

    <UiEmpty v-if="!all" :title="t('sheet.empty_title')" :text="t('sheet.empty')" />
    <template v-else>
      <UiSegments v-if="!wide" v-model="side" :label="t('sheet.sides')" :options="sides" />
      <div class="sides">
        <section v-if="wide || side === 'print'" aria-labelledby="to-print">
          <div class="head">
            <h2 id="to-print">{{ t('planned.title') }}</h2>
            <span class="muted">{{ t('sheet.done', printed) }}</span>
            <strong role="status">{{ toPrint }}</strong>
          </div>
          <p v-if="!prints.length" class="muted">{{ t('sheet.no_print') }}</p>
          <ul v-else>
            <li v-for="line in prints" :key="line.key" class="print" :class="{ done: line.ticked.length === line.needed }">
              <ProjectPicture :project-id="project.id" :object="line.picture" />
              <div class="text">
                <span class="name">{{ line.name }}</span>
                <span v-if="line.takes" class="muted">{{ line.takes }}</span>
                <span v-for="(one, index) in line.filaments" :key="index" class="muted spool">
                  <UiSwatch :color="one.color" :look="one.look" />{{ one.name }}
                </span>
                <span v-for="note in line.notes" :key="note" class="muted">{{ note }}</span>
              </div>
              <div v-if="line.needed <= BOXES" class="boxes">
                <UiTick
                  v-for="box in line.needed"
                  :key="box"
                  :model-value="line.ticked.includes(box)"
                  :number="box"
                  :label="t('sheet.box', { n: box, name: line.name })"
                  :disabled="!editable"
                  @update:model-value="tick(line, box, $event)"
                />
              </div>
              <UiStepper
                v-else-if="editable"
                class="boxes many"
                :model-value="line.ticked.length"
                :label="line.name"
                :text="t('sheet.done', { done: line.ticked.length, all: line.needed })"
                :less="t('sheet.print_less')"
                :more="t('sheet.print_more')"
                :max="line.needed"
                @update:model-value="recount(line, $event)"
              />
              <strong v-else class="boxes">{{ t('sheet.done', { done: line.ticked.length, all: line.needed }) }}</strong>
            </li>
          </ul>
        </section>

        <section v-if="wide || side === 'buy'" class="buy" aria-labelledby="to-buy">
          <div class="head">
            <h2 id="to-buy">{{ t('sheet.to_buy') }}</h2>
            <span class="muted">{{ t('sheet.done', bought) }}</span>
            <strong role="status">{{ toBuy }}</strong>
          </div>
          <ul v-if="buys.length">
            <li v-for="line in buys" :key="line.key" :class="{ done: line.ticked }">
              <UiTick
                :model-value="line.ticked"
                :label="t('sheet.line', { count: line.count, name: line.name })"
                :disabled="!editable"
                @update:model-value="have(line, $event)"
              />
              <ArticlePicture v-if="line.article" class="drawing" :shape="line.article.shape" :name="line.name" fit="line" />
              <SpoolFace v-else-if="line.filament" class="face" :paint="line.filament" />
              <div class="text">
                <span class="name">{{ line.article ? t('sheet.line', { count: line.count, name: line.name }) : line.name }}</span>
                <span v-if="line.about || line.link || (!wide && line.price)" class="muted">
                  {{ [!wide && line.price, line.about].filter(Boolean).join(', ') + (line.link && (line.about || (!wide && line.price)) ? ',' : '') }}
                  <a v-if="line.link" :href="line.link" target="_blank" rel="noopener noreferrer">{{ shopOf(line.link) }}</a>
                </span>
                <span v-if="line.short && !line.ticked" :class="line.filament ? 'short' : 'muted'">{{ line.short }}</span>
              </div>
              <span v-if="wide" class="price">{{ line.price }}</span>
            </li>
          </ul>
          <p class="muted">{{ t(buys.length ? 'sheet.hint' : 'sheet.no_buy') }}</p>
          <p v-if="away" class="muted" role="status">{{ t('reprint.away') }}</p>
        </section>
      </div>
      <p class="muted paper">{{ t('sheet.paper') }} {{ address ? '' : t('sheet.no_code') }}</p>
    </template>

    <UiPaper ref="paper" size="auto">
      <SheetPaper
        :project="project"
        :objects="sheet.objects"
        :address="address"
        :prints="prints"
        :buys="buys"
        :to-print="toPrint"
        :to-buy="toBuy"
      />
    </UiPaper>
    <UiConfirm
      v-model:open="asking"
      :title="t('sheet.clear_title')"
      :text="t('sheet.clear_text')"
      :action="t('sheet.clear')"
      :busy="clearing.busy.value"
      :error="clearing.error.value"
      @confirm="clear"
    />
  </div>
</template>

<style scoped>
.page,
header,
section,
.text {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.page {
  gap: var(--space-4);
}

.back {
  display: inline-flex;
  align-items: center;
  justify-self: start;
  gap: var(--space-2);
  min-height: var(--touch);
  text-decoration: none;
}

.top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-4) var(--space-6);
}

.objects {
  display: flex;
  grid-column: 1 / -1;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.actions {
  display: flex;
  gap: var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
}

ul {
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  display: grid;
  align-items: center;
  gap: var(--space-2) var(--space-4);
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
}

.text {
  gap: 0;
  overflow-wrap: anywhere;
}

.name {
  font-weight: var(--weight-strong);
}

.done .name {
  color: var(--text-muted);
  font-weight: inherit;
}

.muted,
.short {
  font-size: var(--text-sm);
}

.short {
  color: var(--warning);
}

.spool {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

/* On a phone, the title of a list is on the switch, and what is left of it comes last. */
section {
  gap: var(--space-4);
}

.head {
  display: contents;
}

.head > h2,
.head > .muted {
  position: absolute;
  overflow: hidden;
  clip-path: inset(50%);
}

.head > strong {
  order: 2;
}

.head > strong:empty {
  display: none;
}

section > .muted:last-child {
  order: 3;
}

.print {
  grid-template-columns: clamp(5rem, 27vw, 9rem) minmax(0, 1fr);
}

.print > .picture {
  grid-row: 1 / span 2;
}

.print > .text {
  align-self: end;
}

.boxes {
  display: flex;
  flex-wrap: wrap;
  grid-column: 2;
  align-self: start;
  /* Two thumbs of room between two boxes, whichever way they go. */
  gap: calc(var(--touch) - 2rem);
  padding-block: var(--space-1);
}

.many {
  justify-self: start;
  padding-block: 0;
}

.buy li {
  grid-template-columns: auto clamp(3.75rem, 22vw, 6.5rem) minmax(0, 1fr);
  column-gap: var(--space-3);
}

.drawing {
  width: 100%;
}

.face {
  width: 2.75rem;
}

.price {
  font-variant-numeric: tabular-nums;
}

.paper {
  max-width: 44rem;
}

@media (width >= 64rem) {
  .page {
    gap: var(--space-8);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
  }

  .actions {
    margin-left: auto;
  }

  .progress {
    margin-top: var(--space-8);
  }

  .sides {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(24rem, 33rem);
    align-items: start;
    gap: clamp(var(--space-8), 4vw, var(--space-12));
  }

  section {
    gap: 0;
  }

  .head {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0 var(--space-3);
    padding-bottom: var(--space-3);
  }

  .head > h2,
  .head > .muted {
    position: static;
    clip-path: none;
  }

  .head > strong {
    margin-left: auto;
  }

  .print {
    /* However many boxes there are, the words keep a line of their own. */
    grid-template-columns: 12.5rem minmax(12rem, 1fr) auto;
    column-gap: var(--space-6);
  }

  .print > .picture {
    grid-row: auto;
  }

  .print > .text,
  .boxes {
    align-self: center;
  }

  .boxes {
    grid-column: auto;
    justify-content: end;
    max-width: 21rem;
  }

  .buy {
    padding: var(--space-6);
    border-radius: var(--radius-md);
    background: var(--surface-raised);
    --surface-control: var(--surface-page);
  }

  .buy li {
    grid-template-columns: auto 6.5rem minmax(0, 1fr) auto;
    column-gap: var(--space-4);
  }

  .buy > .muted {
    margin-top: var(--space-4);
  }

  .buy ul {
    border-bottom: 0;
  }
}
</style>
