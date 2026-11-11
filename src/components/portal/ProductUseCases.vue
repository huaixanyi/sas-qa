<script setup lang="ts">
const useCases = [
  {
    icon: '📊',
    title: '市场调研与用户洞察',
    desc: '将几十页复杂的消费者评测与需求调研 Word 原稿秒级转为在线多分支问卷，缩短 80% 调研上线周期。',
    tags: ['消费者洞察', 'NPS满意度', '品牌评测']
  },
  {
    icon: '👥',
    title: '人力资源与组织评测',
    desc: '快速录入 360 度绩效打分表、员工满意度调查及新员工入职意向表，结构化直接对接 HRMS 系统。',
    tags: ['组织敬业度', '360评估', '企业文化']
  },
  {
    icon: '🎓',
    title: '学术科研与大样本量表',
    desc: '高精识别复杂李克特量表、评分矩阵与配额规则，保持题项原始编号与统计变量字典映射。',
    tags: ['李克特量表', '学术调查', '变量字典']
  },
  {
    icon: '🏥',
    title: '政企服务与医疗随访',
    desc: '规范政务便民评价表单、医院患者随访表与客户诉求反馈表，保障私有化与信息安全合规。',
    tags: ['便民表单', '健康随访', '安全合规']
  }
];
</script>

<template>
  <section class="max-w-6xl mx-auto my-14 px-4">
    <div class="text-center max-w-2xl mx-auto mb-10">
      <span class="px-3 py-1 rounded-full text-xs font-bold bg-purple-100 text-purple-700 tracking-wide">
        USE CASES · 广泛适用的业务场景
      </span>
      <h2 class="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight mt-3">
        赋能各领域调研专家与业务团队
      </h2>
      <p class="text-xs sm:text-sm text-slate-500 mt-2">
        无论调研规模大小，SAS-QA 都能为你省去机械繁复的人工搬运工作
      </p>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
      <div 
        v-for="item in useCases" 
        :key="item.title"
        class="bg-white rounded-3xl p-5 border border-slate-200/80 shadow-2xs hover:shadow-md hover:border-purple-200 transition-all flex flex-col justify-between"
      >
        <div>
          <div class="w-12 h-12 rounded-2xl bg-slate-50 border border-slate-100 flex items-center justify-center text-2xl mb-4 shadow-2xs">
            {{ item.icon }}
          </div>
          <h3 class="font-bold text-slate-900 text-base mb-2">
            {{ item.title }}
          </h3>
          <p class="text-xs text-slate-500 leading-relaxed mb-4">
            {{ item.desc }}
          </p>
        </div>

        <div class="flex flex-wrap gap-1.5 pt-3 border-t border-slate-100">
          <span 
            v-for="tag in item.tags" 
            :key="tag"
            class="px-2 py-0.5 rounded-md text-[10px] font-medium bg-slate-50 text-slate-600 border border-slate-200/60"
          >
            {{ tag }}
          </span>
        </div>
      </div>
    </div>
  </section>
</template>
