<script setup lang="ts">
import { ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '../stores/useAuthStore';

const username = ref('');
const password = ref('');
const errorMessage = ref('');
const isSubmitting = ref(false);
const auth = useAuthStore();
const route = useRoute();
const router = useRouter();

const submit = async () => {
  errorMessage.value = '';
  if (!username.value.trim() || !password.value) {
    errorMessage.value = '请输入用户名和密码。';
    return;
  }
  isSubmitting.value = true;
  try {
    await auth.login(username.value.trim(), password.value);
    const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/')
      ? route.query.redirect
      : '/workbench';
    await router.replace(redirect);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登录失败，请稍后重试。';
  } finally {
    isSubmitting.value = false;
  }
};
</script>

<template>
  <main class="relative grid min-h-screen place-items-center overflow-hidden bg-[#eef7ff] px-4 py-8">
    <div aria-hidden="true" class="absolute inset-0 bg-cover bg-center bg-no-repeat" style="background-image: url('/images/login-questionnaire-flow.png')"></div>
    <div aria-hidden="true" class="absolute inset-0 bg-white/15"></div>
    <section class="relative z-10 mx-auto flex w-full max-w-md flex-col rounded-3xl border border-white/80 bg-white/90 p-7 shadow-[0_24px_70px_-24px_rgba(63,95,170,0.45)] backdrop-blur-md sm:p-9" aria-labelledby="login-title">
      <div class="mb-8 flex items-center gap-3">
        <div class="grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-blue-600 via-indigo-600 to-violet-600 text-xl font-bold text-white shadow-lg shadow-blue-500/25" aria-hidden="true">S</div>
        <div><p class="text-lg font-bold tracking-tight text-slate-900">SAS-QA</p><p class="text-sm text-slate-500">文档问卷生成工作台</p></div>
      </div>
      <div class="mb-3 inline-flex w-fit items-center gap-2 rounded-full bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-700"><span class="h-1.5 w-1.5 rounded-full bg-lime-500"></span>文档智能解析</div>
      <h1 id="login-title" class="text-2xl font-bold tracking-tight text-slate-900">登录</h1>
      <p class="mt-2 text-sm leading-6 text-slate-600">使用管理员为您创建的账号访问文档和问卷。</p>
      <form class="mt-7 space-y-5" @submit.prevent="submit">
        <div><label for="username" class="mb-2 block text-sm font-medium text-slate-800">用户名</label><input id="username" v-model="username" name="username" autocomplete="username" :disabled="isSubmitting" class="block min-h-11 w-full rounded-xl border border-slate-300 bg-white/90 px-3 text-base text-slate-900 outline-none transition focus:border-blue-600 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100" type="text" required /></div>
        <div><label for="password" class="mb-2 block text-sm font-medium text-slate-800">密码</label><input id="password" v-model="password" name="password" autocomplete="current-password" :disabled="isSubmitting" class="block min-h-11 w-full rounded-xl border border-slate-300 bg-white/90 px-3 text-base text-slate-900 outline-none transition focus:border-blue-600 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-100" type="password" required /></div>
        <p v-if="errorMessage" class="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{{ errorMessage }}</p>
        <button class="min-h-11 w-full rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-500/25 transition hover:from-blue-700 hover:to-indigo-700 focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:from-blue-300 disabled:to-indigo-300" type="submit" :disabled="isSubmitting">{{ isSubmitting ? '正在登录…' : '登录工作台' }}</button>
      </form>
    </section>
  </main>
</template>
