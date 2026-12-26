<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type PlannedInProject, type Spool, unwrap } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiField from '@/components/UiField.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import { useMeasures } from '@/i18n/format';
import { placeOf } from '@/label';
import { useSession } from '@/stores/session';

import { needed, supplies, takes } from './project/again';
import { total } from './project/filament';
import SupplyList from './project/SupplyList.vue';

/** What is to be printed, and whether there is enough filament for all of it. Nothing is set aside. */
const { t } = useI18n();
const { duration, grams, weight } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();
/** As many as the server keeps. */
const MOST = 99;

/** With what is typed, which is only right once it is saved. */
const lines = ref<(PlannedInProject & { typed: string })[]>();
const spools = ref<Spool[]>();
const away = ref(false);

async function load(): Promise<void> {
  await run(async () => {
    const found = await unwrap(api.GET('/api/v1/planned'));
    lines.value = found.map((one) => ({ ...one, typed: String(one.copies) }));
    session.planned = !!found.length;
  });
}
async function loadSpools(): Promise<void> {
  if (!session.features.includes('filament_source')) return;
  try {
    spools.value = await unwrap(api.GET('/api/v1/spools'));
  } catch {
    // The list is still worth reading.
    away.value = true;
  }
}
void load();
void loadSpools();

type Line = NonNullable<typeof lines.value>[number];
const LINE = '/api/v1/projects/{project_id}/planned/{planned_id}';
const pathOf = ({ project_id, id }: Line) => ({ path: { project_id, planned_id: id } });

/** Once someone is done typing. A number that says nothing goes back to what it was. */
async function count(line: Line): Promise<void> {
  const copies = Math.min(MOST, Math.floor(Number(line.typed)));
  const wrong = !(copies >= 1);
  line.typed = String(wrong ? line.copies : copies);
  if (wrong || copies === line.copies) return;
  const before = line.copies;
  line.copies = copies;
  if (await run(() => unwrap(api.PUT(LINE, { params: pathOf(line), body: { copies } })))) return;
  line.copies = before;
  line.typed = String(before);
}
async function remove(line: Line): Promise<void> {
  if (!(await run(() => unwrap(api.DELETE(LINE, { params: pathOf(line) }))))) return;
  lines.value = lines.value?.filter(({ id }) => id !== line.id);
  session.planned = !!lines.value?.length;
}

/** What one print of a line takes: what it really took the last time, or else what the file says. */
const wanted = computed(() =>
  (lines.value ?? []).map((line) => {
    const last = line.last ?? undefined;
    const rows = takes(line.takes ?? undefined, last);
    const well = last?.result === 'success' ? last.seconds : null;
    return { line, id: line.id, times: line.copies, rows, seconds: well ?? line.takes?.seconds ?? 0, grams: total(rows) };
  }),
);
type Wanted = (typeof wanted.value)[number];
const known = ({ seconds, grams: heavy }: Wanted) => !!(seconds || heavy);

const nameOf = ({ line }: Wanted) =>
  [
    t('files.name_version', { name: line.file_name, number: line.version.number }),
    line.takes?.name ? t('files.plate_named', { number: line.takes.number, name: line.takes.name }) : line.plate && t('files.plate', { number: line.plate }),
  ]
    .filter(Boolean)
    .join(', ');
function describe({ seconds, grams: heavy, times }: Wanted): string {
  const what = [seconds && duration(seconds), heavy && grams(heavy)].filter(Boolean).join(', ');
  return what && times > 1 ? t('planned.each', { what }) : what;
}
const filamentOf = ({ rows }: Wanted) =>
  supplies(rows, spools.value ?? [])
    .filter(({ row }) => row.material || row.kept)
    .map(({ row, spool }) => ({
      ...(spool?.color ? { color: spool.color, look: spool.look } : { color: row.color, look: row.look }),
      name: [spool?.name ?? row.kept?.name ?? row.material, rows.length > 1 && Number(row.grams) && grams(Number(row.grams))]
        .filter(Boolean)
        .join(', '),
    }));

/** To the window that holds all it takes to print it, or to the file while it is not sliced. */
const toPrint = ({ line: { project_id, version, plate } }: Wanted) => ({
  path: `/projects/${project_id}`,
  query: { file: version.file_id, print: placeOf(version.number, plate) },
});

const sum = (of: 'seconds' | 'grams') => wanted.value.reduce((all, one) => all + one[of] * one.times, 0);
const summary = computed(() =>
  [
    t('prints.count', wanted.value.reduce((all, { times }) => all + times, 0)),
    sum('seconds') && duration(sum('seconds')),
    sum('grams') && weight(sum('grams')),
  ]
    .filter(Boolean)
    .join(', '),
);
const unknown = computed(() => wanted.value.filter((one) => !known(one)).length);
const filament = computed(() => needed(wanted.value.filter(known), spools.value ?? []));
</script>

<template>
  <p class="muted">{{ t('planned.text') }}</p>
  <UiNotice v-if="error" kind="danger">
    {{ t(`errors.${error}`) }}
    <UiButton v-if="!lines" :busy="busy" @click="load">{{ t('common.retry') }}</UiButton>
  </UiNotice>
  <UiEmpty v-if="lines?.length === 0" :title="t('planned.empty_title')" :text="t('planned.empty')" />
  <div v-else-if="lines" class="room">
    <UiRows :rows="wanted" :empty="t('planned.empty_title')">
      <template #picture="{ row: { line } }">
        <ProjectPicture :project-id="line.project_id" :object="line.object" />
      </template>
      <template #default="{ row }">
        <RouterLink :to="toPrint(row)">{{ row.line.project }}</RouterLink>
        <strong>{{ nameOf(row) }}</strong>
        <span v-if="row.line.good" class="better">{{ t('reprint.not_good', { number: row.line.good }) }}</span>
        <span v-if="describe(row)" class="muted">{{ describe(row) }}</span>
        <span v-for="(one, index) in filamentOf(row)" :key="index" class="muted spool">
          <UiSwatch :color="one.color" :look="one.look" />{{ one.name }}
        </span>
      </template>
      <template #actions="{ row: { line } }">
        <template v-if="line.editable">
          <UiField
            v-model="line.typed"
            class="count"
            :label="t('common.action_on', { action: t('planned.copies'), subject: line.file_name })"
            bare
            type="number"
            inputmode="numeric"
            min="1"
            :max="MOST"
            @change="count(line)"
          />
          <UiButton
            :aria-label="t('common.action_on', { action: t('planned.remove'), subject: line.file_name })"
            @click="remove(line)"
          >
            {{ t('planned.remove') }}
          </UiButton>
        </template>
        <span v-else>{{ t('planned.times', line.copies) }}</span>
      </template>
    </UiRows>

    <section class="whole" aria-labelledby="whole">
      <h2 id="whole">{{ t('planned.filament') }}</h2>
      <p role="status">{{ summary }}</p>
      <SupplyList v-if="filament.length" :supplies="filament" :known="!!spools && !away" />
      <p v-if="unknown" class="muted">{{ t('planned.unknown', unknown) }}</p>
      <p v-if="away" class="muted" role="status">{{ t('reprint.away') }}</p>
    </section>
  </div>
</template>

<style scoped>
.room,
.whole {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
}

.room {
  gap: var(--space-8);
}

.whole {
  gap: var(--space-3);
}

.whole > p:first-of-type,
strong {
  font-weight: var(--weight-strong);
}

h2 {
  font-size: var(--text-lg);
}

.muted {
  font-size: var(--text-sm);
}

.better {
  color: var(--warning);
  font-size: var(--text-sm);
}

.spool {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.count {
  width: 5.5rem;
}

@media (width >= 80rem) {
  .room {
    grid-template-columns: minmax(0, 1fr) clamp(20rem, 26vw, 28rem);
    align-items: start;
    gap: var(--space-12);
  }
}
</style>
