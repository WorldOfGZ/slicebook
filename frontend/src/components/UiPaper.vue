<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, useTemplateRef } from 'vue';

/**
 * What the browser prints in the place of the page. It is only there meanwhile, out of sight, and laid
 * out all the same: what goes on the paper may have to know how much of it is taken.
 */
const props = defineProps<{
  /** As CSS says it: "A4", "50mm 30mm". */
  size: string;
}>();

const printing = ref(false);
const paper = useTemplateRef<HTMLElement>('paper');
/** The size of the paper cannot be said in the style of an element, and a page has no other one to give. */
let sheet: CSSStyleSheet | undefined;
function done(): void {
  printing.value = false;
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter((one) => one !== sheet);
  window.removeEventListener('afterprint', done);
}
onBeforeUnmount(done);

/** A picture that does not come leaves its place empty. */
const PATIENCE = 8_000;
async function pictures(): Promise<void> {
  const late = [...(paper.value?.querySelectorAll('img') ?? [])].filter(({ complete }) => !complete);
  let timer = 0;
  const enough = new Promise((resolve) => (timer = window.setTimeout(resolve, late.length && PATIENCE)));
  await Promise.race([Promise.allSettled(late.map((one) => one.decode())), enough]);
  clearTimeout(timer);
}

async function print(): Promise<void> {
  done();
  const mine = (sheet = new CSSStyleSheet());
  sheet.replaceSync(`@page { size: ${props.size}; margin: 0 }`);
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  printing.value = true;
  await nextTick();
  await pictures();
  await nextTick();
  // Someone may have left, or asked again.
  if (!printing.value || mine !== sheet) return;
  // A phone goes on before anything is printed.
  window.addEventListener('afterprint', done);
  window.print();
}
defineExpose({ print });
</script>

<template>
  <Teleport v-if="printing" to="body">
    <div ref="paper" class="printed" aria-hidden="true"><slot /></div>
  </Teleport>
</template>

<style scoped>
.printed {
  position: fixed;
  top: 0;
  left: 0;
  height: 0;
  overflow: hidden;
  visibility: hidden;
  /* Paper is white, whatever the theme. */
  color-scheme: light;
  background: var(--qr-paper);
  color: var(--qr-ink);
}

@media print {
  .printed {
    position: static;
    height: auto;
    overflow: visible;
    visibility: visible;
  }
}
</style>

<style>
/* Everything else on the page, windows included, whatever it is laid out with. */
@media print {
  body:has(> .printed) > :not(.printed) {
    display: none !important;
  }

  body:has(> .printed) {
    min-height: 0;
    margin: 0;
    background: none;
  }
}
</style>
