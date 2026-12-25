<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, type Print, PRINT_CAUSES, PRINT_RESULTS, type Project, type RememberedJob, type Spool, unwrap } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import CostLink from '@/components/CostLink.vue';
import UiButton from '@/components/UiButton.vue';
import UiCheck from '@/components/UiCheck.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSegments from '@/components/UiSegments.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import { useMeasures } from '@/i18n/format';
import { useLeaving } from '@/leaving';
import { redraw } from '@/photo';
import { useSession } from '@/stores/session';

import { announced, blank, type Ended, type Row, total, traced, written } from './filament';
import FilamentRows from './FilamentRows.vue';
import { type Chosen, currentOf, find, keyOf, madeOf, versionsOf } from './files';
import { chosenSpools, endedOf, rowsOf } from './offered';
import { lostOf } from './pieces';
import PrinterJobs from './PrinterJobs.vue';
import WhatFailed from './WhatFailed.vue';

/** Writes a print down, next to the printer: a result, a photo, and the rest is already filled in. */
const props = defineProps<{
  project: Project;
  chosen?: Chosen;
  /** Of `chosen`, when it has several. */
  shownPlate?: number;
  print?: Print;
  /** What a printer says of a print that ended: people only correct it. */
  offer?: Offer;
}>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [] }>();
const { t } = useI18n();
const { duration, grams: weigh, money } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();
useLeaving(busy);

const result = ref<Print['result']>('success');
const cause = ref<NonNullable<Print['cause']> | ''>('');
const notes = ref('');
const printed = ref('');
const plate = ref('');
const printer = ref('');
const when = ref('');
const hours = ref('');
const minutes = ref('');
/** One line for each filament. Without spools to choose from, a single weight. */
const rows = ref<Row[]>([blank()]);

const results = computed(() =>
  PRINT_RESULTS.map((value) => ({ value, label: t(`prints.${value}`) })),
);
const causes = computed(() => [
  { value: '' as const, label: t('prints.cause_unknown') },
  ...PRINT_CAUSES.map((value) => ({ value, label: t(`prints.cause_${value}`) })),
]);

const versions = computed(() => versionsOf(props.project));
const files = computed(() => [
  { value: '', label: gone.value ?? t('prints.no_file') },
  ...versions.value.map((one) => ({
    value: keyOf(one),
    label: t('files.name_version', { name: one.file.name, number: one.version.number }),
  })),
]);
/** The version that a print was tied to, when it does not exist any more. */
const gone = computed(() => {
  const { print } = props;
  if (!print?.file_name || print.version) return undefined;
  return t('files.name_version', { name: print.file_name, number: print.number });
});
const picked = computed(() => versions.value.find((one) => keyOf(one) === printed.value));
const plates = computed(() => picked.value?.version.details?.plates ?? []);

/**
 * A print that came out well may be of a version that is not the good one yet, or be sliced from one.
 * It is proposed, and never done without a word: one good print is not always the end.
 */
const trials = computed(() => {
  if (props.print || result.value !== 'success' || !picked.value) return [];
  return [picked.value, ...madeOf(props.project, picked.value)].filter(({ file, version }) => currentOf(file) !== version);
});
const better = ref<string[]>([]);
const tick = (key: string, on: boolean) => (better.value = [...better.value.filter((one) => one !== key), ...(on ? [key] : [])]);

/** What the file announces: people only correct it when it was different. */
function foresee(): void {
  const chosen = plates.value.filter(({ number }) => !plate.value || number === Number(plate.value));
  const seconds = chosen.reduce((sum, one) => sum + (one.seconds ?? 0), 0);
  setTime(seconds);
  rows.value = guess(announced(chosen));
  printer.value = picked.value?.version.details?.printer ?? printer.value;
}
/** The spools that can be chosen, when an integration knows them. */
const spools = ref<Spool[]>([]);
const withSpools = computed(() => session.features.includes('filament_source'));
const spoolsAway = ref(false);
/** When a printer says that it ended: what was used then is a clue. */
const ended = ref<Ended>();
const guess = (found: Row[]) => traced(found, spools.value, ended.value);
async function fetchSpools(): Promise<void> {
  spoolsAway.value = false;
  if (!withSpools.value) return;
  try {
    spools.value = await unwrap(api.GET('/api/v1/spools'));
    // What someone wrote stays as it is.
    if (!props.print) rows.value = guess(rows.value);
  } catch {
    // The print matters more: it is written down without its spool.
    spoolsAway.value = true;
  }
}
const weight = computed({
  get: () => String(total(rows.value) || ''),
  set: (value) => (rows.value = [blank(value)]),
});

/** Spools that came with an import cannot be changed here, but their weight counts. */
const imported = computed(() =>
  (props.print?.spools ?? []).reduce((sum, one) => sum + (one.id ? 0 : one.grams), 0),
);

/** Of a partial print, the objects that failed. What the printer stopped is ticked already. */
const failed = ref<string[]>([]);
const typed = ref('');
const shown = computed(() => (plates.value.length > 1 ? plates.value.find(({ number }) => number === Number(plate.value)) : plates.value[0]));
/** Another plate has other objects. Those of a file that is gone stay as they were written. */
const chosenPieces = computed(() => {
  const known = [...(shown.value?.pieces ?? []), ...(gone.value ? (props.print?.failed_pieces ?? []) : [])];
  return failed.value.filter((label) => known.some((one) => one.label === label));
});
const used = computed(() => Math.round((total(rows.value) + imported.value) * 100) / 100);
const lost = computed(
  () => lostOf(shown.value, chosenPieces.value, used.value) ?? (typed.value ? Math.min(Number(typed.value), used.value) : undefined),
);
/** What a gram comes to, with the rest of the print. The exact cost comes once it is saved. */
const rate = computed(() => {
  const { print } = props;
  if (print?.cost && print.grams) return { price: print.cost.total / print.grams, currency: print.cost.currency };
  const cost = picked.value?.version.cost;
  const whole = total(announced(plates.value));
  // The others pay for those that fail: this one is the one that failed.
  return cost && whole ? { price: (cost.total - (cost.parts.failures ?? 0)) / whole, currency: cost.currency } : undefined;
});

function setTime(seconds?: number | null): void {
  const total = Math.round((seconds ?? 0) / 60);
  hours.value = total ? String(Math.floor(total / 60)) : '';
  minutes.value = total ? String(total % 60) : '';
}

/** Nobody saw it end: someone has to look at the date. */
const undated = computed(() => props.offer?.dated === false);

/** What really happened, in place of what the file announced. */
function follow(offer: Offer | RememberedJob): void {
  result.value = offer.result;
  when.value = local(new Date(offer.printed_at));
  printer.value = offer.printer;
  if (offer.plate && plates.value.length > 1) plate.value = String(offer.plate);
  // When a printer does not know, what the file announces is the best guess. One that stopped took less.
  if (offer.seconds || offer.result !== 'success') setTime(offer.seconds);
  ended.value = endedOf(offer);
  if (offer.filament.length) rows.value = guess(rowsOf(offer));
}

/** What someone found in the memory of a printer. Its name may say which file it was. */
const taken = ref<RememberedJob>();
function take(job: RememberedJob): void {
  if (job.version) choose(`${job.version.file_id}/${job.version.number}`);
  // Nothing of another one that was chosen before stays.
  else if (taken.value) foresee();
  taken.value = job;
  follow(job);
}

/** The date of a field of the browser is written in local time. */
function local(date: Date): string {
  const moved = new Date(date.getTime() - date.getTimezoneOffset() * 60_000);
  return moved.toISOString().slice(0, 16);
}

/** The printers of the last prints, to choose rather than type. */
const printers = ref<string[]>([]);
const printerList = useId();
async function remember(): Promise<void> {
  const known = props.project.prints.map((one) => one.printer);
  try {
    const last = await unwrap(api.GET('/api/v1/prints', { params: { query: { limit: 50 } } }));
    known.push(...last.map((one) => one.print.printer));
  } catch {
    // Only a help: the name can still be typed.
  }
  printers.value = [...new Set(known.filter(Boolean))];
  if (!props.print) printer.value ||= printers.value[0] ?? '';
}

/** Photos wait here, already drawn again without their position. */
const photos = ref<{ image: Blob; address: string }[]>([]);
const picker = useTemplateRef<HTMLInputElement>('picker');
const progress = ref(0);
function drop(): void {
  for (const { address } of photos.value) URL.revokeObjectURL(address);
  photos.value = [];
}
onBeforeUnmount(drop);

async function pick(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement;
  const chosen = [...(input.files ?? [])];
  await run(async () => {
    for (const file of chosen) {
      const image = await redraw(file);
      photos.value.push({ image, address: URL.createObjectURL(image) });
    }
  });
  input.value = '';
}

/** The print once saved: after a photo that failed, only the photos are left to send. */
let saved: string | undefined;

watch(
  open,
  (now) => {
    if (!now) return;
    const { print, chosen } = props;
    error.value = saved = taken.value = ended.value = undefined;
    better.value = [];
    drop();
    failed.value = print?.failed_pieces.map(({ label }) => label) ?? props.offer?.stopped ?? [];
    // With objects to tick, their weight says it.
    typed.value = print?.failed_pieces.length && !gone.value ? '' : String(print?.lost ?? '');
    result.value = print?.result ?? 'success';
    cause.value = print?.cause ?? '';
    notes.value = print?.notes ?? '';
    when.value = local(print ? new Date(print.printed_at) : new Date());
    const tied = print
      ? print.version && find(props.project, print.version.file_id, print.version.number)
      : chosen;
    printed.value = tied ? keyOf(tied) : '';
    plate.value = print?.plate ? String(print.plate) : '';
    printer.value = print?.printer ?? '';
    if (print) {
      setTime(print.seconds);
      rows.value = written(print);
    } else {
      if (plates.value.length > 1) plate.value = String(props.shownPlate ?? plates.value[0]?.number);
      foresee();
      if (props.offer) follow(props.offer);
    }
    void remember();
    void fetchSpools();
  },
  { immediate: true },
);

function choose(value: string): void {
  printed.value = value;
  plate.value = plates.value.length > 1 ? String(plates.value[0]?.number) : '';
  foresee();
}

/** What the print was called when it was written down, and not what someone is choosing. */
const subject = computed(() => {
  const { print } = props;
  return print?.file_name ? t('files.name_version', { name: print.file_name, number: print.number }) : t(`prints.${print?.result ?? result.value}`);
});
const summary = computed(() =>
  [
    picked.value &&
      t('files.name_version', { name: picked.value.file.name, number: picked.value.version.number }),
    printer.value,
    seconds.value && duration(seconds.value),
    total(rows.value) && weigh(total(rows.value)),
  ]
    .filter(Boolean)
    .join(', '),
);
const seconds = computed(() => (Number(hours.value) * 60 + Number(minutes.value)) * 60);

const PRINTS = '/api/v1/projects/{project_id}/prints';
async function save(): Promise<void> {
  const project = { project_id: props.project.id };
  const body = {
    result: result.value,
    cause: cause.value || null,
    failed_pieces: result.value === 'partial' ? chosenPieces.value : [],
    lost: result.value === 'partial' ? (lost.value ?? null) : null,
    notes: notes.value,
    printed_at: new Date(when.value).toISOString(),
    version: picked.value && {
      file_id: picked.value.file.id,
      number: picked.value.version.number,
    },
    plate: plates.value.length > 1 ? Number(plate.value) || null : null,
    printer: printer.value,
    seconds: seconds.value || null,
    grams: used.value || null,
    // Away, or switched off: what was written of the spools stays.
    offer: props.offer?.id ?? taken.value?.offer ?? undefined,
    spools: withSpools.value && !spoolsAway.value ? chosenSpools(rows.value) : undefined,
  };
  progress.value = 0;
  const done = await run(async () => {
    const known = props.print?.id ?? saved;
    const written = await unwrap(
      known
        ? api.PUT(`${PRINTS}/{print_id}`, { params: { path: { ...project, print_id: known } }, body })
        : api.POST(PRINTS, { params: { path: project }, body }),
    );
    saved = written.id;
    session.journal = 'used';
    for (const one of trials.value.filter((trial) => better.value.includes(keyOf(trial)))) {
      await unwrap(
        api.PUT('/api/v1/projects/{project_id}/files/{file_id}/good', {
          params: { path: { ...project, file_id: one.file.id } },
          body: { number: one.version.number },
        }),
      );
    }
    const total = photos.value.length;
    for (const photo of [...photos.value]) {
      const uploadId = await sendFile(props.project.id, photo.image, (share) => {
        progress.value = (total - photos.value.length + share) / total;
      });
      await patiently(() =>
        unwrap(
          api.POST('/api/v1/projects/{project_id}/photos', {
            params: { path: project },
            body: { upload_id: uploadId, caption: '', print_id: written.id },
          }),
        ),
      );
      URL.revokeObjectURL(photo.address);
      photos.value = photos.value.filter((one) => one !== photo);
    }
  });
  if (saved) emit('saved');
  if (done) open.value = false;
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t(print ? 'prints.edit' : 'prints.add')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <UiSegments v-model="result" :label="t('prints.result')" :options="results" />
      <UiSelect v-if="result !== 'success'" v-model="cause" :label="t('prints.cause')" :options="causes" />
      <WhatFailed
        v-if="result === 'partial'"
        v-model:typed="typed"
        :failed="chosenPieces"
        :plate="shown"
        :bed="picked?.version.details?.bed ?? []"
        :used="used"
        :lost="lost"
        :stopped="offer?.stopped ?? []"
        :rate="rate"
        @update:failed="failed = $event"
      />
      <UiCheck
        v-for="one in trials"
        :key="keyOf(one)"
        :model-value="better.includes(keyOf(one))"
        :label="t('prints.good', { name: one.file.name, number: one.version.number })"
        :hint="t('files.good_other', { number: currentOf(one.file)?.number })"
        @update:model-value="tick(keyOf(one), $event)"
      />

      <div class="photos">
        <img v-for="photo in photos" :key="photo.address" :src="photo.address" alt="" />
        <UiButton :busy="busy" @click="picker?.click()">{{ t('prints.photo') }}</UiButton>
        <input
          ref="picker"
          type="file"
          accept="image/*"
          multiple
          class="visually-hidden"
          tabindex="-1"
          :aria-label="t('prints.photo')"
          @change="pick"
        />
        <PrinterJobs v-if="!print && !offer && session.features.includes('printer_source')" :project="project" @take="take" />
      </div>
      <UiTextArea v-model="notes" :label="t('prints.notes')" maxlength="5000" />

      <FilamentRows v-if="withSpools && !spoolsAway" v-model="rows" :spools="spools" :job="ended" />
      <p v-if="spoolsAway" class="muted" role="status">{{ t('spools.away') }}</p>

      <details :open="!!print || undated">
        <summary>
          <span>{{ t('prints.details') }}</span>
          <span class="muted">{{ summary }}</span>
        </summary>
        <div class="details">
          <UiSelect :model-value="printed" :label="t('prints.file')" :options="files" @update:model-value="choose" />
          <UiSelect
            v-if="plates.length > 1"
            v-model="plate"
            :label="t('prints.plate')"
            :options="plates.map(({ number }) => ({ value: String(number), label: t('files.plate', { number }) }))"
            @update:model-value="foresee"
          />
          <UiField v-model="printer" :label="t('prints.printer')" :list="printerList" maxlength="100" autocomplete="off" />
          <datalist :id="printerList">
            <option v-for="name in printers" :key="name" :value="name" />
          </datalist>
          <UiField
            v-model="when"
            :label="t('prints.when')"
            :hint="undated ? t('printers.no_date_hint') : undefined"
            type="datetime-local"
            required
          />
          <div class="numbers">
            <UiField v-model="hours" :label="t('prints.hours')" type="number" inputmode="numeric" min="0" max="2000" />
            <UiField v-model="minutes" :label="t('prints.minutes')" type="number" inputmode="numeric" min="0" max="59" />
            <UiField v-if="!withSpools || spoolsAway" v-model="weight" :label="t('prints.grams')" type="number" inputmode="decimal" min="0" step="any" />
          </div>
          <p v-if="print?.cost" class="cost">
            <span>{{ t('files.cost') }}</span>
            <strong>{{ money(print.cost.total, print.cost.currency) }}</strong>
            <CostLink :cost="print.cost" :text="t('cost.see')" :subject="subject" spent />
            <span class="muted">{{ t('prints.cost_again') }}</span>
          </p>
        </div>
      </details>
      <template #actions><slot /></template>
      <UiProgress v-if="busy && photos.length" :label="t('files.sending')" :value="progress" />
    </UiForm>
  </UiDialog>
</template>

<style scoped>
.photos {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.photos img {
  width: 4.5rem;
  height: 4.5rem;
  border-radius: var(--radius-sm);
  object-fit: cover;
}

summary {
  display: list-item;
  padding-block: var(--space-2);
  font-weight: var(--weight-strong);
  cursor: pointer;
}

summary .muted {
  margin-left: var(--space-2);
  font-size: var(--text-sm);
  font-weight: normal;
}

.details {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
  padding-top: var(--space-2);
}

.cost {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--space-1) var(--space-3);
}

.cost strong {
  font-weight: var(--weight-strong);
}

.cost .muted {
  flex-basis: 100%;
  font-size: var(--text-sm);
}

.numbers {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}
</style>
