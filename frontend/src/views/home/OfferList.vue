<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, unwrap } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates, useMeasures } from '@/i18n/format';

/** Prints that ended. Someone writes them down, or not: nothing is kept otherwise. */
defineProps<{ offers: Offer[] }>();
const emit = defineEmits<{ declined: [offer: Offer] }>();
const { t } = useI18n();
const { moment } = useDates();
const { duration, grams } = useMeasures();
const { busy, error, run } = useAction();

const titleOf = ({ project, plate }: Offer) =>
  [project, plate && t('files.plate', { number: plate })].filter(Boolean).join(', ');
const describe = (offer: Offer) =>
  [
    t(`printers.ended_${offer.result === 'success' ? 'well' : 'badly'}`),
    offer.printer,
    moment(offer.printed_at),
    offer.seconds && duration(offer.seconds),
    offer.grams && grams(offer.grams),
  ]
    .filter(Boolean)
    .join(', ');

async function decline(offer: Offer): Promise<void> {
  const params = { path: { offer_id: offer.id } };
  if (await run(() => unwrap(api.DELETE('/api/v1/offers/{offer_id}', { params })))) emit('declined', offer);
}
</script>

<template>
  <UiSection :title="t('printers.offers')">
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <ul>
      <li v-for="offer in offers" :key="offer.id">
        <ProjectPicture :project-id="offer.project_id" :object="offer.object" />
        <span class="text">
          <strong>{{ titleOf(offer) }}</strong>
          <span class="muted">{{ describe(offer) }}</span>
          <span v-if="!offer.sure" class="muted">{{ t('printers.by_name', { name: offer.file_name }) }}</span>
        </span>
        <span class="actions">
          <UiButton
            :aria-label="t('common.action_on', { action: t('prints.write'), subject: titleOf(offer) })"
            @click="$router.push({ path: `/projects/${offer.project_id}`, query: { offer: offer.id } })"
          >
            {{ t('prints.write') }}
          </UiButton>
          <button
            type="button"
            class="decline"
            :disabled="busy"
            :aria-label="t('common.action_on', { action: t('printers.decline'), subject: titleOf(offer) })"
            @click="decline(offer)"
          >
            <UiIcon name="close" />
          </button>
        </span>
      </li>
    </ul>
  </UiSection>
</template>

<style scoped>
ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  --button-side: var(--space-4);

  display: grid;
  grid-template-columns: 4.5rem minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-3);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li:last-child {
  border-bottom: 1px solid var(--line);
}

.text {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.actions {
  display: flex;
  align-items: center;
}

.decline {
  display: grid;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}

.decline:hover {
  background: var(--surface-hover);
}

@media (width < 40rem) {
  li {
    grid-template-columns: 4.5rem minmax(0, 1fr);
  }

  .actions {
    grid-column: 2;
    justify-content: space-between;
  }
}
</style>
