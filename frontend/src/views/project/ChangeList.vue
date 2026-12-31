<script setup lang="ts">
import { useI18n } from 'vue-i18n';

/** What changed, one line each: the old value struck through before the new one. */
defineProps<{ rows: readonly { subject: string; name: string; before: string; now: string }[] }>();
const { t } = useI18n();
</script>

<template>
  <dl v-if="rows.length">
    <div v-for="{ subject, name, now, before } in rows" :key="subject">
      <dt>{{ name }}</dt>
      <dd><span class="old">{{ before }}</span>{{ ' ' }}<span aria-hidden="true">{{ t('files.arrow') }}</span>{{ ' ' }}{{ now }}</dd>
    </div>
  </dl>
</template>

<style scoped>
dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
  margin: 0;
}

dl > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--space-4);
}

dt {
  flex: none;
  color: var(--text-muted);
}

dd {
  min-width: 0;
  margin: 0;
  overflow-wrap: anywhere;
  font-weight: var(--weight-strong);
  text-align: right;
}

.old {
  color: var(--text-muted);
  font-weight: normal;
  text-decoration: line-through;
}
</style>
