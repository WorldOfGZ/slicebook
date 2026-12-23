<script setup lang="ts">
import {
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui';
import { computed, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import ProjectPicture from '@/components/ProjectPicture.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiSegments from '@/components/UiSegments.vue';
import { useDates } from '@/i18n/format';

import { type Chosen, olderThan, pictureOf } from './files';

/**
 * The version shown, alone or compared with an older one. The one just before is a click away, and the
 * others are behind the arrow. Always with an older one: what is solid red was then added.
 */
const props = defineProps<{ projectId: string; chosen: Chosen; since: number }>();
const comparing = defineModel<boolean>('comparing', { required: true });
const emit = defineEmits<{ pick: [number: number] }>();
const { t } = useI18n();
const { day } = useDates();

const older = computed(() => olderThan(props.chosen));
const views = computed(() => [
  { value: 'alone' as const, label: t('compare.alone', { number: props.chosen.version.number }) },
  { value: 'compared' as const, label: t('compare.with', { number: props.since }) },
]);
const view = computed({
  get: () => (comparing.value ? 'compared' : 'alone'),
  set: (value) => (comparing.value = value === 'compared'),
});

/** All of them, or none, so that their texts stay aligned. */
const drawn = computed(() => older.value.some((version) => pictureOf({ file: props.chosen.file, version })));

const open = ref(false);
/** The list is as wide as what opens it, not as its arrow. */
const box = useTemplateRef<HTMLElement>('box');
const width = ref(0);
function measure(now: boolean): void {
  if (now) width.value = box.value?.offsetWidth ?? 0;
}

function pick(number: number): void {
  emit('pick', number);
  comparing.value = true;
}
</script>

<template>
  <div ref="box" class="choice" :class="{ several: older.length > 1, comparing }">
    <UiSegments v-model="view" :label="t('compare.title')" :options="views" />
    <DropdownMenuRoot v-if="older.length > 1" v-model:open="open" :modal="false" @update:open="measure">
      <DropdownMenuTrigger class="arrow" :aria-label="t('compare.choose')"><UiIcon name="down" /></DropdownMenuTrigger>
      <!-- Not in a portal: the object on the whole screen would hide it. There, Escape closes the list first. -->
      <DropdownMenuContent align="end" :side-offset="6" :collision-padding="16" @keydown.esc.stop="open = false">
        <DropdownMenuRadioGroup :model-value="String(since)" as-child>
          <div class="list" :style="{ '--list-width': `${width}px` }">
            <DropdownMenuRadioItem
              v-for="version in older"
              :key="version.number"
              :value="String(version.number)"
              :text-value="String(version.number)"
              as-child
              @select="pick(version.number)"
            >
              <button type="button" class="version" :class="{ drawn }">
                <ProjectPicture v-if="drawn" :project-id="projectId" :object="pictureOf({ file: chosen.file, version })" />
                <span class="about">
                  <span class="name"><strong>{{ t('files.version', { number: version.number }) }}</strong>{{ ' ' }}<span class="muted">{{ day(version.created_at) }}</span></span>
                  <span v-if="version.comment" class="comment">{{ version.comment }}</span>
                </span>
                <UiIcon v-if="version.number === since" name="check" />
              </button>
            </DropdownMenuRadioItem>
          </div>
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenuRoot>
  </div>
</template>

<style scoped>
.choice {
  position: relative;
  min-width: 0;
}

/* Room for the arrow, at the end of the second choice */
.several {
  --segments-end: var(--touch);
}

.arrow {
  position: absolute;
  inset: 0 0 0 auto;
  display: grid;
  place-items: center;
  width: var(--touch);
  padding: 0;
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  cursor: pointer;
}

.arrow .icon {
  stroke-width: 2.4;
}

.arrow:hover .icon,
.arrow[data-state='open'] .icon {
  stroke-width: 3.2;
}

.comparing .arrow {
  color: var(--surface-page);
}

/* Above the object, and below the navigation of a phone */
.choice :deep([role='menu']) {
  z-index: 1;
}

.list {
  width: max(var(--list-width), 18rem);
  max-width: var(--reka-dropdown-menu-content-available-width);
  max-height: min(26rem, var(--reka-dropdown-menu-content-available-height));
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding: var(--space-1);
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.version {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 1em;
  align-items: center;
  gap: var(--space-3);
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: calc(var(--radius-sm) - var(--space-1));
  background: none;
  text-align: left;
  cursor: pointer;
}

.drawn {
  grid-template-columns: 4rem minmax(0, 1fr) 1em;
}

.version[data-highlighted] {
  background: var(--surface-hover);
  outline: none;
}

.about {
  display: grid;
  min-width: 0;
}

.name {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 var(--space-3);
  white-space: nowrap;
}

.muted,
.comment {
  font-size: var(--text-sm);
}

.comment {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
