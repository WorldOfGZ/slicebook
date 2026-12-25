<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, type Spool, unwrap } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

import { asPrinted } from '../project/offered';

/**
 * Prints that ended. Someone writes them down, or not: nothing is kept otherwise. Those of the same file
 * that went well take a single line. Where the printer stopped something, someone has to look.
 */
const props = defineProps<{ offers: Offer[] }>();
const emit = defineEmits<{
  answered: [offer: Offer];
  /** Several were written down, or an answer was lost on the way. */
  written: [];
}>();
const { t } = useI18n();
const { days, moment } = useDates();
const { duration, grams, together, weight } = useMeasures();
const session = useSession();
const { busy, error, run } = useAction();

/** The same thing, that nobody has to look at before it is written down. */
function sameAs({ id, project_id, version, plate, plates, result, stopped, clue, dated }: Offer): string {
  const plain = result === 'success' && dated && !stopped.length && version && (plate !== null || plates < 2);
  return plain ? [project_id, version.file_id, version.number, plate, clue].join(' ') : id;
}
const groups = computed(() => {
  const found = new Map<string, Offer[]>();
  for (const offer of props.offers) found.set(sameAs(offer), [...(found.get(sameAs(offer)) ?? []), offer]);
  return [...found];
});
/** Those that someone wants to see one by one. */
const spread = ref<string[]>([]);
function show(key: string): void {
  spread.value = spread.value.includes(key) ? spread.value.filter((one) => one !== key) : [...spread.value, key];
}
const lines = computed(() =>
  groups.value.flatMap(([key, offers]) => {
    const [first] = offers as [Offer];
    const line = { key, offer: first, offers, opened: spread.value.includes(key) };
    const each = line.opened && offers.length > 1 ? offers : [];
    return [line, ...each.map((offer) => ({ key: offer.id, offer, offers: [offer], opened: false }))];
  }),
);

const titleOf = ({ project, plate }: Offer) =>
  [project, plate && t('files.plate', { number: plate })].filter(Boolean).join(', ');
function outcome({ result, stopped, pieces }: Offer): string {
  const n = stopped.length;
  if (result === 'partial' && n) {
    return pieces ? t('printers.stopped_of', { n, all: pieces }, n) : t('printers.stopped_objects', n);
  }
  return t(`printers.ended_${result === 'success' ? 'well' : 'badly'}`);
}
const describe = (offer: Offer) =>
  [
    outcome(offer),
    offer.printer,
    offer.dated ? moment(offer.printed_at) : t('printers.no_date'),
    offer.seconds && duration(offer.seconds),
    offer.grams && grams(offer.grams),
  ]
    .filter(Boolean)
    .join(', ');
/** The last one comes first. */
function describeAll(offers: readonly Offer[]): string {
  const sum = (of: (offer: Offer) => number | null) => offers.reduce((total, one) => total + (of(one) ?? 0), 0);
  const [seconds, used] = [sum((one) => one.seconds), sum((one) => one.grams)];
  return [
    t('printers.ended_many', offers.length),
    together([...new Set(offers.map(({ printer }) => printer))]),
    days(offers.at(-1)?.printed_at ?? '', offers[0]?.printed_at ?? ''),
    seconds && duration(seconds),
    used && weight(used),
  ]
    .filter(Boolean)
    .join(', ');
}

const forget = (offer: Offer) =>
  unwrap(api.DELETE('/api/v1/offers/{offer_id}', { params: { path: { offer_id: offer.id } } }));
async function decline(offers: readonly Offer[]): Promise<void> {
  await run(async () => {
    for (const offer of offers) {
      await forget(offer);
      emit('answered', offer);
    }
  });
}
/** Several at once: one touch by mistake would lose a week of prints. The numbers of a single one stay in its file. */
const refused = ref<Offer[]>([]);
async function declineAll(): Promise<void> {
  await decline(refused.value);
  refused.value = [];
}

/** Without them, the prints matter more. */
async function spoolsAtHand(): Promise<Spool[] | undefined> {
  if (!session.features.includes('filament_source')) return undefined;
  return unwrap(api.GET('/api/v1/spools')).catch(() => undefined);
}
/** Which ones are being written down, for a button that says so. */
const writing = ref<string>();
async function writeAll(key: string, offers: readonly Offer[]): Promise<void> {
  if (busy.value) return;
  writing.value = key;
  await run(async () => {
    // Someone may have answered from somewhere else: a print is not written down twice.
    const [still, spools] = await Promise.all([unwrap(api.GET('/api/v1/offers')), spoolsAtHand()]);
    const left = new Set(still.map(({ id }) => id));
    // The oldest first, as they were made.
    for (const offer of offers.toReversed()) {
      if (left.has(offer.id)) {
        const params = { path: { project_id: offer.project_id } };
        await unwrap(api.POST('/api/v1/projects/{project_id}/prints', { params, body: asPrinted(offer, spools) }));
        session.journal = 'used';
      }
      emit('answered', offer);
    }
  });
  writing.value = undefined;
  emit('written');
}
</script>

<template>
  <!-- It stays when the last one is answered: the page still has to hear of it. -->
  <UiSection v-if="offers.length" :title="t('printers.offers')">
    <UiNotice v-if="error" kind="danger" role="alert">{{ t(`errors.${error}`) }}</UiNotice>
    <ul>
      <li v-for="{ key, offer, offers: all, opened } in lines" :key="key">
        <ProjectPicture :project-id="offer.project_id" :object="offer.object" />
        <div class="text">
          <strong>{{ titleOf(offer) }}</strong>
          <span class="muted">{{ all.length > 1 ? describeAll(all) : describe(offer) }}</span>
          <span v-if="offer.clue" class="muted">{{ t(`printers.by_${offer.clue}`, { name: offer.file_name }) }}</span>
          <button v-if="all.length > 1" type="button" class="link" :aria-expanded="opened" @click="show(key)">
            {{ t(opened ? 'printers.together' : 'printers.one_by_one') }}
          </button>
        </div>
        <span class="actions">
          <UiButton
            v-if="all.length > 1"
            :busy="writing === key"
            :aria-label="t('common.action_on', { action: t('printers.write_all'), subject: titleOf(offer) })"
            @click="writeAll(key, all)"
          >
            {{ t('printers.write_all') }}
          </UiButton>
          <UiButton
            v-else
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
            @click="all.length > 1 ? (refused = all) : decline(all)"
          >
            <UiIcon name="close" />
          </button>
        </span>
      </li>
    </ul>
    <UiConfirm
      :open="refused.length > 0"
      :title="t('printers.decline_many', refused.length)"
      :text="t('printers.decline_text')"
      :action="t('printers.decline')"
      :busy="busy"
      @update:open="refused = []"
      @confirm="declineAll"
    />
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
  /* Of the picture. Two lines of text and the button are centred on it, and a third one comes under them. */
  --side: 3.375rem;

  display: grid;
  grid-template-columns: 4.5rem minmax(0, 1fr) auto;
  align-items: start;
  gap: var(--space-3);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li:last-child {
  border-bottom: 1px solid var(--line);
}

.text {
  display: grid;
  align-content: center;
  min-height: var(--side);
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.link {
  position: relative;
  justify-self: start;
  padding: 0;
  border: 0;
  background: none;
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

/* A finger needs more room than an eye. */
.link::after {
  position: absolute;
  inset: calc((1lh - var(--touch)) / 2) 0;
  content: '';
}

.actions {
  display: flex;
  align-items: center;
  min-height: var(--side);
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
    min-height: 0;
  }
}
</style>
