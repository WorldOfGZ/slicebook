<script setup lang="ts">
/**
 * The pages seen before signing in: a form, and a printed object on the bench.
 * The object is a demonstration one: nothing of the instance may show to a stranger.
 */
</script>

<template>
  <div class="entry">
    <section class="form"><slot /></section>
    <div class="object" />
  </div>
</template>

<style scoped>
.entry {
  --image: url('@/assets/entry-light.webp');

  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-6);
  overflow-x: clip;
}

:root[data-theme='dark'] .entry {
  --image: url('@/assets/entry-dark.webp');
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme='light']) .entry {
    --image: url('@/assets/entry-dark.webp');
  }
}

.form {
  display: grid;
  justify-items: start;
  gap: var(--space-4);
  width: 100%;
  max-width: 24rem;
}

.form > :deep(form) {
  width: 100%;
}

/* On a phone the object comes first, and takes the height that the form leaves. */
.object {
  position: relative;
  flex: 1 1 9rem;
  order: -1;
  width: 100%;
  min-height: 9rem;
  max-height: 17rem;
  pointer-events: none;
}

/* The picture is larger than its place: only the floor around the object goes past it. */
.object::before {
  position: absolute;
  inset: -14% -56% -14% -44%;
  background: var(--image) center / contain no-repeat;
  content: '';
}

/* A tablet held upright */
@media (width >= 40rem) {
  .object {
    max-height: 26rem;
  }
}

/* A computer, or anything held sideways: next to each other */
@media (width >= 64rem), (width >= 40rem) and (orientation: landscape) {
  .entry {
    flex-direction: row;
    gap: clamp(var(--space-6), 5vw, 7.5rem);
  }

  .form {
    flex: 0 0 24rem;
  }

  .object {
    flex: 0 1 50rem;
    order: 0;
    width: auto;
    height: min(39rem, 68dvh);
    max-height: none;
  }
}

/* A phone held sideways: the form scrolls, the object stays in sight. */
@media (width >= 40rem) and (height < 30rem) {
  .object {
    position: sticky;
    top: var(--space-6);
    align-self: start;
  }
}
</style>
