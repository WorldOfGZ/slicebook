<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, PROJECT_STATUSES, type ProjectStatus, type ProjectSummary, unwrap } from '@/api/client';
import ProjectTiles from '@/components/ProjectTiles.vue';
import UiButton from '@/components/UiButton.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSegments from '@/components/UiSegments.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import EmptyLibrary from './EmptyLibrary.vue';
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
/** In the address, so that a tag can be linked to. */
const route = useRoute();
const tag = computed(() => route.query.tag?.toString());
const shown = computed(() =>
  projects.value?.filter(
    ({ status, tags }) =>
      (!tag.value || tags.includes(tag.value)) &&
      (filter.value === 'current' ? status !== 'archived' : status === filter.value),
  ),
);
const canCreate = computed(() => session.account?.role !== 'viewer');

/** What one rarely needs. As on the page of a project, whose menu also leads to the trash. */
const router = useRouter();
const menu = computed(() => [
  ...(session.isAdmin ? [{ label: t('library.import'), act: () => void router.push('/settings/import') }] : []),
  ...(canCreate.value ? [{ label: t('trash.title'), act: () => void router.push('/trash') }] : []),
]);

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
</script>

<template>
  <header>
    <div class="title">
      <h1>{{ t('library.title') }}</h1>
      <UiMenu v-if="projects && menu.length" :label="t('library.menu')" :items="menu" />
    </div>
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

  <p v-if="tag" class="tag">
    <span>{{ t('library.tagged', { tag }) }}</span>
    <RouterLink to="/projects">{{ t('library.untag') }}</RouterLink>
  </p>
  <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  <EmptyLibrary v-if="projects?.length === 0" @create="creating = true" />
  <p v-else-if="shown?.length === 0" class="muted">{{ t('library.none') }}</p>
  <div v-else-if="shown" ref="list">
    <ProjectTiles :projects="shown" :share-of="shareOf" />
  </div>

  <ProjectDialog v-model:open="creating" @saved="$router.push(`/projects/${$event.id}`)" />
</template>

<style scoped>
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.title {
  display: flex;
  flex: 1 1 100%;
  align-items: center;
  gap: var(--space-2);
}

.filter {
  flex: 1 1 9rem;
}

/* On a phone, under the filter and the button */
.scale {
  display: flex;
  flex: 1 1 100%;
  flex-wrap: wrap;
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

.tag {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
}

@media (width >= 40rem) {
  .title {
    flex: 1;
  }

  .filter,
  .scale {
    flex: none;
    order: 0;
  }
}
</style>
