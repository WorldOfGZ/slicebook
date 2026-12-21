import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router';

import HomeView from '@/views/HomeView.vue';

const routes: RouteRecordRaw[] = [
  { path: '/', component: HomeView },
  { path: '/:path(.*)*', component: () => import('@/views/NotFoundView.vue') },
];

if (__DEV_UI__) {
  routes.unshift({ path: '/dev/ui', component: () => import('@/views/dev/UiGallery.vue') });
}

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
});
