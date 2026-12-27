<script setup lang="ts">
import { ref } from 'vue';

import type { Article, ArticleShape } from '@/api/client';
import ArticleCabinet from '@/components/ArticleCabinet.vue';
import ArticlePicture from '@/components/ArticlePicture.vue';
import HelpTip from '@/components/HelpTip.vue';
import LabelCard from '@/components/LabelCard.vue';
import NewPasswordField from '@/components/NewPasswordField.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import ShapePicker from '@/components/ShapePicker.vue';
import SpoolFace from '@/components/SpoolFace.vue';
import SpoolPicture from '@/components/SpoolPicture.vue';
import MaterialPrices from '@/components/MaterialPrices.vue';
import SumBox from '@/components/SumBox.vue';
import UiButton from '@/components/UiButton.vue';
import UiCheck from '@/components/UiCheck.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiField from '@/components/UiField.vue';
import UiFieldGroups from '@/components/UiFieldGroups.vue';
import UiFind from '@/components/UiFind.vue';
import UiForm from '@/components/UiForm.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiPicker, { type Choice } from '@/components/UiPicker.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiQrCode from '@/components/UiQrCode.vue';
import UiRows from '@/components/UiRows.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiStepper from '@/components/UiStepper.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import UiTags from '@/components/UiTags.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import UiTick from '@/components/UiTick.vue';
import { LABEL_FORMATS } from '@/label';

const COLOURS = [
  'surface-page', 'surface-raised', 'surface-hover', 'text', 'text-muted', 'line',
  'line-control', 'recess', 'action', 'success', 'warning', 'danger', 'change', 'change-removed',
  'metal', 'metal-light', 'metal-dark', 'metal-line', 'metal-hole',
];
const SIZES = ['xs', 'sm', 'md', 'lg', 'xl', 'display'];
const MATERIALS = [
  { value: 'pla', label: 'PLA' },
  { value: 'petg', label: 'PETG' },
];

const coloured = (label: string, color: string) => ({ value: label, label, about: 'PETG, 640 g left', painted: { color }, words: label });
const CHOICES: Choice[] = [
  { value: '', label: 'No spool' },
  { ...coloured('Yellow', '#f2b71c'), group: 'Most likely' },
  { ...coloured('Black', '#1d1f21'), group: 'Others', more: 'Shelf 1' },
  { ...coloured('White', '#ffffff'), group: 'Others', warning: 'Not enough' },
  {
    ...coloured('A rainbow whose maker gave it a very long name', '#e0457b'),
    group: 'Others',
    painted: { color: null, look: { colors: ['#e0457b', '#f0a030', '#35b06a', '#3c78d8'], side_by_side: false, finishes: [] } },
  },
  { ...coloured('Blue', '#2f6f8f'), group: 'Others' },
  { ...coloured('Red', '#b3202c'), group: 'Others' },
];

const ROWS = [
  { id: '1', name: 'support-camera.stl', detail: 'Version 3, 1.2 MB' },
  { id: '2', name: 'support-camera.step', detail: 'Version 1, 340 kB' },
];
const LINK = 'https://slicebook.example/join#7Qm2vX9cR4tLw8Kp';
const PLACE = 'https://slicebook.example/p/AZsxVbR2kLw9sYc6HfJd8Q/AZsxVbR2kLw9sYc6HfJd8g/1.1';

const GROUPS = [
  { name: 'link', title: 'Link' },
  { name: 'costs', title: 'What it costs', double: true },
  { name: 'materials', title: 'Price of a kilogram, by material', whole: true },
];
const NO_SPOOL = { spools: 0, unpriced: 0, lowest: null, highest: null, zero: [] };
const PRICED = [
  { name: 'PLA', files: 5, spools: 29, unpriced: 1, lowest: 13.11, highest: 14.95, zero: ['Burgundy'] },
  { ...NO_SPOOL, name: 'PETG', files: 2 },
  { ...NO_SPOOL, name: 'TPU', files: 1 },
];
type Look = NonNullable<InstanceType<typeof SpoolPicture>['$props']['spool']['look']>;
const looks = (left: number, color: string, look: Partial<Look> = {}) => ({
  color, left, full: 1000, look: { colors: [], side_by_side: false, finishes: [], ...look },
});
const RAINBOW = ['#fcb8c6', '#fcda94', '#a5d4ca', '#fab293'];
const SPOOLS = {
  Plain: looks(1000, '#afc33c'),
  'One after the other, silk': looks(1000, '#fcb8c6', { colors: RAINBOW, finishes: ['silk'] }),
  'Side by side, silk': looks(800, '#2b6ef1', { colors: ['#2b6ef1', '#9c37d3'], side_by_side: true, finishes: ['silk'] }),
  Glossy: looks(900, '#c8202a', { finishes: ['glossy'] }),
  Translucent: looks(900, '#009fa1', { finishes: ['translucent'] }),
  Sparkle: looks(1000, '#483d8b', { finishes: ['sparkle'] }),
  Marble: looks(700, '#ad4e38', { finishes: ['marble'] }),
  'Glows in the dark': looks(1000, '#0762c8', { finishes: ['glow'] }),
};
const prices = ref<Record<string, string>>({ 'materials/PETG': '22' });
const SUMS = [{ name: 'Wear', amount: '0.20 EUR' }, { name: 'One hour', amount: '0.23 EUR' }];

const CATEGORIES = [
  { id: 'screws', name: 'Screws', shape: 'screw' as const },
  { id: 'magnets', name: 'Magnets', shape: 'disc' as const },
];
const article = (name: string, category_id: string | null, each: number | null): Article => ({
  id: name, name, category_id, reference: '', link: '', price: each, pack: 1, each, uses: [], elsewhere: 0,
});
const ARTICLES = [
  article('Screw M3 x 8', 'screws', 0.05),
  article('Screw M3 x 12, countersunk', 'screws', 0.06),
  article('Magnet 6 x 3 mm', 'magnets', 0.12),
  article('Something whose maker gave it a very long name', null, null),
];
const opened = ref<string | null>('Magnet 6 x 3 mm');
const shape = ref<ArticleShape>('nut');
const looked = ref('');
const boxes = ref([true, false, false]);
const objects = ref(2);

const name = ref('Support camera');
const chosen = ref(true);
const tags = ref(['camera']);
const material = ref('pla');
const picked = ref('Yellow');
const journal = ref(true);
const password = ref('');
const comment = ref('Stronger ribs');
const dialog = ref(false);
</script>

<template>
  <div class="gallery">
    <h1>Components</h1>

    <section>
      <h2>Colours</h2>
      <ul class="swatches">
        <li v-for="colour in COLOURS" :key="colour">
          <span :style="{ background: `var(--${colour})` }" />
          <code>{{ colour }}</code>
        </li>
      </ul>
    </section>

    <section>
      <h2>Type</h2>
      <p v-for="size in SIZES" :key="size" :style="{ fontSize: `var(--text-${size})` }">
        {{ size }}: v003_support-camera.stl, 0.2 mm, 14 h 32
      </p>
    </section>

    <section>
      <h2>Buttons</h2>
      <div class="row">
        <UiButton variant="primary">Add a version</UiButton>
        <UiButton>Download</UiButton>
        <UiButton variant="quiet">Cancel</UiButton>
        <UiButton variant="danger">Delete</UiButton>
        <UiButton variant="primary" busy>Uploading</UiButton>
      </div>
    </section>

    <section>
      <h2>Fields</h2>
      <div class="form">
        <UiField v-model="name" label="Project name" hint="Used for the folder in the library.">
          <template #help><HelpTip topic="theme" subject="Project name" /></template>
        </UiField>
        <UiField label="Password" type="password" model-value="correct horse battery" />
        <NewPasswordField v-model="password" label="New password" username="owner" />
        <UiField label="Short name" error="This name is already used." model-value="support" />
        <UiTags v-model="tags" label="Tags" hint="Type a word, then Enter." :known="['camera', 'lamp', 'petg']" />
        <UiSelect v-model="material" label="Material" :options="MATERIALS" />
        <UiPicker
          v-model="picked"
          label="Spool"
          :choices="CHOICES"
          search="Find a spool"
          hint="Colour, brand, material, place"
          empty="No spool matches."
        />
        <UiSwitch v-model="journal" label="Keep a print journal" />
        <UiSwitch label="Not available" disabled />
        <UiCheck v-model="chosen" label="The good version" hint="The one to share and to print." />
        <UiCheck label="Not available" disabled />
      </div>
    </section>

    <section>
      <h2>Fields in groups</h2>
      <UiFieldGroups :groups="GROUPS">
        <template #link>
          <UiField v-model="name" label="Name" />
          <UiSelect v-model="material" label="Kind" :options="MATERIALS" hint="It shares the lines of its neighbours." />
        </template>
        <template #costs>
          <UiField label="Price" />
          <UiField label="A label that needs more than one line where there is little room for it" hint="For its whole life." />
          <SumBox about="1000 EUR over 5000 h" :lines="SUMS" total />
        </template>
        <template #materials>
          <MaterialPrices v-model="prices" setting="materials" :materials="PRICED" source="Spoolman" currency="EUR" />
        </template>
      </UiFieldGroups>
    </section>

    <section>
      <h2>Filaments</h2>
      <ul class="filaments">
        <li v-for="(spool, about) in SPOOLS" :key="about">
          <SpoolPicture :spool="spool" />
          <UiSwatch :color="spool.color" :look="spool.look" /> {{ about }}
        </li>
      </ul>
    </section>

    <section>
      <h2>Articles</h2>
      <UiFind v-model="looked" label="Find an article" hint="Name, reference, category" />
      <ArticleCabinet :articles="ARTICLES" :categories="CATEGORIES" currency="EUR" :current="opened" inside @open="opened = $event.id" />
      <div class="form"><ShapePicker v-model="shape" /></div>
    </section>

    <section>
      <h2>Boxes to tick</h2>
      <div class="ticks">
        <UiTick v-for="(ticked, at) in boxes" :key="at" :model-value="ticked" :number="at + 1" :label="`Print ${at + 1}`" @update:model-value="boxes[at] = $event" />
        <UiTick :model-value="true" label="Someone who only looks" disabled />
        <UiStepper v-model="objects" label="Number of objects" :text="`${objects} objects`" less="One object less" more="One object more" :min="1" :max="4" />
        <ArticlePicture shape="screw" name="M5 x 25" fit="line" class="low" />
        <ArticlePicture shape="screw" name="M5 x 25" fit="paper" />
        <SpoolFace :paint="{ color: '#2f6f8f' }" class="face" />
      </div>
    </section>

    <section>
      <h2>States</h2>
      <div class="row">
        <UiStatus>Idea</UiStatus>
        <UiStatus kind="success">Succeeded</UiStatus>
        <UiStatus kind="warning">Partial</UiStatus>
        <UiStatus kind="danger">Failed</UiStatus>
      </div>
    </section>

    <section>
      <h2>Notices</h2>
      <UiNotice>The library was scanned this morning.</UiNotice>
      <UiNotice kind="success">Password changed.</UiNotice>
      <UiNotice kind="warning">This page uses plain HTTP.</UiNotice>
      <UiNotice kind="danger">
        The server does not answer.
        <template #actions><UiButton>Try again</UiButton></template>
      </UiNotice>
    </section>

    <UiSection title="Form in a section" text="The reason of a failure stays next to the button.">
      <UiForm submit="Save" error="wrong_password">
        <UiField v-model="name" label="Folder" />
        <template #actions><UiButton variant="quiet">Cancel</UiButton></template>
      </UiForm>
    </UiSection>

    <UiSection title="Settings, one per line" rows>
      <UiSetting name="Library folder" action="Change">/library</UiSetting>
      <UiSetting name="Files" action="Scan" done="Scanned, nothing new.">Scanned yesterday</UiSetting>
      <UiSetting name="Printer" action="Connect" error="network">Not connected</UiSetting>
      <UiSetting name="Material">
        For new projects
        <template #actions><UiSelect v-model="material" label="Default material" :options="MATERIALS" bare /></template>
      </UiSetting>
      <UiSetting name="Old versions" action="Delete" danger>12 files</UiSetting>
    </UiSection>

    <section>
      <h2>List</h2>
      <UiRows :rows="ROWS" empty="No file yet.">
        <template #default="{ row }">
          <strong>{{ row.name }}</strong>
          <span class="muted">{{ row.detail }}</span>
        </template>
        <template #actions="{ row }">
          <UiButton :aria-label="`Download ${row.name}`">Download</UiButton>
        </template>
      </UiRows>
    </section>

    <section>
      <h2>Text to copy and QR code</h2>
      <UiSecret label="Link, shown only now" :value="LINK" />
      <UiQrCode :value="LINK" label="QR code of the link" />
    </section>

    <section>
      <h2>Labels, as large as there is room for</h2>
      <div class="labels">
        <LabelCard
          v-for="format in LABEL_FORMATS"
          :key="format"
          :format="format"
          :address="PLACE"
          :code="`QR code of the label, ${format}`"
          title="Camera mount"
          :lines="['arm.gcode, version 1', 'PETG Halden Yellow, 21 g', '0.2 mm, nozzle 0.4 mm']"
        />
      </div>
    </section>

    <section>
      <h2>Empty list</h2>
      <UiEmpty title="No file yet" text="Add a mesh or a source file to start its history.">
        <UiButton variant="primary">Add a file</UiButton>
      </UiEmpty>
    </section>

    <section>
      <h2>Dialog</h2>
      <div class="row">
        <UiButton @click="dialog = true">Open</UiButton>
      </div>
      <UiDialog
        v-model:open="dialog"
        title="Delete this version?"
        text="Version 3 and its file are removed from the library. This cannot be undone."
      >
        <template #actions>
          <UiButton @click="dialog = false">Keep it</UiButton>
          <UiButton variant="danger" @click="dialog = false">Delete</UiButton>
        </template>
      </UiDialog>
    </section>

    <section>
      <h2>Projects</h2>
      <ProjectPicture class="picture" project-id="" :photo-id="null" />
      <UiProgress label="Sending" :value="0.6" />
      <div class="form"><UiTextArea v-model="comment" label="Comment" hint="What changes in this version." /></div>
      <div>
        <UiMenu
          label="Actions on this file"
          :items="[
            { label: 'Rename', act: () => undefined },
            { label: 'Delete', danger: true, act: () => (dialog = true) },
          ]"
        />
      </div>
    </section>
  </div>
</template>

<style scoped>
.ticks {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-4);
}

.low {
  width: 6.5rem;
}

.face {
  width: 2.75rem;
}

.gallery,
.gallery section {
  display: grid;
  gap: var(--space-4);
}

.gallery {
  gap: var(--space-12);
  max-width: 60rem;
  margin-inline: auto;
}

.swatches {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(8rem, 1fr));
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.swatches span {
  display: block;
  height: 3rem;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.swatches code {
  font: var(--text-xs) var(--font-mono);
}

.labels {
  display: grid;
  gap: var(--space-4);
  max-width: 24rem;
}

.filaments {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(12rem, 1fr));
  gap: var(--space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.picture {
  max-width: 20rem;
}

.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
}

.form {
  display: grid;
  gap: var(--space-4);
  max-width: 24rem;
}
</style>
