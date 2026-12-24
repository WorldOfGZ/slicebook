import { onBeforeUnmount, readonly, type Ref, ref } from 'vue';

/** Whether the screen answers a media query. It follows a window that changes, or a tablet that turns. */
export function useScreen(query: string): Readonly<Ref<boolean>> {
  const media = window.matchMedia(query);
  const matches = ref(media.matches);
  const measure = () => (matches.value = media.matches);
  media.addEventListener('change', measure);
  onBeforeUnmount(() => media.removeEventListener('change', measure));
  return readonly(matches);
}
