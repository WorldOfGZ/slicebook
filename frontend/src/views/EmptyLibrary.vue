<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import UiButton from '@/components/UiButton.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import { useSession } from '@/stores/session';

/** Before the first project: what to do now. */
const emit = defineEmits<{ create: [] }>();
const { t } = useI18n();
const session = useSession();
const canCreate = computed(() => session.account?.role !== 'viewer');
</script>

<template>
  <UiEmpty :title="t('library.empty')" :text="t(canCreate ? 'library.empty_text' : 'library.empty_viewer')">
    <UiButton v-if="canCreate" variant="primary" @click="emit('create')">
      {{ t('library.new') }}
    </UiButton>
    <RouterLink v-if="!session.account?.two_step" to="/settings">{{ t('two_step.turn_on') }}</RouterLink>
    <RouterLink v-if="session.isAdmin" to="/settings/people">{{ t('people.invite') }}</RouterLink>
  </UiEmpty>
</template>
