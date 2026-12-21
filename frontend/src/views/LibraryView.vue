<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, PROJECT_STATUSES, type ProjectStatus, type ProjectSummary, unwrap } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSegments from '@/components/UiSegments.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import ProjectDialog from './project/ProjectDialog.vue';

const { t } = useI18n();
const session = useSession();
const { error, run } = useAction();

const projects = ref<ProjectSummary[]>();
const creating = ref(false);
/** Archived projects are out of the way until someone asks for them. */
const filter = ref<ProjectStatus | 'current'>('current');

const filters = computed(() =>
  (['current', ...PROJECT_STATUSES] as const).map((value) => ({
    value,
    label: t(`library.filter_${value}`),
  })),
);
const shown = computed(() =>
  projects.value?.filter(({ status }) =>
    filter.value === 'current' ? status !== 'archived' : status === filter.value,
  ),
);
const canCreate = computed(() => session.account?.role !== 'viewer');

void run(async () => {
  projects.value = await unwrap(api.GET('/api/v1/projects'));
});

/** Objects at the same scale by default, as they would stand side by side. */
const SCALE = 'slicebook.scale';
const scale = ref<'same' | 'fitted'>(localStorage.getItem(SCALE) === 'fitted' ? 'fitted' : 'same');
watch(scale, (value) => localStorage.setItem(SCALE, value));
const scales = computed(() => [
  { value: 'same' as const, label: t('library.scale_same') },
  { value: 'fitted' as const, label: t('library.scale_fitted') },
]);

/** Width of the picture of an object, in mm. */
function widthOf({ object }: ProjectSummary): number {
  return object?.picture ? object.picture.width * object.picture.scale : 0;
}
const widest = computed(() => Math.max(0, ...(shown.value ?? []).map(widthOf)));
const shareOf = (project: ProjectSummary) =>
  scale.value === 'same' && widest.value ? widthOf(project) / widest.value : 1;

/** A round length to compare with, and what it takes on screen. */
const { millimetres } = useMeasures();
const list = useTemplateRef<HTMLElement>('list');
const tile = ref(0);
const ruler = computed(() => {
  if (scale.value !== 'same' || !widest.value || !tile.value) return undefined;
  const perMm = tile.value / widest.value;
  const length = [200, 100, 50, 20, 10, 5].find((mm) => mm * perMm <= 90) ?? 1;
  return { length, width: length * perMm };
});
const measure = () => (tile.value = list.value?.querySelector('li')?.clientWidth ?? 0);
watch([shown, scale], () => nextTick(measure), { flush: 'post' });
onMounted(() => window.addEventListener('resize', measure));
onBeforeUnmount(() => window.removeEventListener('resize', measure));

function describe({ files, version, status }: ProjectSummary): string {
  const content = version ? t('library.version', { number: version }) : t('library.files', files);
  return `${content}, ${t(`status.${status}`)}`;
}
</script>

<template>
  <header>
    <h1>{{ t('library.title') }}</h1>
    <UiSelect
      v-if="projects?.length"
      v-model="filter"
      class="filter"
      :label="t('library.filter')"
      :options="filters"
      bare
    />
    <div v-if="widest" class="scale">
      <span v-if="ruler" class="ruler">
        <span class="line" :style="{ width: `${ruler.width}px` }" />{{ millimetres(ruler.length) }}
      </span>
      <UiSegments v-model="scale" :label="t('library.scale')" :options="scales" />
    </div>
    <UiButton v-if="canCreate && projects?.length" variant="primary" @click="creating = true">
      {{ t('library.new') }}
    </UiButton>
  </header>

  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <UiEmpty
    v-if="projects?.length === 0"
    :title="t('library.empty')"
    :text="t(canCreate ? 'library.empty_text' : 'library.empty_viewer')"
  >
    <UiButton v-if="canCreate" variant="primary" @click="creating = true">
      {{ t('library.new') }}
    </UiButton>
    <RouterLink v-if="!session.account?.two_step" to="/settings">{{ t('two_step.turn_on') }}</RouterLink>
    <RouterLink v-if="session.isAdmin" to="/settings/people">{{ t('people.invite') }}</RouterLink>
  </UiEmpty>
  <p v-else-if="shown?.length === 0" class="muted">{{ t('library.none') }}</p>
  <ul v-else ref="list">
    <li v-for="project in shown" :key="project.id">
      <RouterLink :to="`/projects/${project.id}`">
        <ProjectPicture
          :project-id="project.id"
          :object="project.object"
          :photo-id="project.cover"
          :share="shareOf(project)"
        />
        <strong>{{ project.title }}</strong>
        <span class="muted">{{ describe(project) }}</span>
      </RouterLink>
    </li>
  </ul>

  <RouterLink v-if="canCreate && projects" to="/trash" class="trash">{{ t('trash.title') }}</RouterLink>

  <ProjectDialog v-model:open="creating" @saved="$router.push(`/projects/${$event.id}`)" />
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

h1 {
  flex: 1 1 100%;
}

.filter {
  flex: 1 1 9rem;
}

/* On a phone, under the filter and the button */
.scale {
  display: flex;
  flex: 1 1 100%;
  order: 1;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.ruler {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
  white-space: nowrap;
}

.line {
  height: var(--space-2);
  border: solid var(--text);
  border-width: 0 1px;
}

.line::before {
  display: block;
  height: 50%;
  border-bottom: 1px solid var(--text);
  content: '';
}

ul {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9.5rem, 100%), 1fr));
  gap: var(--space-8) var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li a {
  display: grid;
  border-radius: var(--radius-md);
  text-decoration: none;
}

li strong {
  margin-top: var(--space-3);
  font-weight: var(--weight-title);
  line-height: 1.3;
}

li a:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

li .muted {
  font-size: var(--text-sm);
}

.trash {
  align-self: start;
  display: inline-flex;
  align-items: center;
  min-height: var(--touch);
  margin-top: auto;
}

@media (width >= 40rem) {
  h1 {
    flex: 1;
  }

  .filter,
  .scale {
    flex: none;
    order: 0;
  }

  ul {
    grid-template-columns: repeat(auto-fill, minmax(16rem, 1fr));
    gap: var(--space-12) var(--space-10);
  }

  li strong {
    font-size: var(--text-lg);
  }
}
</style>
