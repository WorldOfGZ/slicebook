<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, shallowRef, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, connection as server, type ErrorCode, type Offer, type Photo, type Planned, type Project, PROJECT_STATUSES, type ProjectFile, type ProjectStatus, unwrap } from '@/api/client';
import { connection } from '@/browser';
import { plain } from '@/api/plain';
import type { Difference, Shown } from '@/components/ObjectViewer.vue';
import DropZone from '@/components/DropZone.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import CreditLine from '@/components/CreditLine.vue';
import TagList from '@/components/TagList.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSelect from '@/components/UiSelect.vue';
import { isCut } from '@/framing';
import { useSizes } from '@/i18n/format';
import { canOpen, hasSlicers } from '@/slicers';
import { useSession } from '@/stores/session';
import { HEAVY } from '@/three/read';
import { prepare } from '@/three/reader';
import { Refused } from '@/three/refused';

import CompareChoice from './CompareChoice.vue';
import CompleteSection from './CompleteSection.vue';
import CoverDialog from './CoverDialog.vue';
import { printable } from './again';
import { downloadProject } from './download';
import DownloadButton from './DownloadButton.vue';
import FileList from './FileList.vue';
import FilePanel from './FilePanel.vue';
import { before, type Chosen, currentOf, photosIn, pictureOf, sourceOf, standIns } from './files';
import LabelDialog from './LabelDialog.vue';
import LaterButton from './LaterButton.vue';
import LinksSection from './LinksSection.vue';
import MembersDialog from './MembersDialog.vue';
import NotesSection from './NotesSection.vue';
import PhotoDialog from './PhotoDialog.vue';
import PhotosSection from './PhotosSection.vue';
import PrintsSection from './PrintsSection.vue';
import ProjectDialog from './ProjectDialog.vue';
import ReprintDialog from './ReprintDialog.vue';
import ShareDialog from './ShareDialog.vue';
import ShareGate from './ShareGate.vue';
import SlicerButton from './SlicerButton.vue';
import UploadDialog from './UploadDialog.vue';
import VersionBand from './VersionBand.vue';

/** The part that draws objects is large: it only comes when there is one. */
const ObjectViewer = defineAsyncComponent(() => import('@/components/ObjectViewer.vue'));

const { t } = useI18n();
const size = useSizes();
const route = useRoute();
const router = useRouter();
const loading = useAction();
const removal = useAction();

const project = ref<Project>();
const id = computed(() => String(route.params.id));
const path = computed(() => ({ path: { project_id: id.value } }));

let asked = 0;
async function load(): Promise<void> {
  asked += 1;
  const turn = asked;
  await loading.run(async () => {
    const found = await unwrap(api.GET('/api/v1/projects/{project_id}', { params: path.value }));
    // Something may have changed meanwhile, or someone may have gone to another project.
    if (turn === asked) project.value = found;
  });
}
watch(
  id,
  () => {
    project.value = undefined;
    void load();
  },
  { immediate: true },
);

const canEdit = computed(() => !!project.value && project.value.role !== 'viewer');
const isOwner = computed(() => project.value?.role === 'owner');

/** What changes most often about a project, so it changes where it is read. */
const marking = useAction();
const statuses = computed(() => PROJECT_STATUSES.map((value) => ({ value, label: t(`library.filter_${value}`) })));
async function mark(status: ProjectStatus): Promise<void> {
  const before = project.value;
  if (!before) return;
  project.value = { ...before, status };
  const done = await marking.run(async () => {
    const saved = await unwrap(api.PATCH('/api/v1/projects/{project_id}', { params: { path: { project_id: before.id } }, body: { status } }));
    // Someone may have gone to another project, whose answer is on its way.
    if (id.value !== before.id) return;
    // What was asked before this still says the old one.
    asked += 1;
    project.value = saved;
  });
  if (!done && project.value?.id === before.id) project.value = { ...project.value, status: before.status };
}
watch(id, () => (marking.error.value = undefined));

/** The file and the version shown: the one that stands for the project, or the first, until one is chosen. */
const fileId = ref<string | undefined>(route.query.file?.toString());
const number = ref<number>();
const file = computed(
  () =>
    project.value?.files.find(({ id }) => id === fileId.value) ??
    project.value?.files.find(({ id }) => id === project.value?.cover) ??
    project.value?.files[0],
);
const version = computed(
  () =>
    file.value &&
    (file.value.versions.find((one) => one.number === number.value) ?? currentOf(file.value)),
);

const chosen = computed(
  () => file.value && version.value && { file: file.value, version: version.value },
);

/** On a computer, the main action is to open the file in a slicer, and downloading is one way more. */
const openable = computed(() => !!chosen.value && hasSlicers() && canOpen(chosen.value.file.name));

function select(next?: ProjectFile, nextNumber?: number): void {
  fileId.value = next?.id;
  number.value = nextNumber;
  // In the address too, so that the page comes back the same.
  if (next && route.query.file !== next.id) void router.replace({ query: { ...route.query, file: next.id } });
}
// The page stays when a search leads to another file, or to another project.
watch([id, () => route.query.file?.toString()], ([now, asked], [old]) => {
  if (now === old && (!asked || asked === fileId.value)) return;
  fileId.value = asked;
  number.value = undefined;
});

/** On a phone, the list is far below the object that it changes. */
const object = useTemplateRef<HTMLElement>('object');
function look(next: ProjectFile): void {
  select(next);
  const { top = 0, bottom = 0 } = object.value?.getBoundingClientRect() ?? {};
  if (bottom < (bottom - top) / 2) object.value?.scrollIntoView({ block: 'center' });
}

/** From the file to its line in the journal, or to what an object takes, further down. */
function see(id: string, block: 'center' | 'start' = 'center'): void {
  const there = document.getElementById(id);
  there?.focus({ preventScroll: true });
  there?.scrollIntoView({ block });
}

const journal = useTemplateRef<InstanceType<typeof PrintsSection>>('journal');
async function seePrint(id: string): Promise<void> {
  journal.value?.unfold(id);
  await nextTick();
  see(`print-${id}`);
}

/** What the list asks for a file, done where the file is shown: one sees what one deletes. */
const panel = useTemplateRef<InstanceType<typeof FilePanel>>('panel');
async function act(file: ProjectFile, task: 'file' | 'delete_file'): Promise<void> {
  if (file.id !== chosen.value?.file.id) select(file);
  await nextTick();
  panel.value?.start(task);
}

/** The plate shown. Those of a slicer project stand far from each other: one at a time. */
const plate = ref<number>();
const several = computed(() => (version.value?.details?.plates.length ?? 0) > 1);
const source = computed(
  () =>
    project.value &&
    chosen.value &&
    sourceOf(project.value, chosen.value, several.value ? (plate.value ?? 1) : undefined),
);

/** The largest files wait for a click. */
const accepted = ref<string>();
const heavy = computed(
  () =>
    !source.value?.light &&
    (version.value?.size ?? 0) > HEAVY &&
    accepted.value !== source.value?.url,
);

const comparing = ref(false);
/** The older version to compare with, once someone picked another one than the last. */
const picked = ref<number>();
const base = computed(() => chosen.value && before(chosen.value, picked.value));
const since = computed(() => (comparing.value ? base.value : undefined));
const previous = computed(() => {
  if (!project.value || !chosen.value || !since.value) return undefined;
  return sourceOf(project.value, { file: chosen.value.file, version: since.value });
});

/** The object on the whole screen is a place of its own, so that "back" leaves it. */
const large = computed({
  get: () => route.query.view === 'object',
  set: (value) => {
    if (value) void router.push({ query: { ...route.query, view: 'object' } });
    else if (window.history.state?.back) router.back();
    else void router.replace({ query: {} });
  },
});

const shown = shallowRef<Shown>();
const difference = shallowRef<Difference>();
/** The object is not there, and why when the server said it. */
const failed = shallowRef<{ code?: ErrorCode }>();
watch(
  [() => file.value?.id, () => version.value?.number, plate],
  ([nextFile, nextNumber], [oldFile, oldNumber]) => {
    shown.value = difference.value = undefined;
    failed.value = undefined;
    if (nextFile === oldFile && nextNumber === oldNumber) return;
    comparing.value = false;
    plate.value = picked.value = undefined;
  },
);
// What was found with another version says nothing of this one.
watch(() => base.value?.number, () => (difference.value = undefined));

function replace(changed: ProjectFile): void {
  if (!project.value) return;
  const files = project.value.files.map((one) => (one.id === changed.id ? changed : one));
  project.value = { ...project.value, files };
}

/**
 * What this page drew of a version. Nothing else is taken from the answer: it comes when it can, and
 * may have been written before a version that is on the page since.
 */
function drew(kept: ProjectFile, number: number, what: 'picture' | 'light'): void {
  const file = project.value?.files.find((one) => one.id === kept.id);
  const now = kept.versions.find((one) => one.number === number);
  if (!file || !now) return;
  const own = what === 'light' ? { light: now.light } : { picture: now.picture, shape: now.shape };
  const versions = file.versions.map((one) => (one.number === number ? { ...one, ...own } : one));
  replace({ ...file, versions });
}

/** Large objects whose light copies are being made in this page. */
const lightened = new Set<string>();

/**
 * Keep a light copy of a large object, so that nobody has to wait for the file again. The other
 * plates follow, unless this device is a phone: one that opens the project next has them ready.
 */
async function keepLight(now: Chosen, at: number | undefined, copy: Uint8Array): Promise<void> {
  const of = project.value;
  if (!of || !canEdit.value) return;
  const send = async (number: number, content: Uint8Array) => {
    const kept = await unwrap(
      api.PUT('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/light', {
        params: {
          path: { project_id: of.id, file_id: now.file.id, number: now.version.number },
          query: { plate: number },
        },
        ...plain(content),
      }),
    );
    drew(kept, now.version.number, 'light');
  };
  try {
    await send(at ?? 0, copy);
    const key = `${now.file.id} ${now.version.number}`;
    if (!at || lightened.has(key) || window.matchMedia('(pointer: coarse)').matches) return;
    lightened.add(key);
    for (const { number } of now.version.details?.plates ?? []) {
      if (number === at || now.version.light.includes(number)) continue;
      const source = sourceOf(of, now, number);
      const more = source && (await prepare(source));
      if (more) await send(number, more);
    }
  } catch {
    // The object is on screen. The copies will be made another time.
  }
}

/** Keep the picture of the object, for the library and for those who come next. */
async function onLoaded(object: Shown): Promise<void> {
  shown.value = object;
  const now = chosen.value;
  if (now && object.light && !now.version.light.includes(source.value?.plate ?? 0)) void keepLight(now, source.value?.plate, object.light);
  if (!now || !canEdit.value || comparing.value || (plate.value ?? 1) !== 1) return;
  const known = now.version.picture;
  if (known?.color === object.color && known.side === object.side) return;
  // Not while the object appears, and only if it is still there.
  await new Promise((resolve) => setTimeout(resolve, 400));
  if (shown.value !== object || comparing.value) return;
  // It takes a while: someone may have gone to another project when it is done.
  const at = { ...path.value.path, file_id: now.file.id, number: now.version.number };
  try {
    const { image, scale } = await object.draw();
    const kept = await unwrap(
      api.PUT('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/picture', {
        params: {
          path: at,
          query: { ...object.shape, scale, color: object.color, side: object.side },
        },
        ...plain(image),
      }),
    );
    drew(kept, now.version.number, 'picture');
  } catch {
    // The object is on screen. Its picture will be made another time.
  }
}

/** The file may be out of reach because a sign-in has ended, which only the server can tell. */
function onFailed(problem: unknown): void {
  failed.value = { code: (problem instanceof Refused && (problem.code as ErrorCode)) || undefined };
  server.onProblem?.(problem);
  void session.load();
}

/** The server reads sliced files in the background: look again until it is done. */
let next = 0;
watch(project, (now) => {
  clearTimeout(next);
  const reading = now?.files.some(({ versions }) =>
    versions.some(({ analysis }) => analysis === 'pending'),
  );
  if (reading) next = window.setTimeout(load, 1500);
});
onBeforeUnmount(() => clearTimeout(next));

/** The home page leads to what a printer proposes to write down. */
const offer = ref<Offer>();
const session = useSession();
const canWrite = computed(() => canEdit.value && session.journal !== 'off');
const printing = ref(false);
watch(
  () => [route.query.offer, !!project.value],
  async ([asked, ready]) => {
    if (!asked || !ready) return;
    void router.replace({ query: { ...route.query, offer: undefined } });
    try {
      const offers = await unwrap(api.GET('/api/v1/offers'));
      offer.value = offers.find(({ id: one }) => one === asked);
    } catch {
      // It is still on the home page.
    }
    const source = offer.value?.version;
    if (source) select(project.value?.files.find((one) => one.id === source.file_id), source.number);
    printing.value = !!offer.value && canWrite.value;
  },
  { immediate: true },
);
/** The next print has nothing to do with it. */
watch(printing, (now) => {
  if (!now) offer.value = again.value = undefined;
});

/** What the printer gets to make what is shown again. */
const reprint = computed(() => project.value && chosen.value && printable(project.value, chosen.value));
const reprinting = ref(false);
/** What was printed again, which may not be what the page shows. */
const again = shallowRef<{ chosen: Chosen; plate?: number }>();
const toWrite = computed(() => again.value ?? { chosen: chosen.value, plate: plate.value });
function writeAgain(plate?: number): void {
  if (!reprint.value) return;
  again.value = { chosen: reprint.value, plate };
  reprinting.value = false;
  printing.value = true;
}

/** What someone wants to print, once it is on the list. */
function planned(line: Planned): void {
  if (!project.value) return;
  const others = project.value.planned.filter(({ id }) => id !== line.id);
  project.value = { ...project.value, planned: [...others, line] };
}

/** The list of what is to be printed, and a label, lead to all it takes to print one version: "3", or "3.2" for a plate. */
watch(
  () => [route.query.print?.toString(), !!project.value] as const,
  async ([asked, ready]) => {
    if (!asked || !ready) return;
    void router.replace({ query: { ...route.query, print: undefined } });
    const [version, of] = asked.split('.').map(Number);
    // The version may be gone since: the one that stands for the file is then the best answer.
    number.value = version;
    // Another version puts the plate back to the first one.
    await nextTick();
    if (of) plate.value = of;
    reprinting.value = !!reprint.value;
  },
  { immediate: true },
);

/** A label is about what the printer gets, when there is something to print. */
const labelled = computed(() => reprint.value || chosen.value);
const labelling = ref(false);

const shareVisible = ref(false);
/** Nobody shares before an administrator allows it. Over plain HTTP, a link rarely works for a visitor: say why before. */
const gated = computed(
  () =>
    session.sharing !== 'on' ||
    (session.publicAddress ? !session.publicAddress.startsWith('https:') : connection() !== 'encrypted'),
);
const gateVisible = ref(false);
async function share(): Promise<void> {
  // An administrator may have allowed it since.
  if (session.sharing !== 'on') await session.load();
  gateVisible.value = gated.value;
  shareVisible.value = !gated.value;
}
const editing = ref(false);
const sharing = ref(false);
const deleting = ref(false);
const covering = ref(false);
/** The only object of a project stands for it by itself. A photo inside a 3MF never does. */
const hasChoice = computed(
  () => !!project.value && (standIns(project.value).length > 1 || project.value.files.some((file) => photosIn(file).length)),
);
const menu = computed(() => [
  ...(canEdit.value ? [{ label: t('project.edit'), act: () => (editing.value = true) }] : []),
  ...(canEdit.value && hasChoice.value
    ? [{ label: t('project.cover'), act: () => (covering.value = true) }]
    : []),
  // Nobody to give access to, on most instances.
  ...(session.alone && (project.value?.members.length ?? 0) < 2 ? [] : [{ label: t('members.title'), act: () => (sharing.value = true) }]),
  { label: t('project.export'), act: exportAll },
  ...(labelled.value ? [{ label: t('label.open'), act: () => (labelling.value = true) }] : []),
  ...(canEdit.value ? [{ label: t('trash.title'), act: () => void router.push('/trash') }] : []),
  ...(isOwner.value
    ? [{ label: t('project.delete'), danger: true, act: () => (deleting.value = true) }]
    : []),
]);

/** The photo that has just been chosen to stand for the project. */
const framing = ref<Photo>();

/**
 * An object that nobody looked at has no picture: it is opened, which makes one. A photo that lists
 * cut is opened too, to say which part they show.
 */
function covered(now: Project): void {
  project.value = now;
  framing.value = now.photos.find((photo) => photo.id === now.cover && isCut(photo));
  const chosen = standIns(now).find(({ id }) => id === now.cover);
  if (chosen && !chosen.object && !chosen.photoId) select(now.files.find(({ id }) => id === now.cover));
}

const leaving = useAction();
const exportAll = () => void leaving.run(() => downloadProject(id.value));
watch(id, () => (leaving.error.value = undefined));

async function remove(): Promise<void> {
  const done = await removal.run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}', { params: path.value })),
  );
  if (done) await router.replace('/projects');
}

/** Files on their way in, for a new version of a file or for anything. */
const uploading = ref(false);
const target = ref<ProjectFile>();
const dropped = ref<File[]>([]);

function upload(forFile?: ProjectFile, files: File[] = []): void {
  target.value = forFile;
  dropped.value = files;
  uploading.value = true;
}

/** What has just been sent is shown, even when another version is the good one. */
async function added(last: ProjectFile): Promise<void> {
  await load();
  select(last, last.versions.at(-1)?.number);
}

/** Files can be dropped anywhere on the page, or on the window that sends them. */
function drop(files: File[]): void {
  if (uploading.value) dropped.value = files;
  else upload(undefined, files);
}
</script>

<template>
  <UiEmpty
    v-if="loading.error.value && !project"
    :title="t('project.unavailable')"
    :text="t(`errors.${loading.error.value}`)"
  >
    <RouterLink to="/projects">{{ t('project.back') }}</RouterLink>
  </UiEmpty>

  <template v-if="project">
    <div class="stage" :class="{ bare: !file }">
      <header>
        <RouterLink to="/projects" class="back"><UiIcon name="back" />{{ t('library.title') }}</RouterLink>
        <div class="top">
          <h1>{{ project.title }}</h1>
          <UiMenu :label="t('project.menu')" :items="menu" />
        </div>
        <UiNotice v-if="leaving.error.value" kind="danger">
          <span role="alert">
            {{ t(leaving.error.value === 'file_missing' ? 'project.export_failed' : `errors.${leaving.error.value}`) }}
          </span>
        </UiNotice>
      </header>
      <div class="about">
        <UiSelect
          v-if="canEdit"
          class="status"
          :model-value="project.status"
          :label="t('project.status')"
          :options="statuses"
          inline
          @update:model-value="mark"
        />
        <p v-else class="muted">{{ t(`status.${project.status}`) }}</p>
        <UiNotice v-if="marking.error.value" kind="danger">
          <span role="alert">{{ t(`errors.${marking.error.value}`) }}</span>
        </UiNotice>
        <p v-if="project.description" class="description">{{ project.description }}</p>
        <CreditLine :of="project" />
        <TagList v-if="project.tags.length" :tags="project.tags" />
      </div>

      <div ref="object" class="object">
        <ObjectViewer
          v-if="file && version && source && !failed && !heavy"
          v-model:large="large"
          :name="t('files.name_version', { name: file.name, number: version.number })"
          :source="source"
          :previous="previous"
          :color="file.color"
          @loaded="onLoaded"
          @compared="difference = $event"
          @failed="onFailed"
          @uncompared="server.onProblem?.($event, 'warning')"
        >
          <template #waiting>
            <ProjectPicture :project-id="project.id" :object="chosen && pictureOf(chosen, plate)" :photo-id="null" full />
          </template>
          <!-- The same choice as next to the object, for when it has the whole screen. -->
          <CompareChoice
            v-if="chosen && base"
            v-model:comparing="comparing"
            :project-id="project.id"
            :chosen="chosen"
            :since="base.number"
            @pick="picked = $event"
          />
        </ObjectViewer>
        <template v-else>
          <ProjectPicture
            :project-id="project.id"
            :object="chosen && pictureOf(chosen, plate)"
            :photo-id="file ? null : project.photos[0]?.id"
            full
          />
          <UiButton v-if="source && heavy" @click="accepted = source.url">
            {{ t('viewer.show', { size: size(version?.size ?? 0) }) }}
          </UiButton>
          <p v-else-if="failed" class="muted">{{ t(failed.code ? `errors.${failed.code}` : 'viewer.failed') }}</p>
        </template>
      </div>

      <FilePanel
        v-if="file && version"
        ref="panel"
        class="panel"
        :project="project"
        :file="file"
        :version="version"
        :plate="plate ?? 1"
        :shown="shown"
        :since="since"
        :difference="difference"
        @changed="load"
        @replaced="replace"
        @select="select"
        @plate="plate = $event"
        @print="seePrint($event.id)"
        @complete="see('complete', 'start')"
      >
        <template #compare>
          <CompareChoice
            v-if="chosen && base"
            v-model:comparing="comparing"
            :project-id="project.id"
            :chosen="chosen"
            :since="base.number"
            @pick="picked = $event"
          />
        </template>
      </FilePanel>

      <FileList
        v-if="file"
        :key="project.id"
        class="list"
        :project="project"
        :current="file.id"
        :editable="canEdit"
        @select="look"
        @act="act"
        @add="upload()"
      />

      <VersionBand
        v-if="file && version"
        class="band"
        :project-id="project.id"
        :file="file"
        :current="version.number"
        @select="select(file, $event)"
      />

      <div class="actions">
        <SlicerButton v-if="chosen && openable" :project="project" :chosen="chosen" />
        <UiButton v-if="canEdit" :variant="openable ? 'secondary' : 'primary'" @click="upload(file)">
          {{ t(file ? 'files.add_version' : 'files.add') }}
        </UiButton>
        <UiButton v-if="reprint" @click="reprinting = true">{{ t('reprint.title') }}</UiButton>
        <!-- What is not sliced can be wanted too. -->
        <LaterButton
          v-else-if="chosen && canWrite"
          :project="project"
          :chosen="chosen"
          :plate="several ? (plate ?? 1) : undefined"
          @added="planned"
        />
        <DownloadButton v-if="chosen && !openable" class="download" :project="project" :chosen="chosen" />
        <UiButton
          v-if="file && isOwner"
          :variant="gated ? 'muted' : 'secondary'"
          :aria-haspopup="gated ? 'dialog' : undefined"
          @click="share"
        >
          {{ t('shares.share') }}
        </UiButton>
        <UiButton v-if="file && canWrite" @click="printing = true">{{ t('prints.add') }}</UiButton>
        <p v-if="!file" class="muted">{{ t(canEdit ? 'files.empty' : 'files.empty_viewer') }}</p>
        <p v-if="!file && canEdit" class="muted pointer">{{ t('files.drop_anywhere') }}</p>
      </div>
    </div>

    <div class="sections">
      <div>
        <NotesSection :project="project" :editable="canEdit" @changed="load" />
        <PrintsSection
          v-if="session.journal !== 'off'"
          ref="journal"
          v-model:adding="printing"
          :project="project"
          :chosen="toWrite.chosen"
          :plate="toWrite.plate"
          :offer="offer"
          :editable="canWrite"
          @changed="load"
          @complete="see('complete', 'start')"
        />
      </div>
      <div>
        <PhotosSection :project="project" :editable="canEdit" @changed="load" />
        <CompleteSection :project="project" :editable="canEdit" @changed="load" />
        <LinksSection :project="project" :editable="canEdit" @changed="load" />
      </div>
    </div>

    <DropZone v-if="canEdit" :text="t('files.drop', { title: project.title })" @files="drop" />
    <ProjectDialog v-model:open="editing" :project="project" @saved="project = $event" />
    <ShareGate v-if="isOwner" v-model:open="gateVisible" @proceed="shareVisible = true" />
    <ShareDialog v-if="isOwner" v-model:open="shareVisible" :project="project" :chosen="chosen" />
    <ReprintDialog
      v-if="reprint"
      v-model:open="reprinting"
      :project="project"
      :chosen="reprint"
      :shown-plate="reprint.version === version ? plate : undefined"
      :editable="canWrite"
      @write="writeAgain"
      @planned="planned"
    />
    <LabelDialog
      v-if="labelled"
      v-model:open="labelling"
      :project="project"
      :chosen="labelled"
      :plate="(labelled.version.details?.plates.length ?? 0) > 1 ? (labelled.version === version && plate) || 1 : undefined"
    />
    <MembersDialog v-model:open="sharing" :project="project" @changed="project = $event" />
    <CoverDialog v-model:open="covering" :project="project" @chosen="covered" />
    <PhotoDialog v-model="framing" :project-id="project.id" editable @changed="load" />
    <UploadDialog
      v-model:open="uploading"
      :project="project"
      :target="target"
      :dropped="dropped"
      @added="added"
    />
    <UiConfirm
      v-model:open="deleting"
      :title="t('project.delete_title', { title: project.title })"
      :text="t('project.delete_text')"
      :action="t('project.delete')"
      :busy="removal.busy.value"
      :error="removal.error.value"
      @confirm="remove"
    />
  </template>
</template>

<style scoped>
.stage {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-6);
}

header,
.about {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-2);
}

.about {
  margin-top: calc(var(--space-4) * -1);
}

.top {
  display: flex;
  align-items: start;
  gap: var(--space-2);
}

h1 {
  min-width: 0;
  overflow-wrap: anywhere;
}

/* In the middle of the first line of the title, whatever its size */
.top :deep(.trigger) {
  margin-top: calc((var(--text-display) - var(--touch)) / 2);
}

.back {
  display: inline-flex;
  align-items: center;
  justify-self: start;
  gap: var(--space-2);
  min-height: var(--touch);
  text-decoration: none;
}

/* As easy to touch as any other, and no higher than the text that it stands for. Its first letter is
   above the one of the description: browsers add a space of their own before it. */
.status {
  justify-self: start;
  margin-block: calc((var(--touch) - 1lh) / -2);
  margin-left: calc(var(--space-1) * -2);
}

.description {
  max-width: 34rem;
  white-space: pre-line;
}

.object {
  display: grid;
  place-content: center;
  place-items: center;
  gap: var(--space-3);
  min-width: 0;
}

.object:has(canvas) {
  place-content: stretch;
  place-items: stretch;
  height: min(24rem, 55dvh);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.actions > .primary {
  flex: 1 0 auto;
}

/* What went wrong needs the whole line, and the button does not. */
.download:has([role='alert']) {
  flex: 1 0 100%;
  justify-items: start;
}

/* Edge to edge, like the front of a workbench */
.band {
  margin-inline: calc(var(--gutter) * -1);
  padding-inline: var(--gutter);
}

.sections,
.sections > div {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-10);
}

.list {
  order: 3;
}

/* Nothing can be dropped with a finger. */
@media (pointer: coarse) {
  .pointer {
    display: none;
  }
}

@media (width >= 40rem) {
  .actions > .primary {
    flex: none;
  }
}

@media (width >= 64rem) {
  .stage {
    grid-template:
      'header header panel' auto
      'about object panel' auto
      'list object panel' 1fr
      'actions object panel' auto
      'band band band' auto / minmax(20rem, 24rem) minmax(0, 1fr) minmax(16rem, 20rem);
    column-gap: var(--space-10);
    /* The object takes the height of a large screen, and leaves the versions in sight. */
    min-height: clamp(32rem, 78dvh, 64rem);
  }

  .stage.bare {
    grid-template:
      'header header' auto
      'about object' 1fr
      'actions object' auto / minmax(21rem, 1fr) minmax(0, 1.6fr);
    min-height: 26rem;
  }

  .sections {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: var(--space-12);
    padding-top: var(--space-4);
  }

  header {
    grid-area: header;
  }

  .about {
    grid-area: about;
  }

  .object {
    grid-area: object;
  }

  .object:has(canvas) {
    height: auto;
    min-height: 28rem;
  }

  .panel {
    grid-area: panel;
  }

  .list {
    grid-area: list;
  }

  .actions {
    grid-area: actions;
    align-self: end;
  }

  .band {
    grid-area: band;
  }
}
</style>
