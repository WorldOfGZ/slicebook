<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { PrintInProject } from '@/api/client';
import PictureLink from '@/components/PictureLink.vue';
import PrintResult from '@/components/PrintResult.vue';
import UiSection from '@/components/UiSection.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import { useDates, useMeasures } from '@/i18n/format';

/** The last prints, one line each. The journal says the rest. */
defineProps<{ prints: PrintInProject[] }>();
const { t } = useI18n();
const { day } = useDates();
const { duration, grams } = useMeasures();

const nameOf = ({ project, print: { file_name: name, number } }: PrintInProject) =>
  name ? t('files.name_version', { name, number }) : project;
const about = ({ project, print }: PrintInProject) =>
  [day(print.printed_at), print.file_name && project, print.plate && t('files.plate', { number: print.plate })]
    .filter(Boolean)
    .join(', ');
/** Each number stays in one piece at the end of a line. */
const measured = ({ print }: PrintInProject) =>
  [print.seconds && duration(print.seconds), print.grams && grams(print.grams)]
    .map((one) => (one ? `, ${one.replaceAll(' ', '\u00a0')}` : ''))
    .join('');
const colors = ({ print }: PrintInProject) => print.spools.map(({ name }) => name).join(', ');
/** What was printed. Its line in the journal is one button away there. */
const addressOf = ({ project_id, print }: PrintInProject) => ({
  path: `/projects/${project_id}`,
  query: { file: print.version?.file_id },
});
</script>

<template>
  <UiSection :title="t('home.prints')">
    <template #action>
      <RouterLink to="/prints">{{ t('home.all') }}</RouterLink>
    </template>
    <ul>
      <li v-for="one in prints" :key="one.print.id">
        <PictureLink
          :to="addressOf(one)"
          :name="nameOf(one)"
          :project-id="one.project_id"
          :object="one.object"
          :photo-id="one.print.photos[0]"
        >
          <PrintResult :result="one.print.result" class="result" />
          {{ about(one) }}<span class="measured">{{ measured(one) }}</span>
          <template v-if="one.print.spools.length" #end>
            <span class="colors" role="img" :aria-label="colors(one)" :title="colors(one)">
              <UiSwatch v-for="(spool, index) in one.print.spools" :key="index" :color="spool.color" :look="spool.look" />
            </span>
          </template>
        </PictureLink>
      </li>
    </ul>
  </UiSection>
</template>

<style scoped>
ul {
  display: grid;
  /* Two columns where a line holds what it says, and never three. */
  grid-template-columns: repeat(auto-fill, minmax(min(100%, max(30rem, 50% - var(--space-12))), 1fr));
  column-gap: var(--space-12);
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  container-type: inline-size;
  border-top: 1px solid var(--line);
}

.result {
  margin-right: var(--space-2);
  vertical-align: top;
}

/* Four on a line */
.colors {
  display: flex;
  flex-wrap: wrap;
  justify-content: end;
  gap: var(--space-1);
  max-width: 4.5rem;
}

@container (width < 30rem) {
  .measured {
    display: none;
  }
}
</style>
