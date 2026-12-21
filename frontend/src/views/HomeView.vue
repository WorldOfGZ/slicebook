<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiEmpty from '@/components/UiEmpty.vue';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const session = useSession();
</script>

<template>
  <h1>{{ t('home.title') }}</h1>
  <UiEmpty :title="t('home.empty')" :text="t('home.text')">
    <RouterLink to="/settings">
      {{ t(session.account?.two_step ? 'home.account' : 'home.two_step') }}
    </RouterLink>
    <RouterLink v-if="session.isAdmin" to="/settings/people">{{ t('home.invite') }}</RouterLink>
  </UiEmpty>
</template>
