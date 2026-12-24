<script setup lang="ts">
import { ref, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import UiField from '@/components/UiField.vue';

import type { Share } from './complete';

/**
 * What a file is to one complete object, in four answers. A number is only asked where it says something:
 * four prints for one object, or ten objects from one print.
 */
const props = defineProps<{ objects: number }>();
const share = defineModel<Share>({ required: true });
const { t } = useI18n();
const id = useId();

const ANSWERS = ['one', 'several', 'makes', 'none'] as const;
type Answer = (typeof ANSWERS)[number];
const { quantity, yields } = share.value;
const answer = ref<Answer>(yields > 1 ? 'makes' : quantity > 1 ? 'several' : quantity ? 'one' : 'none');
/** Someone who prints many at once has as many on the plate. */
const counts = ref({ several: String(Math.max(2, quantity)), makes: String(yields > 1 ? yields : Math.max(2, props.objects)) });
const asked = (one: Answer) => one === 'several' || one === 'makes';

watch(
  [answer, counts],
  () => {
    const { several, makes } = counts.value;
    share.value = {
      quantity: { one: 1, several: Number(several), makes: 1, none: 0 }[answer.value],
      yields: answer.value === 'makes' ? Number(makes) : 1,
    };
  },
  { deep: true },
);
</script>

<template>
  <fieldset :aria-describedby="`${id}-hint`">
    <legend>{{ t('files.part') }}</legend>
    <div v-for="one in ANSWERS" :key="one" class="answer" :class="{ asks: asked(one) }">
      <input :id="`${id}-${one}`" v-model="answer" type="radio" :name="id" :value="one" />
      <label :for="`${id}-${one}`">{{ t(`files.part_${one}`) }}</label>
      <UiField
        v-if="asked(one) && one === answer"
        v-model="counts[one as 'several' | 'makes']"
        :label="t(`files.part_${one}_count`)"
        bare
        type="number"
        inputmode="numeric"
        min="2"
        max="999"
        required
        class="count"
      />
    </div>
    <div class="hints muted">
      <p v-for="one in ANSWERS" :id="one === answer ? `${id}-hint` : undefined" :key="one" :aria-hidden="one !== answer">
        {{ t(`files.part_${one}_hint`) }}
      </p>
    </div>
  </fieldset>
</template>

<style scoped>
fieldset {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

legend {
  padding: 0 0 var(--space-2);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

/*
 * Nothing moves under the finger when another answer is chosen: a line is as high with its number as
 * without, and the longest of the explanations keeps its room.
 */
.answer {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 5.5rem;
  align-items: start;
  column-gap: var(--space-3);
  min-height: calc(var(--touch) + 2 * var(--space-1));
  padding-block: var(--space-1);
  border-top: 1px solid var(--line);
}

/* The mark, the first line of the answer and the number are at the same height. */
label {
  padding-block: calc((var(--touch) - 1lh) / 2);
  cursor: pointer;
}

.answer:not(.asks) label {
  grid-column: 2 / -1;
}

.hints {
  display: grid;
}

.hints > * {
  grid-area: 1 / 1;
}

.hints > [aria-hidden='true'] {
  visibility: hidden;
}

input[type='radio'] {
  display: grid;
  place-content: center;
  width: 1.25rem;
  height: 1.25rem;
  margin: calc((var(--touch) - 1.25rem) / 2) 0;
  border: 2px solid var(--text);
  border-radius: 50%;
  appearance: none;
  cursor: pointer;
}

input[type='radio']:checked::before {
  width: 0.625rem;
  height: 0.625rem;
  border-radius: 50%;
  background: var(--text);
  content: '';
}

input[type='radio']:focus-visible {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

/* Colours that someone set for everything hide what is drawn here. */
@media (forced-colors: active) {
  input[type='radio'] {
    appearance: auto;
  }
}

.muted {
  padding-top: var(--space-2);
  font-size: var(--text-sm);
}
</style>
