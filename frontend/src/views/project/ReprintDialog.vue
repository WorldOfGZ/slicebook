<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type Planned, type Project, type Spool, unwrap, type WorkedSettings } from '@/api/client';
import PrintResult from '@/components/PrintResult.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { canOpen, hasSlicers } from '@/slicers';
import { useSession } from '@/stores/session';

import { lastTime, otherwise, supplies, takes } from './again';
import DownloadButton from './DownloadButton.vue';
import { type Chosen, currentOf, madeOf, pictureOf } from './files';
import LaterButton from './LaterButton.vue';
import SlicerButton from './SlicerButton.vue';
import { useSlicing } from './slicing';
import SupplyList from './SupplyList.vue';

/** All it takes to print something again: which file, on what, with which filament, and how it went. */
const props = defineProps<{
  project: Project;
  /** What the printer gets, which may have been sliced from what is on the page. */
  chosen: Chosen;
  /** The plate shown on the page. */
  shownPlate?: number;
  /** Whether prints can be written down. */
  editable: boolean;
}>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ write: [plate?: number]; planned: [line: Planned] }>();
const { t } = useI18n();
const { day } = useDates();
const { duration, money } = useMeasures();
const { heats, reminders } = useSlicing();
const session = useSession();

const details = computed(() => props.chosen.version.details);
const plates = computed(() => details.value?.plates ?? []);
const several = computed(() => plates.value.length > 1);
const picked = ref('');
const plate = computed(
  () => plates.value.find(({ number }) => String(number) === picked.value) ?? plates.value[0],
);
const at = computed(() => (several.value ? plate.value?.number : undefined));
const about = computed(() => {
  const { file, version } = props.chosen;
  const printer = details.value?.printer || last.value?.printer;
  return [
    t('files.name_version', { name: file.name, number: version.number }),
    printer && t('reprint.for_printer', { name: printer }),
  ]
    .filter(Boolean)
    .join(', ');
});
/** Only when someone chose another one. */
const better = computed(() => {
  const { file, version } = props.chosen;
  return file.good && currentOf(file) !== version ? file.good : undefined;
});

const last = computed(() => lastTime(props.project, props.chosen, at.value));

const spools = ref<Spool[]>();
const away = ref(false);
watch(
  open,
  async (now) => {
    if (!now) return;
    picked.value = String(props.shownPlate ?? '');
    away.value = false;
    if (!session.features.includes('filament_source')) return;
    try {
      spools.value = await unwrap(api.GET('/api/v1/spools'));
    } catch {
      // The rest is still worth reading.
      away.value = true;
    }
  },
  { immediate: true },
);
const wanted = computed(() => supplies(takes(plate.value, last.value), spools.value ?? []));

/** What each filament printed well with, by its name and its material. */
const worked = ref(new Map<string, WorkedSettings[]>());
const filamentOf = ({ name, material }: Spool) => `${name} ${material}`;
watch(wanted, (now) => {
  if (session.journal !== 'used') return;
  for (const { spool } of now) {
    if (!spool || worked.value.has(filamentOf(spool))) continue;
    const { name, material } = spool;
    worked.value.set(filamentOf(spool), []);
    unwrap(api.GET('/api/v1/prints/settings', { params: { query: { name, material } } })).then(
      (found) => worked.value.set(filamentOf(spool), found),
      // The rest is still worth reading.
      () => undefined,
    );
  }
});
/** When a filament is known to print well with something else than what the file asks for. */
const notes = computed(() =>
  wanted.value.map(({ spool }) => {
    const found = spool && details.value && otherwise(worked.value.get(filamentOf(spool)) ?? [], details.value, spool.material);
    return found ? t('reprint.worked', { heats: heats(found.best), own: heats(found.own) }, found.best.prints) : undefined;
  }),
);

/** Some slicers give no picture: what the file was made from says as much. */
const picture = computed(() => {
  const own = pictureOf(props.chosen, at.value);
  return own ?? madeOf(props.project, props.chosen).flatMap((one) => pictureOf(one) ?? [])[0];
});

const settings = computed(() => (details.value ? reminders(details.value, plate.value) : []));
const time = computed(() => {
  const measured = last.value?.result === 'success' && last.value.seconds;
  if (measured) return t('reprint.time_last', { time: duration(measured) });
  return plate.value?.seconds && t('reprint.time_expected', { time: duration(plate.value.seconds) });
});
const cost = computed(() => {
  const its = props.chosen.version.cost;
  if (!its) return undefined;
  const value = money(its.total, its.currency);
  return several.value ? t('reprint.cost_all', { cost: value, n: plates.value.length }) : value;
});
const openable = computed(() => hasSlicers() && canOpen(props.chosen.file.name));
</script>

<template>
  <UiDialog v-model:open="open" :title="t('reprint.title')" :text="about" wide>
    <p v-if="better" class="better">{{ t('reprint.not_good', { number: better }) }}</p>
    <div class="columns">
      <div class="object">
        <UiSelect
          v-if="several"
          :model-value="String(plate?.number)"
          :label="t('prints.plate')"
          :options="plates.map(({ number, name }) => ({
            value: String(number),
            label: name ? t('files.plate_named', { number, name }) : t('files.plate', { number }),
          }))"
          @update:model-value="picked = $event"
        />
        <ProjectPicture class="picture" :project-id="project.id" :object="picture" />
        <div v-if="last" class="last">
          <span class="head">
            <PrintResult :result="last.result" />
            <span class="muted">{{ day(last.printed_at) }}</span>
          </span>
          <span v-if="last.cause">{{ t(`prints.cause_${last.cause}`) }}</span>
          <span v-if="last.notes" class="notes">{{ last.notes }}</span>
        </div>
        <p v-else-if="session.journal !== 'off'" class="muted">{{ t('reprint.never') }}</p>
      </div>

      <div class="answers">
        <section v-if="wanted.some(({ row }) => row.material || Number(row.grams))">
          <h3>{{ t('spools.title') }}</h3>
          <SupplyList :supplies="wanted" :known="!!spools && !away" :notes="notes" />
          <p v-if="away" class="muted" role="status">{{ t('reprint.away') }}</p>
        </section>
        <section v-if="settings.length">
          <h3>{{ t('slicing.title') }}</h3>
          <dl>
            <div v-for="{ name, value } in settings" :key="name">
              <dt>{{ name }}</dt>
              <dd>{{ value }}</dd>
            </div>
          </dl>
        </section>
        <section v-if="time || cost">
          <h3>{{ t(cost ? 'reprint.time_cost' : 'reprint.time') }}</h3>
          <p>{{ [time, cost].filter(Boolean).join(', ') }}</p>
        </section>
      </div>
    </div>

    <template #actions>
      <UiButton v-if="editable" class="note" @click="emit('write', at)">{{ t('prints.add') }}</UiButton>
      <LaterButton v-if="editable" :project="project" :chosen="chosen" :plate="at" @added="emit('planned', $event)" />
      <SlicerButton v-if="openable" class="main" :project="project" :chosen="chosen" />
      <DownloadButton v-else class="main" variant="primary" :project="project" :chosen="chosen" />
    </template>
  </UiDialog>
</template>

<style scoped>
.better {
  color: var(--warning);
  font-weight: var(--weight-strong);
}

.columns,
.object,
.answers,
.last,
section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.columns {
  gap: var(--space-6);
}

.object {
  gap: var(--space-3);
}

/* The stage that objects stand on, inside a window */
.picture {
  width: 100%;
  padding: var(--space-3);
  border-radius: var(--radius-md);
  background: var(--surface-page);
}

.last {
  gap: var(--space-1);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0 var(--space-3);
}

.notes {
  white-space: pre-line;
  overflow-wrap: anywhere;
}

section {
  gap: var(--space-2);
}

section + section {
  margin-top: var(--space-4);
  padding-top: var(--space-4);
  border-top: 1px solid var(--line);
}

h3 {
  font-size: var(--text-md);
}

dl {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-3) var(--space-4);
  margin: 0;
}

dt,
.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

dd {
  margin: 0;
  font-weight: var(--weight-strong);
  overflow-wrap: anywhere;
}

/* Both buttons keep their height, whatever the slicer button has to say under it. */
.note {
  align-self: start;
}

.main :deep([role='status']:empty) {
  margin-top: calc(-1 * var(--space-2));
}

/* On a phone, what one came for is first. */
@media (width < 40rem) {
  .picture {
    max-height: 11rem;
  }

  .main {
    order: -1;
  }
}

@media (width >= 40rem) {
  div.main {
    flex: none;
  }

  dl {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .columns {
    grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  }
}
</style>
