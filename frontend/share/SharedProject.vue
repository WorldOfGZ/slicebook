<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { isPlain } from '@/browser';
import CreditLine from '@/components/CreditLine.vue';
import FileName from '@/components/FileName.vue';
import MarkdownText from '@/components/MarkdownText.vue';
import UiButton from '@/components/UiButton.vue';
import { framed } from '@/framing';
import { useMeasures, useSizes } from '@/i18n/format';
import { formatOf } from '@/three/read';

import { address, download, type PublicFile, type PublicView } from './link';

/** A project without its workshop: objects, files, notes and photos. */
const props = defineProps<{ view: PublicView }>();
const ObjectViewer = defineAsyncComponent(() => import('@/components/ObjectViewer.vue'));

const { t } = useI18n();
const size = useSizes();
const { size: dimensions, duration, grams } = useMeasures();

/** Beyond this size, an object is only downloaded when someone asks for it. */
const HEAVY = 60_000_000;

const chosen = ref<PublicFile | undefined>(
  props.view.files.find(({ id }) => id === props.view.first) ??
    props.view.files.find(({ name }) => formatOf(name)) ??
    props.view.files[0],
);
const failed = ref(false);
watch(chosen, () => (failed.value = false));

const source = computed(() => {
  const file = chosen.value;
  const format = file && formatOf(file.name);
  if (!file || !format || failed.value) return undefined;
  const plate = file.plates.length > 1 ? 1 : undefined;
  const at = String(plate ?? 0);
  const light = file.light.includes(Number(at)) ? address(`light/${file.id}`, file.key, { plate: at }) : undefined;
  if (!light && file.size > HEAVY) return undefined;
  return { url: address(`files/${file.id}`, file.key, { view: '1' }), format, plate, light, side: file.side };
});

function pictureOf(file: PublicFile): string | undefined {
  if (file.picture) return address(`picture/${file.id}`, file.key);
  const plate = file.plates.find(({ picture }) => picture);
  return plate && address(`picture/${file.id}`, file.key, { plate: String(plate.number) });
}
const picture = computed(() => chosen.value && pictureOf(chosen.value));

function describe(file: PublicFile): string {
  const seconds = file.plates.reduce((sum, plate) => sum + (plate.seconds ?? 0), 0);
  const weight = file.plates.reduce((sum, plate) => sum + (plate.grams ?? 0), 0);
  const filaments = [...new Set(file.plates.flatMap((plate) => plate.filaments))].join(' + ');
  return [
    file.shape && dimensions(file.shape),
    seconds && duration(seconds),
    weight && grams(weight),
    filaments,
    size(file.size),
  ]
    .filter(Boolean)
    .join(', ');
}

/** What is being asked for, and what could not be had. */
const asked = ref<string>();
const refused = ref<string>();
async function take(path: string, key: string | null, event: MouseEvent): Promise<void> {
  if (!isPlain(event)) return;
  event.preventDefault();
  asked.value = path;
  refused.value = undefined;
  try {
    await download(path, key);
  } catch {
    refused.value = path;
  } finally {
    asked.value = undefined;
  }
}

/** The whole screen for the object. "Back" leaves it, without storing anything. */
const large = ref(false);
function enlarge(value: boolean): void {
  if (value) window.history.pushState({ large: true }, '');
  else if (window.history.state?.large) window.history.back();
  large.value = value;
}
const onBack = () => (large.value = false);
onMounted(() => window.addEventListener('popstate', onBack));
onBeforeUnmount(() => window.removeEventListener('popstate', onBack));
</script>

<template>
  <main>
    <div class="stage" :class="{ bare: !source && !picture }">
      <header>
        <h1>{{ view.title }}</h1>
        <p v-if="view.description" class="description">{{ view.description }}</p>
        <CreditLine :of="view" />
        <div v-if="view.files.length > 1">
          <UiButton variant="primary" :href="address('all', view.key)" download :busy="asked === 'all'" @click="take('all', view.key, $event)">
            {{ t('share.download_all') }}
          </UiButton>
        </div>
        <p v-if="refused === 'all'" class="error" role="alert">{{ t('share.download_failed') }}</p>
      </header>

      <div v-if="source || picture" class="object">
        <ObjectViewer
          v-if="source && chosen"
          :name="chosen.name"
          :source="source"
          :large="large"
          :color="chosen.color"
          @update:large="enlarge"
          @failed="failed = true"
        >
          <template v-if="picture" #waiting><img :src="picture" alt="" /></template>
        </ObjectViewer>
        <img v-else :src="picture" alt="" />
      </div>

      <section v-if="view.files.length" class="files" :aria-label="t('share.files')">
        <h2 v-if="view.files.length > 1">{{ t('share.files') }}</h2>
        <ul>
          <li v-for="file in view.files" :key="file.id">
            <button
              type="button"
              :aria-current="(view.files.length > 1 && file === chosen) || undefined"
              @click="chosen = file"
            >
              <strong><FileName :name="file.name" /></strong>
              <span class="muted">{{ describe(file) }}</span>
            </button>
            <UiButton
              :variant="view.files.length > 1 ? 'secondary' : 'primary'"
              :href="address(`files/${file.id}`, file.key)"
              download
              :aria-label="t('share.download_one', { name: file.name })"
              :busy="asked === `files/${file.id}`"
              @click="take(`files/${file.id}`, file.key, $event)"
            >
              {{ t('share.download') }}
            </UiButton>
            <p v-if="refused === `files/${file.id}`" class="error" role="alert">{{ t('share.download_failed') }}</p>
          </li>
        </ul>
      </section>
    </div>

    <div v-if="view.notes.length || view.photos.length || view.links.length" class="more">
      <div v-if="view.notes.length" class="column">
        <article v-for="(note, index) in view.notes" :key="index">
          <h2>{{ note.title }}</h2>
          <MarkdownText :text="note.content" />
        </article>
      </div>
      <div v-if="view.photos.length || view.links.length" class="column">
        <section v-if="view.photos.length">
          <h2>{{ t('share.photos') }}</h2>
          <ul class="photos">
            <li v-for="photo in view.photos" :key="photo.id">
              <a :href="address(`photo/${photo.id}`, photo.key)" target="_blank">
                <img :src="address(`photo/${photo.id}`, photo.key, { small: '1' })" :alt="photo.caption || t('share.photo')" :style="framed(photo.framing)" loading="lazy" />
              </a>
              <span v-if="photo.caption" class="muted">{{ photo.caption }}</span>
            </li>
          </ul>
        </section>
        <section v-if="view.links.length">
          <h2>{{ t('share.links') }}</h2>
          <ul>
            <li v-for="link in view.links" :key="link.url">
              <a :href="link.url" target="_blank" rel="noopener noreferrer">{{ link.title }}</a>
            </li>
          </ul>
        </section>
      </div>
    </div>
    <footer class="muted">
      <p v-if="view.contact">{{ t('share.contact', { contact: view.contact }) }}</p>
      <p>{{ t('share.made_with') }}</p>
    </footer>
  </main>
</template>

<style scoped>
main {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto 1fr auto;
  gap: var(--space-10);
  min-height: 100dvh;
  padding: var(--space-8) var(--gutter) var(--space-4);
}

.stage,
.column,
article,
section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-4);
}

.stage {
  gap: var(--space-6);
}

header {
  display: grid;
  align-content: start;
  gap: var(--space-4);
}

h1 {
  overflow-wrap: anywhere;
}

.description {
  max-width: 34rem;
  white-space: pre-line;
}

.object {
  display: grid;
  place-items: stretch;
  height: min(26rem, 60dvh);
}

.object > img,
.object :deep(.waiting img) {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.files li {
  --button-side: var(--space-4);

  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-4);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

.files li:last-child {
  border-bottom: 1px solid var(--line);
}

.files button {
  display: grid;
  flex: 1 1 12rem;
  min-width: 0;
  padding: var(--space-2) var(--space-3);
  border: 0;
  background: none;
  overflow-wrap: anywhere;
  text-align: left;
  cursor: pointer;
}

.error {
  flex: 1 0 100%;
  color: var(--danger);
}

.files button[aria-current] {
  box-shadow: inset 4px 0 0 var(--action);
}

.files button:hover {
  background: var(--surface-hover);
}

.files strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.more {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: start;
  gap: var(--space-10);
}

.column {
  gap: var(--space-8);
}

.photos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9rem, 100%), 1fr));
  gap: var(--space-4);
}

.photos img {
  display: block;
  width: 100%;
  border-radius: var(--radius-md);
  aspect-ratio: 4 / 3;
  object-fit: cover;
}

@media (width >= 64rem) {
  .stage {
    grid-template:
      'header object files' auto / minmax(16rem, 1fr) minmax(0, 1.6fr) minmax(18rem, 24rem);
    gap: var(--space-10);
  }

  .stage.bare {
    grid-template: 'header files' auto / minmax(16rem, 1fr) minmax(18rem, 32rem);
  }

  .object {
    height: min(36rem, 70dvh);
  }

  .more:has(.column + .column) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: var(--space-12);
  }
}
</style>
