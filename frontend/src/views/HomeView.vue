<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, type Printer, type PrintInProject, type ProjectSummary, type RecentFile, unwrap } from '@/api/client';
import PictureLink from '@/components/PictureLink.vue';
import ProjectTiles from '@/components/ProjectTiles.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import EmptyLibrary from './EmptyLibrary.vue';
import LastPrints from './home/LastPrints.vue';
import OfferList from './home/OfferList.vue';
import PrinterStrip from './home/PrinterStrip.vue';
import UpdateQuestion from './home/UpdateQuestion.vue';
import ProjectDialog from './project/ProjectDialog.vue';

/** Where work goes on: projects in progress, then the last files. Prints only for who has some. */
const SHOWN = 6;

const { t } = useI18n();
const { day } = useDates();
const { money } = useMeasures();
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

void run(async () => {
  const [found, recent, last] = await Promise.all([
    unwrap(api.GET('/api/v1/projects')),
    unwrap(api.GET('/api/v1/recent-files', { params: { query: { limit: SHOWN } } })),
    session.journal === 'used'
      ? unwrap(api.GET('/api/v1/prints', { params: { query: { limit: 4 } } }))
      : [],
  ]);
  projects.value = found;
  files.value = recent;
  prints.value = last;
});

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
const forget = (offer: Offer) => (offers.value = offers.value.filter((one) => one !== offer));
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

/** The cost of a sliced file, for those who follow it. */
const about = ({ project, created_at, cost }: RecentFile) =>
  [project, day(created_at), cost && t('cost.short', { price: money(cost.total, cost.currency) })].filter(Boolean).join(', ');
/** Whether the caller may write in the project of a file. */
const editable = (file: RecentFile) =>
  projects.value?.some(({ id, role }) => id === file.project_id && role !== 'viewer');
const addressOf = ({ project_id, file_id }: RecentFile) => ({
  path: `/projects/${project_id}`,
  query: { file: file_id },
});
</script>

<template>
  <header>
    <h1>{{ t('nav.home') }}</h1>
    <UiButton v-if="canCreate && projects?.length" variant="primary" @click="creating = true">
      {{ t('library.new') }}
    </UiButton>
  </header>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <UpdateQuestion v-if="projects && session.version && !session.version.asked" />
  <EmptyLibrary v-if="projects?.length === 0" @create="creating = true" />

  <PrinterStrip v-if="printers.length" :printers="printers" :projects="writable" @claimed="look" />
  <OfferList v-if="offers.length" :offers="offers" class="offers" @declined="forget" />

  <div v-if="projects?.length" class="columns">
    <UiSection :title="t('home.active')">
      <template #action>
        <RouterLink to="/projects">{{ t('home.all') }}</RouterLink>
      </template>
      <ProjectTiles v-if="active.length" class="tiles" :projects="active" />
      <p v-else class="muted">{{ t('home.no_active') }}</p>
    </UiSection>

    <UiSection v-if="files.length" class="files" :title="t('home.files')">
      <ul>
        <li v-for="file in files" :key="file.file_id">
          <PictureLink
            class="file"
            :to="addressOf(file)"
            :name="t('files.name_version', { name: file.name, number: file.number })"
            :project-id="file.project_id"
            :object="file.object"
          >
            {{ about(file) }}
          </PictureLink>
          <UiButton
            v-if="canWrite && file.role === 'sliced' && editable(file)"
            :aria-label="t('common.action_on', { action: t('prints.write'), subject: file.name })"
            @click="$router.push({ ...addressOf(file), query: { file: file.file_id, print: 'new' } })"
          >
            {{ t('prints.write') }}
          </UiButton>
        </li>
      </ul>
    </UiSection>

    <UiSection v-if="prints.length && canWrite" :title="t('home.prints')">
      <template #action>
        <RouterLink to="/prints">{{ t('home.all') }}</RouterLink>
      </template>
      <LastPrints :prints="prints" />
    </UiSection>
  </div>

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

/* As wide as what it says: its buttons stay next to it. */
.offers {
  max-width: 44rem;
}

.columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  align-items: start;
  gap: var(--space-10);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  --button-side: var(--space-4);

  display: flex;
  align-items: center;
  gap: var(--space-2);
  border-top: 1px solid var(--line);
}

li:last-child {
  border-bottom: 1px solid var(--line);
}

.file {
  flex: 1;
}

@media (width >= 64rem) {
  .columns {
    grid-template-rows: auto 1fr;
    grid-template-columns: minmax(0, 1.6fr) minmax(20rem, 1fr);
    column-gap: var(--space-12);
  }

  /* The prints come under the projects, whatever the length of this list. */
  .files {
    grid-row: 1 / span 2;
    grid-column: 2;
  }

  .tiles {
    --tile: 13rem;
  }
}
</style>
