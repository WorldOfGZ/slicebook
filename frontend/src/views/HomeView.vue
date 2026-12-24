<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type Offer, type Printer, type PrintInProject, type ProjectSummary, type RecentFile, unwrap } from '@/api/client';
import DropZone from '@/components/DropZone.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import { useScreen } from '@/screen';
import { takeShared } from '@/shared';
import { useSession } from '@/stores/session';
import { useWaiting } from '@/stores/waiting';

import EmptyLibrary from './EmptyLibrary.vue';
import ActiveProjects from './home/ActiveProjects.vue';
import ClaimDialog from './home/ClaimDialog.vue';
import LastFiles from './home/LastFiles.vue';
import LastPrints from './home/LastPrints.vue';
import OfferList from './home/OfferList.vue';
import PrinterStrip from './home/PrinterStrip.vue';
import SortSection from './home/SortSection.vue';
import UpdateQuestion from './home/UpdateQuestion.vue';
import ProjectDialog from './project/ProjectDialog.vue';

/** Where work goes on: projects in progress, then the last files. Prints only for who has some. */
const SHOWN = 6;
/** Fewer projects than this leave room next to them on a computer. */
const ROW = 4;

const { t } = useI18n();
const session = useSession();
const { error, run } = useAction();

const projects = ref<ProjectSummary[]>();
const files = ref<RecentFile[]>([]);
const prints = ref<PrintInProject[]>([]);
const creating = ref(false);

const active = computed(
  () => projects.value?.filter(({ status }) => status === 'active').slice(0, SHOWN) ?? [],
);
const canCreate = computed(() => session.account?.role !== 'viewer');
const canWrite = computed(() => session.journal !== 'off');
/** The order of a computer is not the one of a phone. The one in the page is the one on the screen: a keyboard follows it. */
const wide = useScreen('(width >= 64rem)');
const printed = computed(() => prints.value.length > 0 && canWrite.value);
/** Without any print, the files would be alone below a line that is half empty: they come up next to it. */
const beside = computed(() => wide.value && active.value.length < ROW && !printed.value && files.value.length > 0);

const load = () => run(async () => {
  const [found, recent, last] = await Promise.all([
    unwrap(api.GET('/api/v1/projects')),
    unwrap(api.GET('/api/v1/recent-files', { params: { query: { limit: SHOWN } } })),
    session.journal === 'used'
      ? unwrap(api.GET('/api/v1/prints', { params: { query: { limit: SHOWN } } }))
      : [],
  ]);
  projects.value = found;
  files.value = recent;
  prints.value = last;
});
void load();

/** Files that come before anyone says which project they are for. */
const waiting = useWaiting();
/** What a phone shared with the application (docs/adr/0034). */
const nothingShared = ref(false);
const route = useRoute();
const router = useRouter();
if ('shared' in route.query) void router.replace({ query: { ...route.query, shared: undefined } });
void takeShared().then((files) => {
  nothingShared.value = files?.length === 0;
  if (files?.length && canCreate.value) void waiting.send(files);
});
const places = computed(() => projects.value?.filter(({ role }) => role !== 'viewer') ?? []);
const picker = useTemplateRef<HTMLInputElement>('picker');
function pick(event: Event): void {
  const input = event.target as HTMLInputElement;
  void waiting.send([...(input.files ?? [])]);
  // So that the same file can be chosen again.
  input.value = '';
}

/**
 * Printers, and what they propose to write down. Asked again while the page is in sight. A
 * failure says nothing: the rest of the page matters more.
 */
const PACE = 10_000;
const printers = ref<Printer[]>([]);
const offers = ref<Offer[]>([]);
async function look(): Promise<void> {
  if (document.hidden) return;
  try {
    [printers.value, offers.value] = await Promise.all([
      unwrap(api.GET('/api/v1/printers')),
      unwrap(api.GET('/api/v1/offers')),
    ]);
  } catch {
    // The next time.
  }
}
/** By its number: the list may have been read again since. */
const forget = ({ id }: Offer) => (offers.value = offers.value.filter((one) => one.id !== id));
const reload = () => Promise.all([load(), look()]);
/** Someone says where the job of a printer comes from. */
const claimed = ref<Printer>();
/** Where someone may say that a print comes from. */
const writable = computed(
  () => (canWrite.value && projects.value?.filter(({ role, files }) => role !== 'viewer' && files > 0)) || [],
);
let pace = 0;
if (session.features.includes('printer_source') && canCreate.value) {
  void look();
  pace = window.setInterval(look, PACE);
  document.addEventListener('visibilitychange', look);
}
onBeforeUnmount(() => {
  clearInterval(pace);
  document.removeEventListener('visibilitychange', look);
});
</script>

<template>
  <header>
    <h1>{{ t('nav.home') }}</h1>
    <div v-if="canCreate && projects" class="add">
      <UiButton @click="picker?.click()">{{ t('files.add') }}</UiButton>
      <!-- The button opens it: nobody meets it otherwise. -->
      <input ref="picker" type="file" :aria-label="t('files.add')" hidden multiple @change="pick" />
      <UiButton v-if="projects.length" variant="primary" @click="creating = true">
        {{ t('library.new') }}
      </UiButton>
    </div>
  </header>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <UiNotice v-if="nothingShared" kind="warning">{{ t('waiting.nothing_shared') }}</UiNotice>
  <UpdateQuestion v-if="projects && session.version && !session.version.asked" />
  <EmptyLibrary v-if="projects?.length === 0" @create="creating = true" />

  <div class="home" :class="{ few: beside }">
    <ActiveProjects v-if="wide && projects?.length" class="active" :projects="active" />
    <LastFiles v-if="beside" :files="files" />
    <PrinterStrip v-if="printers.length" :printers="printers" :claimable="writable.length > 0" @claim="claimed = $event" />

    <!-- What waits for an answer. It keeps its place when the screen turns, and what was chosen there. -->
    <div class="tasks">
      <OfferList :offers="offers" @answered="forget" @written="reload" />
      <SortSection v-if="canCreate && projects" :projects="places" @sorted="load" />
    </div>

    <div v-if="projects?.length && !beside" class="lists">
      <ActiveProjects v-if="!wide" :projects="active" />
      <LastPrints v-if="wide && printed" :prints="prints" />
      <LastFiles v-if="files.length" :files="files" />
      <LastPrints v-if="!wide && printed" :prints="prints" />
    </div>
  </div>

  <!-- Apart from the printers: it stays open when a tablet turns, and they change places. -->
  <ClaimDialog
    v-if="claimed"
    :key="claimed.id"
    :open="true"
    :printer="claimed"
    :projects="writable"
    @update:open="claimed = undefined"
    @claimed="look"
  />
  <DropZone v-if="canCreate" :text="t('waiting.drop')" @files="waiting.send" />
  <ProjectDialog v-model:open="creating" @saved="$router.push(`/projects/${$event.id}`)" />
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
}

.add {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.home,
.tasks,
.lists {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  /* None stretches: the titles of two columns would not stay on the same line. */
  align-items: start;
  gap: var(--space-6);
}

.lists {
  gap: var(--space-10);
}

.tasks:empty,
.lists:empty {
  display: none;
}

/*
 * On a computer: the projects, the printers at work, what waits for an answer, each on a line of its own.
 * Then the last prints and the last files, side by side.
 */
@media (width >= 64rem) {
  .home {
    gap: var(--space-10);
  }

  .tasks,
  .lists {
    column-gap: var(--space-12);
  }

  .tasks {
    row-gap: var(--space-8);
    grid-template-columns: repeat(auto-fit, minmax(min(40rem, 100%), 1fr));
  }

  /* A button stays in sight of the name it is about. */
  .tasks > :only-child {
    max-width: 90rem;
  }

  .lists {
    grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
  }

  /* A full line goes up to the edge of a very wide screen. */
  .home:not(.few) .active {
    --tile-most: 26rem;
  }

  .few {
    grid-template-columns: minmax(0, 1.6fr) minmax(20rem, 1fr);
    column-gap: var(--space-12);
  }

  .few > * {
    grid-column: 1 / -1;
  }

  .few > .active,
  .few > .active + * {
    grid-column: auto;
  }

  /* With a button or without, the titles of the two columns are on the same line. */
  .home :deep(section > header) {
    min-height: var(--touch);
  }
}
</style>
