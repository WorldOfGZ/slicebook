<script setup lang="ts">
import { computed } from 'vue';

/** A file name, which is one long word: it goes to the next line after a sign, not in a word. */
const props = defineProps<{ name: string }>();
const parts = computed(() => props.name.split(/(?<=[^\w]|_)(?=[^\s])/));
</script>

<template>
  <span class="breakable"><span v-for="(part, index) in parts" :key="index">{{ part }}</span></span>
</template>

<style scoped>
.breakable {
  /* Only when a part alone is wider than the line */
  overflow-wrap: anywhere;
}

/* A place to go to the next line, which is neither copied nor read aloud. A <wbr> would be read as a
   space: "arm. stl". */
.breakable > * + *::before {
  content: '\200B' / '';
}
</style>
