<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import { LINKS } from '@/about';
import UiButton from '@/components/UiButton.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import { useSession } from '@/stores/session';
import { isDevelopment } from '@/updates';

/**
 * What Slicebook is, and how to help it. It is the only page that speaks of a donation: no window
 * and no band ever does.
 */
const { t } = useI18n();
const session = useSession();

/** Each line, with the pages that its buttons open. The names of sites are not translated. */
const ABOUT = [
  { name: 'source', links: [{ to: LINKS.source, label: 'GitHub' }] },
  { name: 'license', links: [{ to: LINKS.license }] },
  { name: 'privacy', links: [{ to: LINKS.privacy }] },
  { name: 'problem', links: [{ to: LINKS.issues, label: 'GitHub' }] },
] as const;
const HELP = [
  { name: 'star', links: [{ to: LINKS.source, label: 'GitHub' }] },
  {
    name: 'donate',
    links: [
      { to: LINKS.sponsors, label: 'GitHub Sponsors' },
      { to: LINKS.kofi, label: 'Ko-fi' },
    ],
  },
  { name: 'tell', links: [] },
] as const;
const parts = [
  { title: 'about.title', text: 'about.text', lines: ABOUT },
  { title: 'about.help', text: 'about.help_text', lines: HELP },
] as const;
</script>

<template>
  <UiSection v-for="part in parts" :key="part.title" :title="t(part.title)" :text="t(part.text)" rows>
    <!-- Only administrators are told -->
    <UiSetting v-if="part.lines === ABOUT && session.version" :name="t('server.version')">
      {{ isDevelopment(session.version.installed) ? t('updates.development') : session.version.installed }}
    </UiSetting>
    <UiSetting v-for="line in part.lines" :key="line.name" :name="t(`about.${line.name}`)">
      {{ t(`about.${line.name}_text`) }}
      <template #actions>
        <UiButton
          v-for="link in line.links"
          :key="link.to"
          :href="link.to"
          target="_blank"
          rel="noopener noreferrer"
          :aria-label="t('common.action_on', { action: 'label' in link ? link.label : t('about.read'), subject: t(`about.${line.name}`) })"
        >
          {{ 'label' in link ? link.label : t('about.read') }}
        </UiButton>
      </template>
    </UiSetting>
  </UiSection>
</template>
