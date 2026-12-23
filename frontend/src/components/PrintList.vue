<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Print, PrintInProject } from '@/api/client';
import { useDates, useMeasures } from '@/i18n/format';

import UiButton from './UiButton.vue';
import UiRows from './UiRows.vue';
import UiStatus from './UiStatus.vue';

/** Prints that were written down. With their project when they come from several. */
const props = defineProps<{
  prints: { project_id: string; project?: PrintInProject['project']; print: Print }[];
  empty: string;
  /** Each one can be corrected here. */
  editable?: boolean;
}>();
const emit = defineEmits<{ edit: [print: Print] }>();
const { t } = useI18n();
const { day } = useDates();
const { duration, grams, money } = useMeasures();

const KINDS = { success: 'success', partial: 'warning', failed: 'danger' } as const;
const rows = computed(() => props.prints.map((one) => ({ ...one, id: one.print.id })));

const fileOf = ({ file_name: name, number }: Print) =>
  name && t('files.name_version', { name, number });
const describe = (print: Print) =>
  [
    print.plate && t('files.plate', { number: print.plate }),
    print.printer,
    print.seconds && duration(print.seconds),
    print.grams && grams(print.grams),
    print.cost && t('cost.short', { price: money(print.cost.total, print.cost.currency) }),
  ]
    .filter(Boolean)
    .join(', ');
const title = (print: Print) => fileOf(print) || t(`prints.${print.result}`);
</script>

<template>
  <UiRows :rows="rows" :empty="empty">
    <template #default="{ row: { print, project, project_id } }">
      <span class="head">
        <UiStatus :kind="KINDS[print.result]">{{ t(`prints.${print.result}`) }}</UiStatus>
        <span class="muted">{{ day(print.printed_at) }}</span>
      </span>
      <RouterLink v-if="project" :to="`/projects/${project_id}`">{{ project }}</RouterLink>
      <strong v-if="fileOf(print)">{{ fileOf(print) }}</strong>
      <span v-if="print.cause">{{ t(`prints.cause_${print.cause}`) }}</span>
      <span v-if="describe(print)" class="muted">{{ describe(print) }}</span>
      <span v-for="spool in print.spools" :key="spool.id + spool.name" class="muted spool">
        <span class="swatch" :style="{ background: spool.color ?? 'none' }" />
        {{ [spool.name, grams(spool.grams), spool.told !== 'yes' && t(`spools.told_${spool.told}`, { name: spool.source })].filter(Boolean).join(', ') }}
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
    <template v-if="editable" #actions="{ row: { print } }">
      <UiButton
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

.swatch {
  flex: none;
  width: 0.875rem;
  height: 0.875rem;
  border: 1px solid var(--line-control);
  border-radius: 50%;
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
