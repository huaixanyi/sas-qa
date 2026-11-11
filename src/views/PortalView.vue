<script setup lang="ts">
import { onMounted } from 'vue';
import PortalNavbar from '../components/portal/PortalNavbar.vue';
import PortalHero from '../components/portal/PortalHero.vue';
import ProductShowcase from '../components/portal/ProductShowcase.vue';
import ProductSteps from '../components/portal/ProductSteps.vue';
import PortalFeatures from '../components/portal/PortalFeatures.vue';
import ProductUseCases from '../components/portal/ProductUseCases.vue';
import PortalStats from '../components/portal/PortalStats.vue';
import ProductCTA from '../components/portal/ProductCTA.vue';
import PortalFooter from '../components/portal/PortalFooter.vue';
import ToastNotification from '../components/common/ToastNotification.vue';
import { useAppStore } from '../stores/useAppStore';

const appStore = useAppStore();

onMounted(() => {
  if (appStore.records.length === 0) {
    appStore.loadRecords();
    appStore.loadNotifications();
  }
});
</script>

<template>
  <div class="min-h-screen bg-mesh-portal relative flex flex-col justify-between overflow-x-hidden">
    <!-- Ambient glowing backdrop blobs -->
    <div class="pointer-events-none fixed inset-0 overflow-hidden z-0">
      <div class="absolute -top-24 -left-20 w-96 h-96 bg-lime-200/40 rounded-full blur-3xl"></div>
      <div class="absolute top-10 -right-20 w-[30rem] h-[30rem] bg-purple-200/45 rounded-full blur-3xl"></div>
      <div class="absolute top-1/2 left-1/3 w-[26rem] h-[26rem] bg-indigo-100/30 rounded-full blur-3xl"></div>
    </div>

    <!-- Page Content -->
    <div class="relative z-10 flex-1">
      <PortalNavbar />
      <PortalHero />
      
      <!-- Rich Product Introduction Sections -->
      <ProductShowcase />
      <ProductSteps />
      <PortalFeatures />
      <ProductUseCases />
      <PortalStats />
      <ProductCTA />
    </div>

    <PortalFooter />

    <!-- Overlays -->
    <ToastNotification />
  </div>
</template>
