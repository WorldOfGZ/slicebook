<script setup lang="ts">
import type { Spool } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';

import SpoolCard from './SpoolCard.vue';

/** The card of a spool, over its shelf. */
defineProps<{ spool: Spool; spools: Spool[] }>();
const open = defineModel<boolean>('open', { required: true });
</script>

<template>
  <UiDialog v-model:open="open" :title="spool.name"><SpoolCard :spool="spool" :spools="spools" /></UiDialog>
</template>
