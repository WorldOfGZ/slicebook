<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Project } from '@/api/client';
import { shopOf } from '@/articles';
import ArticlePicture from '@/components/ArticlePicture.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import SpoolFace from '@/components/SpoolFace.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiQrCode from '@/components/UiQrCode.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import { drawReal } from '@/drawings';
import { useDates } from '@/i18n/format';

import { standIns } from './files';
import { BOXES, type BuyLine, type PrintLine } from './sheet';

/**
 * The sheet on paper, to take to the printer and to the shop: what is printed in pictures, and what is
 * bought at its real size, so that a screw can be laid on its drawing. What is ticked is printed ticked.
 */
const props = defineProps<{
  project: Project;
  objects: number;
  /** What its code opens. Without one, there is none. */
  address?: string;
  prints: PrintLine[];
  buys: BuyLine[];
  toPrint: string;
  toBuy: string;
}>();
const { t } = useI18n();
const { day } = useDates();
const today = day(new Date().toISOString());

const picture = computed(() => {
  const all = standIns(props.project);
  return all.find(({ id }) => id === props.project.cover) ?? all[0];
});

/** Rows, which go to the next page whole. */
const ACROSS = 3;
const rows = computed(() =>
  Array.from({ length: Math.ceil(props.prints.length / ACROSS) }, (_, at) => props.prints.slice(at * ACROSS, (at + 1) * ACROSS)),
);

/** In millimetres, on the narrowest paper: A4 is not as wide as Letter, which is not as high. */
const PAGE = { width: 210, height: 279, side: 14 };
const [COLUMNS, GAP] = [5, 4];
const COLUMN = (PAGE.width - 2 * PAGE.side - (COLUMNS - 1) * GAP) / COLUMNS;
const drawn = computed(() =>
  props.buys.map((line) => {
    const size = line.article && drawReal(line.article.shape, line.name);
    // A long rod takes the place of several.
    const span = size?.real ? Math.min(COLUMNS, Math.ceil((size.wide + GAP) / (COLUMN + GAP))) : 1;
    return { line, span, real: !!size?.real };
  }),
);
const shelves = computed(() => {
  const all: (typeof drawn.value)[] = [];
  let free = 0;
  for (const one of drawn.value) {
    if (one.span > free) {
      all.push([]);
      free = COLUMNS;
    }
    all.at(-1)?.push(one);
    free -= one.span;
  }
  return all;
});
const scaled = computed(() => drawn.value.some(({ real }) => real));

/** Lines to write on, when the rest leaves room for some on its only page. */
const [MOST_NOTES, LEAST_NOTES, NOTE, HEAD] = [5, 2, 9, 16];
const notes = ref(0);
const sheet = useTemplateRef<HTMLElement>('sheet');
onMounted(() => {
  const taken = (sheet.value?.offsetHeight ?? 0) * (25.4 / 96);
  const room = Math.min(MOST_NOTES, Math.floor((PAGE.height - taken - HEAD) / NOTE));
  notes.value = room < LEAST_NOTES ? 0 : room;
});
/** 5 cm, one line for each millimetre. */
const RULER = Array.from({ length: 51 }, (_, at) => `M${at} 0v${at % 10 === 0 ? 4 : at % 5 === 0 ? 3 : 2}`).join('');
</script>

<template>
  <!-- Only a table gives a margin to every page: that of the page itself is where browsers write an address. -->
  <table ref="sheet" class="sheet">
    <thead><tr><td class="margin" /></tr></thead>
    <tfoot><tr><td class="margin" /></tr></tfoot>
    <tbody>
      <tr>
        <td>
          <header>
            <ProjectPicture
              v-if="picture"
              class="whole"
              :project-id="project.id"
              :object="picture.object"
              :photo-id="picture.photoId"
              :framing="picture.framing"
              eager
            />
            <div class="title">
              <h1>{{ project.title }}</h1>
              <strong>{{ t('sheet.for_objects', objects) }}</strong>
              <span class="small">{{ t('sheet.printed_on', { date: today }) }}</span>
            </div>
            <div v-if="address" class="code">
              <UiQrCode :value="address" :label="t('sheet.code')" sturdy />
              <span class="small">{{ t('sheet.code') }}</span>
            </div>
          </header>
        </td>
      </tr>

      <tr v-for="(row, at) in rows" :key="`print ${at}`">
        <td>
          <div v-if="!at" class="head">
            <h2>{{ t('planned.title') }}</h2>
            <span>{{ toPrint }}</span>
          </div>
          <div class="prints">
            <div v-for="line in row" :key="line.key" class="print">
              <ProjectPicture :project-id="project.id" :object="line.picture" eager />
              <strong>{{ line.name }}</strong>
              <span v-if="line.takes">{{ line.takes }}</span>
              <span v-for="(one, index) in line.filaments" :key="index" class="filament">
                <UiSwatch :color="one.color" :look="one.look" />{{ one.name }}
              </span>
              <span v-for="note in line.notes" :key="note" class="small">{{ note }}</span>
              <div class="boxes">
                <template v-if="line.needed <= BOXES">
                  <span v-for="box in line.needed" :key="box" class="box" :class="{ ticked: line.ticked.includes(box) }">
                    <UiIcon v-if="line.ticked.includes(box)" name="check" />
                    <template v-else>{{ box }}</template>
                  </span>
                </template>
                <template v-else>
                  <span class="box" :class="{ ticked: line.ticked.length === line.needed }">
                    <UiIcon v-if="line.ticked.length === line.needed" name="check" />
                  </span>
                  {{ t('sheet.done', { done: line.ticked.length, all: line.needed }) }}
                </template>
              </div>
            </div>
          </div>
        </td>
      </tr>

      <tr v-for="(shelf, at) in shelves" :key="`buy ${at}`">
        <td>
          <div v-if="!at" class="head">
            <h2>{{ t('sheet.to_buy') }}</h2>
            <span>{{ toBuy }}</span>
          </div>
          <div class="buys">
            <div v-for="{ line, span, real } in shelf" :key="line.key" class="buy" :style="{ gridColumnEnd: `span ${span}` }">
              <ArticlePicture v-if="line.article" :shape="line.article.shape" :name="line.name" fit="paper" />
              <SpoolFace v-else-if="line.filament" class="face" :paint="line.filament" />
              <div class="count">
                <span class="box" :class="{ ticked: line.ticked }"><UiIcon v-if="line.ticked" name="check" /></span>
                <strong>{{ line.count }}</strong>
              </div>
              <div class="words">
                <span>{{ line.name }}</span>
                <span v-if="line.about" class="small">{{ line.about }}</span>
                <span v-if="line.link" class="small">{{ shopOf(line.link) }}</span>
                <span v-if="line.short && !line.ticked" class="small">{{ line.short }}</span>
                <span v-if="line.article && !real" class="small">{{ t('sheet.unscaled') }}</span>
              </div>
            </div>
          </div>
        </td>
      </tr>
      <tr v-if="scaled">
        <td>
          <div class="ruler">
            <svg viewBox="-0.1 0 50.2 4" aria-hidden="true"><path :d="RULER" /></svg>
            <span class="small">{{ t('sheet.ruler') }}</span>
          </div>
        </td>
      </tr>
      <tr v-if="notes">
        <td>
          <div class="notes">
            <h2>{{ t('notes.title') }}</h2>
            <div v-for="line in notes" :key="line" class="line" />
          </div>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
/* On paper, everything is in millimetres. */
.sheet {
  --ink: var(--qr-ink);
  --faint: var(--metal-hole);
  --rule: 0.25mm solid var(--qr-ink);

  width: 210mm;
  border-spacing: 0;
  color: var(--ink);
  font-size: 3.5mm;
  line-height: 1.4;
  overflow-wrap: anywhere;
  /* Browsers save the ink of a background, and the swatches with it. */
  print-color-adjust: exact;
}

/* As wide as the paper. On a smaller one, browsers make all of it smaller, its ruler with it. */
@media print {
  .sheet {
    width: max(100%, 210mm);
  }
}

td {
  padding: 0 14mm;
}

.margin {
  height: 12mm;
}

tr {
  break-inside: avoid;
}

.small {
  color: var(--faint);
  font-size: 3mm;
}

header {
  display: flex;
  align-items: center;
  gap: 7mm;
  padding-bottom: 6mm;
}

.whole {
  flex: none;
  width: 46mm;
}

.title {
  display: grid;
  flex: 1;
  gap: 1.5mm;
  min-width: 0;
}

h1 {
  font-size: 9mm;
}

.title strong {
  font-size: 4.2mm;
}

.code {
  display: grid;
  flex: none;
  gap: 1.5mm;
  width: 26mm;
  line-height: 1.25;
}

.code svg {
  width: 100%;
  border-radius: 0;
}

/* Under the code itself, which has a white border */
.code span {
  padding-left: 1.6mm;
}

.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6mm;
  margin-bottom: 4mm;
  padding-bottom: 1.5mm;
  border-bottom: var(--rule);
}

h2 {
  font-size: 4.6mm;
}

.prints {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7mm;
  padding-bottom: 7mm;
}

.print {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.print > .picture {
  width: 46mm;
  margin-bottom: 1.5mm;
}

.filament {
  display: flex;
  align-items: center;
  gap: 1.5mm;
}

.boxes,
.count {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1.6mm;
  padding-top: 1.8mm;
}

.box {
  display: grid;
  flex: none;
  place-items: center;
  box-sizing: border-box;
  width: 6mm;
  height: 6mm;
  border: 0.3mm solid var(--ink);
  border-radius: 1mm;
  color: var(--faint);
  font-size: 3mm;
  line-height: 1;
}

.ticked {
  background: var(--ink);
  color: var(--qr-paper);
  font-size: 4mm;
}

.buys {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0 4mm;
  padding-bottom: 5mm;
}

/* The drawings stand on one line, and the words start on another. */
.buy {
  display: grid;
  grid-template-rows: subgrid;
  grid-row: span 3;
  line-height: 1.35;
}

.words {
  display: grid;
  align-content: start;
}

.buy > :first-child {
  align-self: end;
  /* Never smaller than its real size, whatever the place */
  max-width: none;
}

.face {
  width: 15mm;
}

.count {
  gap: 2mm;
  padding-block: 2mm 1mm;
}

.count strong {
  font-size: 4.6mm;
}

.ruler {
  display: flex;
  align-items: center;
  gap: 4mm;
}

.ruler svg {
  flex: none;
  width: 50.2mm;
  height: 4mm;
  stroke: var(--ink);
  stroke-width: 0.2;
}

.notes {
  padding-top: 7mm;
}

.line {
  height: 9mm;
  border-bottom: 0.2mm solid var(--metal-line);
}
</style>
