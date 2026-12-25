<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ObjectPicture, Print, PrintInProject } from '@/api/client';
import { useDates, useMeasures } from '@/i18n/format';

import CostLink from './CostLink.vue';
import PrintResult from './PrintResult.vue';
import ProjectPicture from './ProjectPicture.vue';
import UiButton from './UiButton.vue';
import UiRows from './UiRows.vue';
import UiSwatch from './UiSwatch.vue';

/** Prints that were written down. With their project when they come from several. */
const props = defineProps<{
  prints: {
    project_id: string;
    project?: PrintInProject['project'];
    object?: ObjectPicture | null;
    editable?: boolean;
    print: Print;
  }[];
  empty: string;
  /** With what was printed next to each one. */
  pictures?: boolean;
  /** They can be corrected here, except those that say otherwise. */
  editable?: boolean;
}>();
const emit = defineEmits<{ edit: [print: Print] }>();
const { t } = useI18n();
const { day } = useDates();
const { duration, grams, money, together } = useMeasures();

const rows = computed(() => props.prints.map((one) => ({ ...one, id: one.print.id })));

const fileOf = ({ file_name: name, number }: Print) =>
  name && t('files.name_version', { name, number });
const describe = (print: Print) =>
  [
    print.plate && t('files.plate', { number: print.plate }),
    print.printer,
    print.seconds && duration(print.seconds),
    print.grams && (print.lost ? t('prints.lost_of', { weight: grams(print.grams), part: grams(print.lost) }) : grams(print.grams)),
  ]
    .filter(Boolean)
    .join(', ');
/** What failed of a partial print, then why: "Failed: hips. Came off the plate". */
function reason({ cause, failed_pieces: failed }: Print): string {
  const copies = (name: string) => failed.filter((one) => one.name === name).length;
  const names = [...new Set(failed.map(({ name }) => name))].map((name) => {
    if (!name) return t('prints.objects', copies(name));
    return copies(name) > 1 ? t('prints.times', { name, n: copies(name) }) : name;
  });
  return [
    names.length && t('prints.failed_ones', { list: together(names) }, failed.length),
    cause && t(`prints.cause_${cause}`),
  ]
    .filter(Boolean)
    .join('. ');
}
const title = (print: Print) => fileOf(print) || t(`prints.${print.result}`);
</script>

<template>
  <UiRows :rows="rows" :empty="empty">
    <template v-if="pictures" #picture="{ row: { project_id, object } }">
      <ProjectPicture :project-id="project_id" :object="object" />
    </template>
    <template #default="{ row: { print, project, project_id } }">
      <!-- What leads to a print from elsewhere on the page lands here. -->
      <span :id="`print-${print.id}`" class="head" tabindex="-1">
        <PrintResult :result="print.result" />
        <span class="muted">{{ day(print.printed_at) }}</span>
      </span>
      <RouterLink v-if="project" :to="`/projects/${project_id}`">{{ project }}</RouterLink>
      <strong v-if="fileOf(print)">{{ fileOf(print) }}</strong>
      <span v-if="reason(print)">{{ reason(print) }}</span>
      <span v-if="describe(print) || print.cost" class="muted">
        {{ describe(print) }}<template v-if="print.cost">{{ describe(print) && ', ' }}<CostLink
          :cost="print.cost"
          :text="t('cost.short', { price: money(print.cost.total, print.cost.currency) })"
          :subject="title(print)"
          spent
        /></template>
      </span>
      <span v-for="spool in print.spools" :key="spool.id + spool.name" class="muted spool">
        <UiSwatch :color="spool.color" :look="spool.look" />
        {{ `${spool.name}, ${grams(spool.grams)}` }}
      </span>
      <span v-if="print.notes" class="notes">{{ print.notes }}</span>
      <span v-if="print.photos.length" class="photos">
        <a
          v-for="photo in print.photos"
          :key="photo"
          :href="`/api/v1/projects/${project_id}/photos/${photo}/content`"
          target="_blank"
        >
          <img
            :src="`/api/v1/projects/${project_id}/photos/${photo}/preview`"
            :alt="t('prints.photo_of', { title: title(print) })"
            loading="lazy"
          />
        </a>
      </span>
    </template>
    <template v-if="editable" #actions="{ row: { print, editable: allowed } }">
      <UiButton
        v-if="allowed ?? true"
        :aria-label="t('common.action_on', { action: t('common.change'), subject: `${title(print)}, ${day(print.printed_at)}` })"
        @click="emit('edit', print)"
      >
        {{ t('common.change') }}
      </UiButton>
    </template>
  </UiRows>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.spool {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.notes {
  white-space: pre-line;
}

.photos {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-1);
}

.photos img {
  display: block;
  width: 5rem;
  height: 5rem;
  border-radius: var(--radius-sm);
  object-fit: cover;
}
</style>
