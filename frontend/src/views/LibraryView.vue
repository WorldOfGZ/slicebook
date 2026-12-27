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
import { useScreen } from '@/screen';
import { useSession } from '@/stores/session';

import ArticlesPanel from './articles/ArticlesPanel.vue';
import EmptyLibrary from './EmptyLibrary.vue';
import MissingPictures from './MissingPictures.vue';
import ProjectDialog from './project/ProjectDialog.vue';

/** Everyone's projects, and beside them what they share: the articles that are bought for them. */
const props = withDefaults(defineProps<{ view?: 'projects' | 'articles' }>(), { view: 'projects' });
const { t, locale } = useI18n();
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
const standing = computed(
  () => projects.value?.filter(({ status }) => (filter.value === 'current' ? status !== 'archived' : status === filter.value)) ?? [],
);

const route = useRoute();
const router = useRouter();

const views = computed(() => [
  { value: 'projects' as const, label: t('library.title') },
  { value: 'articles' as const, label: t('articles.title') },
]);
const showing = computed({
  get: () => props.view,
  set: (value) => void router.push(value === 'articles' ? '/projects/articles' : '/projects'),
});
/** On a phone, the title and the two views fill their line: the button goes to the line under it. */
const wide = useScreen('(width >= 40rem)');
/** At the same place in both views, so that only its words change. An empty list has a button of its own. */
const panel = useTemplateRef<InstanceType<typeof ArticlesPanel>>('panel');
const main = computed(() => {
  if (!canCreate.value) return undefined;
  if (showing.value === 'articles') return panel.value?.filled ? { label: t('articles.new'), act: () => panel.value?.describe() } : undefined;
  return projects.value?.length ? { label: t('library.new'), act: () => (creating.value = true) } : undefined;
});

/** In the address, so that a tag can be linked to. */
const tag = computed({
  get: () => route.query.tag?.toString() ?? '',
  set: (value) => void router.replace({ query: { ...route.query, tag: value || undefined } }),
});
/** Those of the projects in sight, and how many have each. The one that is chosen stays in the list. */
const tags = computed(() => {
  const counts = new Map(tag.value ? [[tag.value, 0]] : []);
  for (const one of standing.value.flatMap((project) => project.tags)) counts.set(one, (counts.get(one) ?? 0) + 1);
  const names = [...counts].sort(([a], [b]) => a.localeCompare(b, locale.value));
  return [
    { value: '', label: t('library.every_tag') },
    ...names.map(([value, count]) => ({ value, label: t('library.tag_count', { tag: value, count }) })),
  ];
});

/** The last changed first, unless this browser remembers another order. */
const ORDER = 'slicebook.order';
const ORDERS = ['changed', 'created', 'name', 'size'] as const;
type Order = (typeof ORDERS)[number];
const order = ref<Order>(ORDERS.find((one) => one === localStorage.getItem(ORDER)) ?? 'changed');
watch(order, (value) => localStorage.setItem(ORDER, value));

/** What each one takes, asked for once someone wants it: the server then looks at its disk. */
const sizes = ref<Record<string, number>>();
const weighing = useAction();
const weigh = () =>
  weighing.run(async () => {
    sizes.value = await unwrap(api.GET('/api/v1/projects/sizes'));
  });
watch(order, (value) => value === 'size' && void weigh(), { immediate: true });
const weightOf = ({ id }: ProjectSummary) => sizes.value?.[id] ?? 0;

const orders = computed(() => ORDERS.map((value) => ({ value, label: t(`library.order_${value}`) })));
const COMPARE: Record<Order, (a: ProjectSummary, b: ProjectSummary) => number> = {
  changed: (a, b) => b.updated_at.localeCompare(a.updated_at),
  created: (a, b) => b.created_at.localeCompare(a.created_at),
  // "Part 2" comes before "Part 10".
  name: (a, b) => a.title.localeCompare(b.title, locale.value, { numeric: true }),
  size: (a, b) => weightOf(b) - weightOf(a),
};
const shown = computed(
  () =>
    projects.value &&
    standing.value.filter(({ tags: own }) => !tag.value || own.includes(tag.value)).sort(COMPARE[order.value]),
);
function seeAll(): void {
  filter.value = 'current';
  tag.value = '';
}
const canCreate = computed(() => session.account?.role !== 'viewer');

/** What one rarely needs. As on the page of a project, whose menu also leads to the trash. */
const pictures = useTemplateRef<InstanceType<typeof MissingPictures>>('pictures');
const menu = computed(() => [
  ...(session.isAdmin ? [{ label: t('library.import'), act: () => void router.push('/settings/import') }] : []),
  // Most of them come from an import.
  ...(pictures.value?.missing
    ? [{ label: t('undrawn.draw'), note: String(pictures.value.missing), act: pictures.value.start }]
    : []),
  ...(canCreate.value ? [{ label: t('trash.title'), act: () => void router.push('/trash') }] : []),
]);

const load = () =>
  run(async () => {
    projects.value = await unwrap(api.GET('/api/v1/projects'));
  });
watch(showing, (now) => now === 'projects' && !projects.value && void load(), { immediate: true });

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
const measure = () => (tile.value = list.value?.querySelector('li')?.clientWidth ?? tile.value);
watch([shown, scale, showing], () => nextTick(measure), { flush: 'post' });
onMounted(() => window.addEventListener('resize', measure));
onBeforeUnmount(() => window.removeEventListener('resize', measure));
</script>

<template>
  <header>
    <div class="title">
      <h1>{{ t('library.title') }}</h1>
      <UiMenu v-if="(projects || showing === 'articles') && menu.length" :label="t('library.menu')" :items="menu" />
    </div>
    <UiButton v-if="wide && main" variant="primary" @click="main.act">{{ main.label }}</UiButton>
    <UiSegments v-model="showing" :label="t('library.view')" :options="views" />
  </header>

  <div v-if="showing === 'projects' && projects?.length" class="tools">
    <UiSelect v-model="filter" class="choice" :label="t('library.filter')" :options="filters" bare />
    <UiSelect v-if="tags.length > 1" v-model="tag" class="choice" :label="t('library.tag')" :options="tags" bare />
    <UiSelect v-model="order" class="choice" :label="t('library.order')" :options="orders" bare />
    <UiButton v-if="!wide && main" class="choice" variant="primary" @click="main.act">{{ main.label }}</UiButton>
    <div v-if="widest" class="scale">
      <span v-if="ruler" class="ruler">
        <span class="line" :style="{ width: `${ruler.width}px` }" />{{ millimetres(ruler.length) }}
      </span>
      <UiSegments v-model="scale" :label="t('library.scale')" :options="scales" />
    </div>
  </div>
  <!-- It goes on drawing while one looks at the articles. -->
  <MissingPictures v-if="canCreate && projects?.length" ref="pictures" @drawn="load" />
  <ArticlesPanel v-if="showing === 'articles'" ref="panel" />
  <template v-else>
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <UiNotice v-else-if="order === 'size' && weighing.error.value" kind="danger">{{ t(`errors.${weighing.error.value}`) }}</UiNotice>
    <EmptyLibrary v-if="projects?.length === 0" @create="creating = true" />
    <p v-else-if="shown?.length === 0" class="nothing">
      <span class="muted">{{ t('library.none') }}</span>
      <button v-if="tag || filter !== 'current'" type="button" class="link" @click="seeAll">{{ t('library.see_all') }}</button>
    </p>
    <div v-else-if="shown" ref="list">
      <ProjectTiles :projects="shown" :share-of="shareOf" :sizes="order === 'size' ? sizes : undefined" />
    </div>
  </template>

  <ProjectDialog v-model:open="creating" @saved="$router.push(`/projects/${$event.id}`)" />
</template>

<style scoped>
header,
.tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

/* On a phone, the two views stand beside the title, or under it where they would cut it in two. */
header {
  gap: var(--space-3) var(--space-2);
}

.title {
  display: flex;
  flex: 1;
  align-items: center;
  gap: var(--space-1);
}

h1 {
  white-space: nowrap;
}

/* On a phone, two on a line */
.choice {
  flex: 1 1 9rem;
}

.scale {
  display: flex;
  flex: 1 1 100%;
  flex-wrap: wrap;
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

.nothing {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
}

.link {
  padding: 0;
  border: 0;
  background: none;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

@media (width >= 40rem) {
  header {
    gap: var(--space-3);
  }

  .title {
    gap: var(--space-2);
  }

  .choice {
    flex: none;
    max-width: 16rem;
  }

  .scale {
    flex: none;
    margin-left: auto;
  }
}
</style>
