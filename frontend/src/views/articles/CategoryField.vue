<script setup lang="ts">
import {
  AutocompleteAnchor,
  AutocompleteContent,
  AutocompleteInput,
  AutocompleteItem,
  AutocompletePortal,
  AutocompleteRoot,
  AutocompleteTrigger,
} from 'reka-ui';
import { computed, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ArticleCategory } from '@/api/client';
import { isSame } from '@/articles';
import ArticlePicture from '@/components/ArticlePicture.vue';
import UiIcon from '@/components/UiIcon.vue';
import { plain } from '@/plain';

/** The name of a category. Those that exist are proposed with their drawing, and any other can be typed. */
const props = defineProps<{ categories: readonly ArticleCategory[] }>();
const value = defineModel<string>({ required: true });
const { t } = useI18n();
const id = useId();

const open = ref(false);
/** All of them behind the arrow, as long as what is typed is nothing new. */
const proposed = computed(() => {
  const typed = plain(value.value);
  if (props.categories.some(({ name }) => isSame(name, typed))) return props.categories;
  return props.categories.filter(({ name }) => plain(name).includes(typed));
});
</script>

<template>
  <AutocompleteRoot v-model="value" :open="open && proposed.length > 0" ignore-filter as-child @update:open="open = $event">
    <div class="field">
      <label :for="id">{{ t('articles.category') }}</label>
      <AutocompleteAnchor as-child>
        <div class="control">
          <AutocompleteInput :id="id" maxlength="60" />
          <AutocompleteTrigger v-if="categories.length" :aria-label="t('articles.categories')">
            <UiIcon name="down" />
          </AutocompleteTrigger>
        </div>
      </AutocompleteAnchor>
      <AutocompletePortal>
        <AutocompleteContent position="popper" align="start" :side-offset="4" :collision-padding="16">
          <!-- Styles need an element of this file: the library loads its own later, without them. Nor its
               "viewport", which writes a style in the page: the security policy refuses it. -->
          <div class="list" role="presentation">
            <AutocompleteItem v-for="one in proposed" :key="one.id" :value="one.name" as-child>
              <div class="choice">
                <ArticlePicture :shape="one.shape" />
                <span>{{ one.name }}</span>
              </div>
            </AutocompleteItem>
          </div>
        </AutocompleteContent>
      </AutocompletePortal>
    </div>
  </AutocompleteRoot>
</template>

<style scoped>
/* As UiField */
.field {
  display: grid;
  align-content: start;
  gap: var(--space-1);
}

label {
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.control {
  position: relative;
}

input {
  width: 100%;
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
}

.control:has(button) input {
  padding-right: var(--touch);
}

button {
  position: absolute;
  inset: 0 0 0 auto;
  display: grid;
  place-items: center;
  width: var(--touch);
  padding: 0;
  border: 0;
  background: none;
  cursor: pointer;
}

/* As the list of UiPicker */
.list {
  /* Half of a phone is not enough for a drawing and a name. */
  width: max(var(--reka-combobox-trigger-width), 16rem);
  max-height: min(20rem, var(--reka-combobox-content-available-height));
  padding: var(--space-2);
  overflow-y: auto;
  border: 1px solid var(--line-control);
  border-radius: var(--radius-md);
  background: var(--surface-hover);
}

.choice {
  display: grid;
  grid-template-columns: 3.5rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  min-height: var(--touch);
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-sm);
  overflow-wrap: anywhere;
  cursor: pointer;
}

.choice[data-highlighted] {
  background: var(--surface-raised);
  outline: none;
}
</style>
