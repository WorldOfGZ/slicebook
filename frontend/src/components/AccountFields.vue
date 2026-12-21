<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import NewPasswordField from './NewPasswordField.vue';
import UiField from './UiField.vue';

/** The name and password of a new account. The limits are those of the API. */
const username = defineModel<string>('username', { required: true });
const password = defineModel<string>('password', { required: true });
const { t } = useI18n();
</script>

<template>
  <UiField
    v-model="username"
    :label="t('account.username')"
    :hint="t('account.username_hint')"
    autocomplete="username"
    autocapitalize="none"
    spellcheck="false"
    pattern="[A-Za-z0-9._@+\-]+"
    minlength="2"
    maxlength="64"
    required
  />
  <NewPasswordField v-model="password" :label="t('account.password')" :username="username" />
</template>
