import {
  createRouter,
  createWebHistory,
  type RouteLocationNormalized,
  type RouteLocationRaw,
  type RouteRecordRaw,
} from 'vue-router';

import { within } from '@/browser';
import { isLate } from '@/fresh';
import { leadsTo, leadsToSheet } from '@/label';
import { useSession } from '@/stores/session';
import HomeView from '@/views/HomeView.vue';

declare module 'vue-router' {
  interface RouteMeta {
    /** Who sees the page: signed-in people unless it says otherwise. */
    access?: 'anyone' | 'signed_out' | 'setup' | 'admin';
  }
}

const routes: RouteRecordRaw[] = [
  { path: '/', component: HomeView },
  { path: '/search', component: () => import('@/views/SearchView.vue') },
  {
    path: '/filament',
    // The same page: what was read stays when one goes from one to the other.
    children: [
      { path: '', component: () => import('@/views/filament/FilamentView.vue') },
      { path: 'statistics', component: () => import('@/views/filament/FilamentView.vue'), props: { view: 'statistics' } },
    ],
  },
  {
    path: '/prints',
    children: [
      { path: '', component: () => import('@/views/PrintsView.vue') },
      { path: 'planned', component: () => import('@/views/PrintsView.vue'), props: { view: 'planned' } },
    ],
  },
  {
    path: '/projects',
    children: [
      { path: '', component: () => import('@/views/LibraryView.vue') },
      // Before the page of a project, which any other word would open
      { path: 'articles', component: () => import('@/views/LibraryView.vue'), props: { view: 'articles' } },
      { path: ':id', component: () => import('@/views/project/ProjectView.vue') },
      { path: ':id/sheet', component: () => import('@/views/project/SheetView.vue') },
    ],
  },
  // From the code of a label, then of a sheet
  { path: '/p/:project/:file/:place', redirect: ({ params }) => leadsTo(params) },
  { path: '/b/:project', redirect: ({ params }) => leadsToSheet(params) },
  { path: '/trash', component: () => import('@/views/TrashView.vue') },
  { path: '/setup', component: () => import('@/views/SetupView.vue'), meta: { access: 'setup' } },
  {
    path: '/sign-in',
    component: () => import('@/views/SignInView.vue'),
    meta: { access: 'signed_out' },
  },
  { path: '/join', component: () => import('@/views/JoinView.vue'), meta: { access: 'anyone' } },
  {
    path: '/new-password',
    component: () => import('@/views/NewPasswordView.vue'),
    meta: { access: 'anyone' },
  },
  {
    path: '/settings',
    component: () => import('@/views/settings/SettingsView.vue'),
    children: [
      { path: '', component: () => import('@/views/settings/AccountPage.vue') },
      { path: 'tokens', component: () => import('@/views/settings/TokensPage.vue') },
      { path: 'shares', component: () => import('@/views/settings/SharesPage.vue') },
      { path: 'about', component: () => import('@/views/settings/AboutPage.vue') },
      {
        path: 'printers',
        component: () => import('@/views/settings/PrintersPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'integrations',
        component: () => import('@/views/settings/IntegrationsPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'import',
        component: () => import('@/views/settings/ImportPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'people',
        component: () => import('@/views/settings/PeoplePage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'backup',
        component: () => import('@/views/settings/BackupPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'server',
        component: () => import('@/views/settings/ServerPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'activity',
        component: () => import('@/views/settings/ActivityPage.vue'),
        meta: { access: 'admin' },
      },
      {
        path: 'logs',
        component: () => import('@/views/settings/LogsPage.vue'),
        meta: { access: 'admin' },
      },
    ],
  },
  {
    path: '/:path(.*)*',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { access: 'anyone' },
  },
];

if (__DEV_UI__) {
  routes.unshift({
    path: '/dev/ui',
    component: () => import('@/views/dev/UiGallery.vue'),
    meta: { access: 'anyone' },
  });
}

/** Where to go instead, if the page is not for this person. The server checks again anyway. */
export async function redirect(to: RouteLocationNormalized): Promise<RouteLocationRaw | true> {
  const { access } = to.meta;
  if (access === 'anyone') return true;
  const session = useSession();
  if (!session.state) await session.load();
  // Without an answer from the server, App.vue explains it instead of the page.
  if (!session.state) return true;
  if (session.state === 'setup') return access === 'setup' || '/setup';
  if (session.state === 'signed_out') {
    if (access === 'signed_out') return true;
    return { path: '/sign-in', query: to.fullPath === '/' ? {} : { next: to.fullPath } };
  }
  if (access === 'setup' || access === 'signed_out') return '/';
  return access !== 'admin' || session.isAdmin || '/settings';
}

export const router = createRouter({
  history: createWebHistory(),
  routes,
  // Opening something above the page does not move it.
  scrollBehavior: (to, from, saved) => saved ?? (to.path === from.path ? false : { top: 0 }),
});
/** Where one is going, or is. */
export let heading = '/';
router.beforeEach((to, from) => {
  heading = to.fullPath;
  // The page of another version cannot be followed by one of this version. What is open on it stays for
  // as long as it is the same page.
  if (!isLate() || !from.matched.length || to.path === from.path) return redirect(to);
  window.location.assign(within(to.fullPath));
  // Nothing else happens until then.
  return new Promise<never>(() => undefined);
});
