import { createRouter, createWebHistory } from 'vue-router';
import type { RouteRecordRaw } from 'vue-router';
import { useAuthStore } from '../stores/useAuthStore';

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/LoginView.vue'),
    meta: { title: 'SAS-QA - 登录', public: true }
  },
  {
    path: '/',
    name: 'Portal',
    component: () => import('../views/PortalView.vue'),
    meta: { title: 'SAS-QA - 上传 Word 文档，快速生成结构化问卷', requiresAuth: true }
  },
  {
    path: '/workbench',
    name: 'Workbench',
    component: () => import('../views/WorkbenchView.vue'),
    meta: { title: 'SAS-QA - 工作台', requiresAuth: true }
  },
  {
    path: '/history',
    name: 'FullHistory',
    component: () => import('../views/FullHistoryView.vue'),
    meta: { title: 'SAS-QA - 历史解析记录', requiresAuth: true }
  },
  {
    path: '/preview/:id',
    name: 'Preview',
    component: () => import('../views/PreviewView.vue'),
    meta: { title: 'SAS-QA - 问卷结构化结果预览', requiresAuth: true }
  },
  {
    path: '/preview',
    redirect: '/workbench'
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/'
  }
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior() {
    return { top: 0 };
  }
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  if (auth.status === 'unknown') await auth.refreshSession();
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'Login', query: { redirect: to.fullPath } };
  }
  if (to.name === 'Login' && auth.isAuthenticated) {
    const redirect = typeof to.query.redirect === 'string' && to.query.redirect.startsWith('/')
      ? to.query.redirect
      : '/workbench';
    return redirect;
  }
  return true;
});

router.afterEach((to) => {
  if (to.meta.title) {
    document.title = to.meta.title as string;
  }
});

export default router;
