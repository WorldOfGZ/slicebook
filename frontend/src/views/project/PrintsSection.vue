<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Offer, Print, Project } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import UiButton from '@/components/UiButton.vue';
import UiSection from '@/components/UiSection.vue';

import type { Chosen } from './files';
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
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();

const edited = ref<Print>();
const prints = computed(() =>
  [...props.project.prints].reverse().map((print) => ({ project_id: props.project.id, print })),
);
</script>

<template>
  <UiSection v-if="prints.length" :title="t('prints.title')">
    <template v-if="editable" #action>
      <UiButton @click="adding = true">{{ t('prints.add') }}</UiButton>
    </template>
    <SpentCard :prints="prints.map(({ print }) => print)" :made="project.made" :hardware="!!project.complete.hardware" />
    <PrintList :prints="prints" empty="" :editable="editable" @edit="edited = $event" />
  </UiSection>

  <template v-if="editable">
    <PrintDialog v-model:open="adding" :project="project" :chosen="chosen" :shown-plate="plate" :offer="offer" @saved="emit('changed')" />
    <PrintEditor v-if="edited" :key="edited.id" :project="project" :print="edited" @close="edited = undefined" @changed="emit('changed')" />
  </template>
</template>
