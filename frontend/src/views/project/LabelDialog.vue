<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Project } from '@/api/client';
import LabelCard from '@/components/LabelCard.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useMeasures } from '@/i18n/format';
import { addressOf, isLocal, LABEL_FORMATS, LABELS, PLACES, placeOf, SHEET } from '@/label';
import { usePreferences } from '@/stores/preferences';
import { useSession } from '@/stores/session';

import { lastTime, takes, usedBy } from './again';
import type { Chosen } from './files';

/** A label for a box or for an object, printed by the browser. */
const props = defineProps<{
  project: Project;
  chosen: Chosen;
  /** When the file has several. */
  plate?: number;
}>();
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { grams, millimetres } = useMeasures();
const preferences = usePreferences();
const session = useSession();

const format = computed({ get: () => preferences.label, set: (value) => preferences.setLabel(value) });
const formats = computed(() => LABEL_FORMATS.map((value) => ({ value, label: t(`label.format_${value}`) })));

const base = computed(() => session.publicAddress ?? window.location.origin);
const address = computed(() =>
  addressOf(base.value, props.project.id, props.chosen.file.id, placeOf(props.chosen.version.number, props.plate)),
);

const name = computed(() => t('files.name_version', { name: props.chosen.file.name, number: props.chosen.version.number }));
const details = computed(() => props.chosen.version.details);
/** What was really used the last time, or else what the file asks for. */
const filament = computed(() => {
  const plates = details.value?.plates ?? [];
  const plate = plates.find(({ number }) => number === props.plate) ?? plates[0];
  const last = lastTime(props.project, props.chosen, props.plate);
  // Spools that are gone since keep their name.
  const used = last?.result === 'success' && usedBy(last).length ? last.spools : undefined;
  return (used ?? takes(plate, last).map(({ material, grams }) => ({ name: material, grams })))
    .map((one) => [one.name, Number(one.grams) && grams(Number(one.grams))].filter(Boolean).join(' '))
    .filter(Boolean)
    .join(', ');
});
const settings = computed(() => {
  const { layer_height: layer, nozzle } = details.value ?? {};
  return [layer && t('label.layer', { value: millimetres(layer) }), nozzle && t('label.nozzle', { value: millimetres(nozzle) })]
    .filter(Boolean)
    .join(', ');
});
const lines = computed(() =>
  [[name.value, props.plate && t('files.plate', { number: props.plate })].filter(Boolean).join(', '), filament.value, settings.value].filter(Boolean),
);
const card = computed(() => ({
  format: format.value,
  address: address.value,
  code: t('label.code', { name: name.value }),
  title: props.project.title,
  lines: lines.value,
}));

/** Of a sheet: a number out of its places. */
const place = (typed: string, most = PLACES) => Math.min(most, Math.max(1, Math.floor(Number(typed)) || 1));
const count = ref(String(PLACES));
const first = ref('1');
const from = computed(() => place(first.value));
const labels = computed(() => (format.value === 'sheet' ? place(count.value, PLACES - from.value + 1) : 1));

/** The others follow the first one. */
const start = computed(() =>
  format.value === 'sheet'
    ? { gridColumnStart: ((from.value - 1) % SHEET.across) + 1, gridRowStart: Math.ceil(from.value / SHEET.across) }
    : undefined,
);

/** Only there while the browser prints: the rest of the page is then left out. */
const printing = ref(false);
/** The size of the paper cannot be said in the style of an element, and a page has no other one to give. */
function paper(): CSSStyleSheet {
  const { width, height } = LABELS[format.value];
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`@page { size: ${format.value === 'sheet' ? 'A4' : `${width}mm ${height}mm`}; margin: 0 }`);
  return sheet;
}
let sheet: CSSStyleSheet | undefined;
function done(): void {
  printing.value = false;
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((one) => one !== sheet);
  window.removeEventListener('afterprint', done);
}
onBeforeUnmount(done);
async function print(): Promise<void> {
  done();
  sheet = paper();
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  printing.value = true;
  await nextTick();
  // A phone goes on before anything is printed.
  window.addEventListener('afterprint', done);
  window.print();
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('label.title')" :text="t('label.text')">
    <LabelCard v-bind="card" class="preview" />
    <UiSelect v-model="format" :label="t('label.format')" :options="formats" />
    <div v-if="format === 'sheet'" class="places">
      <UiField v-model="count" :label="t('label.count')" type="number" inputmode="numeric" min="1" :max="PLACES" />
      <UiField v-model="first" :label="t('label.first')" :hint="t('label.first_hint')" type="number" inputmode="numeric" min="1" :max="PLACES" />
    </div>
    <UiStatus v-if="isLocal(base)" kind="warning">{{ t('label.local') }}</UiStatus>
    <p v-else class="muted">{{ t('label.leads', { address: base }) }}</p>
    <p class="muted">{{ t('label.paper') }}</p>
    <template #actions>
      <UiButton variant="primary" @click="print">{{ t('label.print') }}</UiButton>
    </template>
  </UiDialog>
  <Teleport v-if="printing" to="body">
    <div class="printed" :class="{ sheet: format === 'sheet' }" aria-hidden="true">
      <LabelCard v-for="index in labels" :key="index" v-bind="card" :style="index === 1 ? start : undefined" />
    </div>
  </Teleport>
</template>

<style scoped>
/* About its real size on a screen, and never wider than the window. */
.preview {
  width: min(100%, 22rem);
  justify-self: center;
}

.places {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  gap: var(--space-4);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.printed {
  display: none;
}

@media print {
  .printed {
    display: block;
  }

  .sheet {
    display: grid;
    grid-template-columns: repeat(3, 70mm);
    grid-auto-rows: 37mm;
    padding-block: 0.5mm;
  }
}
</style>

<style>
/* Everything else on the page, windows included, whatever it is laid out with. */
@media print {
  body:has(> .printed) > :not(.printed) {
    display: none !important;
  }

  body:has(> .printed) {
    min-height: 0;
    margin: 0;
    background: none;
  }
}
</style>
