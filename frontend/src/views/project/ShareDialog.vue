<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type Share, unwrap } from '@/api/client';
import { isLocal } from '@/browser';
import HelpTip from '@/components/HelpTip.vue';
import ShareList from '@/components/ShareList.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiSwitch from '@/components/UiSwitch.vue';

import { keepsFiles, RESERVED } from '@/licenses';
import { useSession } from '@/stores/session';

import { type Chosen, currentOf } from './files';

/** Creates a public link to a project, says what it shows, and withdraws those that exist. */
const DAYS = ['7', '30', '365', 'never'] as const;

const props = defineProps<{ project: Project; chosen?: Chosen }>();
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const session = useSession();
const creation = useAction();
const list = useAction();

const what = ref<'project' | 'version'>('project');
const extras = ref(true);
const days = ref<(typeof DAYS)[number]>('30');
const password = ref('');
const most = ref('');
const name = ref('');
const link = ref('');
const shares = ref<Share[]>([]);
/** The link leads nowhere away from home. */
const local = computed(() => !!link.value && isLocal(new URL(link.value).hostname));

const targets = computed(() => {
  const { chosen } = props;
  const version = chosen && {
    value: 'version' as const,
    label: t('shares.version', { name: chosen.file.name, number: chosen.version.number }),
  };
  const whole = { value: 'project' as const, label: t('shares.project') };
  return version ? [whole, version] : [whole];
});
const lives = computed(() => DAYS.map((value) => ({ value, label: t(`shares.days_${value}`) })));

const given = computed<Chosen[]>(() => {
  if (what.value === 'version' && props.chosen) return [props.chosen];
  return props.project.files.flatMap((file) => {
    const version = currentOf(file);
    return version ? [{ file, version }] : [];
  });
});
/** What leaves as it is. People decide, knowing it. */
const asTheyAre = computed(() =>
  given.value.filter(({ file }) => !file.cleaned).map(({ file }) => file.name),
);
const cleaned = computed(() =>
  asTheyAre.value.length ? t('shares.not_cleaned', { names: asTheyAre.value.join(', ') }) : t('shares.cleaned'),
);
/** A licence often asks to name the author, whom the copies do not name any more. */
const credited = computed(() => !!(props.project.designer || props.project.license || props.project.origin));
const unnamed = computed(
  () =>
    !props.project.designer &&
    given.value.some(({ file, version }) => file.cleaned && version.details?.personal?.includes('author')),
);
/** The name of a licence that keeps the files to whoever got them. */
const kept = computed(() => {
  const { license } = props.project;
  if (!keepsFiles(license)) return undefined;
  return license === RESERVED ? t('credit.reserved') : license;
});

const path = computed(() => ({ path: { project_id: props.project.id } }));
const load = () =>
  list.run(async () => {
    const request = api.GET('/api/v1/projects/{project_id}/shares', { params: path.value });
    shares.value = await unwrap(request);
  });

watch(open, (now) => {
  // The address cannot be shown again.
  link.value = '';
  if (!now) return;
  creation.error.value = undefined;
  what.value = 'project';
  extras.value = true;
  days.value = '30';
  password.value = most.value = name.value = '';
  void load();
});

async function create(): Promise<void> {
  const { chosen } = props;
  const body = {
    version:
      what.value === 'version' && chosen
        ? { file_id: chosen.file.id, number: chosen.version.number }
        : null,
    name: name.value,
    days: days.value === 'never' ? null : Number(days.value),
    password: password.value || null,
    max_downloads: Number(most.value) || null,
    extras: extras.value,
  };
  await creation.run(async () => {
    const request = api.POST('/api/v1/projects/{project_id}/shares', { params: path.value, body });
    link.value = (session.publicAddress ?? window.location.origin) + (await unwrap(request)).path;
  });
  await load();
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('shares.new')">
    <template v-if="link">
      <UiSecret :label="t('shares.link')" :value="link" />
      <UiNotice v-if="local" kind="warning">{{ t('shares.local') }}</UiNotice>
      <div><UiButton variant="primary" @click="open = false">{{ t('shares.copied') }}</UiButton></div>
    </template>
    <UiForm
      v-else
      :submit="t('shares.create')"
      :busy="creation.busy.value"
      :error="creation.error.value"
      @submit="create"
    >
      <UiSelect v-model="what" :label="t('shares.what')" :options="targets" />
      <UiSwitch v-if="what === 'project'" v-model="extras" :label="t('shares.extras')" />
      <div class="shown">
        <p>{{ t('shares.never') }}</p>
        <p class="cleaned">
          <strong v-if="asTheyAre.length">{{ cleaned }}</strong>
          <template v-else>{{ cleaned }}</template>
          <HelpTip topic="cleaned" :subject="t('shares.cleaned')" />
        </p>
        <p v-if="credited">{{ t('shares.credited') }}</p>
        <p v-if="unnamed">{{ t('shares.unnamed') }}</p>
        <p v-if="kept"><strong>{{ t('shares.kept', { license: kept }) }}</strong></p>
      </div>
      <UiSelect v-model="days" :label="t('shares.days')" :options="lives" />
      <details>
        <summary>{{ t('shares.more') }}</summary>
        <div class="more">
          <UiField v-model="password" :label="t('shares.password')" type="password" maxlength="256" autocomplete="new-password" />
          <UiField v-model="most" :label="t('shares.max_downloads')" type="number" inputmode="numeric" min="1" max="100000" />
          <UiField v-model="name" :label="t('shares.name')" :hint="t('shares.name_hint')" maxlength="100" autocomplete="off" />
        </div>
      </details>
    </UiForm>

    <section v-if="shares.length && !link">
      <h3>{{ t('shares.title') }}</h3>
      <ShareList :shares="shares" @changed="load" />
    </section>
  </UiDialog>
</template>

<style scoped>
.shown {
  display: grid;
  gap: var(--space-2);
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.cleaned {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

summary {
  padding-block: var(--space-2);
  font-weight: var(--weight-strong);
  cursor: pointer;
}

.more,
section {
  display: grid;
  gap: var(--space-4);
  padding-top: var(--space-2);
}

h3 {
  font-size: var(--text-md);
}
</style>
