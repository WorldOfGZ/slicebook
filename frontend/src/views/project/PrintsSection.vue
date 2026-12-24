<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ObjectPicture, Offer, Print, Project } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import UiButton from '@/components/UiButton.vue';
import UiSection from '@/components/UiSection.vue';

import { type Chosen, pictureOf } from './files';
import PrintDialog from './PrintDialog.vue';
import PrintEditor from './PrintEditor.vue';
import SpentCard from './SpentCard.vue';

/** The prints of a project. Nothing is here for those who do not write them down. */
const props = defineProps<{
  project: Project;
  chosen?: Chosen;
  /** The plate that was shown when someone wanted to write a print down. */
  plate?: number;
  /** A print that a printer proposes. */
  offer?: Offer;
  editable: boolean;
}>();
/** Writing a new print down: the button is next to the object. */
const adding = defineModel<boolean>('adding', { required: true });
const emit = defineEmits<{ changed: []; complete: [] }>();
const { t } = useI18n();

const edited = ref<Print>();
/** What was printed, while it is there: its plate, or else the version. */
function objectOf({ version: printed, plate }: Print): ObjectPicture | undefined {
  const file = props.project.files.find(({ id }) => id === printed?.file_id);
  const version = file?.versions.find(({ number }) => number === printed?.number);
  if (!file || !version) return undefined;
  return pictureOf({ file, version }, plate ?? undefined) ?? pictureOf({ file, version });
}
const prints = computed(() =>
  [...props.project.prints].reverse().map((print) => ({ project_id: props.project.id, object: objectOf(print), print })),
);
/** Files that were sliced without pictures would only give one empty plate under the other. */
const pictured = computed(() => prints.value.some(({ object }) => object));

/** The last ones, on one column or on two. The others are for those who look for them. */
const FIRST = 4;
const unfolded = ref(false);
watch(
  () => props.project.id,
  () => (unfolded.value = false),
);
const folded = computed(() => !unfolded.value && prints.value.length > FIRST + 1);
const shown = computed(() => (folded.value ? prints.value.slice(0, FIRST) : prints.value));
/** Someone wants to see this one. */
function unfold(id: string): void {
  if (!shown.value.some(({ print }) => print.id === id)) unfolded.value = true;
}
defineExpose({ unfold });
</script>

<template>
  <UiSection v-if="prints.length" :title="t('prints.title')">
    <template v-if="editable" #action>
      <UiButton @click="adding = true">{{ t('prints.add') }}</UiButton>
    </template>
    <SpentCard :project="project" :editable="editable" @changed="emit('changed')" @complete="emit('complete')" />
    <PrintList :prints="shown" :pictures="pictured" empty="" :editable="editable" @edit="edited = $event" />
    <UiButton v-if="folded" class="unfold" @click="unfolded = true">{{ t('prints.show_all', { n: prints.length }) }}</UiButton>
  </UiSection>

  <template v-if="editable">
    <PrintDialog v-model:open="adding" :project="project" :chosen="chosen" :shown-plate="plate" :offer="offer" @saved="emit('changed')" />
    <PrintEditor v-if="edited" :key="edited.id" :project="project" :print="edited" @close="edited = undefined" @changed="emit('changed')" />
  </template>
</template>

<style scoped>
.unfold {
  justify-self: start;
}
</style>
