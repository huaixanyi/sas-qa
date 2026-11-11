# Step 02: 前端工程脚手架搭建与模块拆分

## 1. 工程初始化与依赖选型

前端工程直接建立在项目根目录，保证运行最精简、无多余嵌套。

### 1.1 核心依赖安装
```bash
# 安装生产依赖
pnpm add vue@^3.5.43 vue-router@^4.0.0 pinia@^4.0.3 @lucide/vue@^1.47.0 canvas-confetti@^1.9.4

# 安装开发依赖
pnpm add -D vite@^8.3.0 @vitejs/plugin-vue@^6.0.9 tailwindcss@^4.3.3 @tailwindcss/vite@^4.3.3 typescript@^7.0.2 @types/canvas-confetti @types/node
```

### 1.2 Vite 与 Tailwind CSS v4 配置
采用现代 `@tailwindcss/vite` 原生插件加速编译，无需繁杂的 postcss.config 文件：

```typescript
// vite.config.ts
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    host: true,
  },
})
```

在 `src/style.css` 中直接引入并定制弥散光效类：
```css
@import "tailwindcss";

.bg-mesh-portal {
  background-image: 
    radial-gradient(circle at 10% 20%, rgba(217, 249, 157, 0.35) 0%, transparent 40%),
    radial-gradient(circle at 90% 15%, rgba(221, 214, 254, 0.45) 0%, transparent 45%),
    radial-gradient(circle at 50% 60%, rgba(238, 242, 255, 0.5) 0%, transparent 60%);
}
```

---

## 2. 领域数据模型定义（Domain Types）

在 `src/types/` 中确立完整类型体系：

### 2.1 问卷模型 (`src/types/questionnaire.ts`)
```typescript
export type QuestionType = 
  | 'single_choice' 
  | 'multiple_choice' 
  | 'text' 
  | 'rating' 
  | 'matrix' 
  | 'nps';

export interface QuestionOption {
  id: string;
  code: string; // 'A', 'B', 'C'
  label: string;
  hasInput?: boolean;
  quota?: number;
}

export interface LogicRule {
  targetQuestionId: string;
  condition: 'equals' | 'includes' | 'not_equals';
  conditionValue: string | string[];
  action: 'show' | 'hide' | 'jump_to';
}

export interface Question {
  id: string;
  number: number;
  type: QuestionType;
  title: string;
  description?: string;
  isRequired: boolean;
  options?: QuestionOption[];
  minSelect?: number;
  maxSelect?: number;
  maxScore?: number;
  logicRules?: LogicRule[];
}

export interface QuestionnaireData {
  id: string;
  title: string;
  subtitle?: string;
  description?: string;
  createdAt: string;
  updatedAt: string;
  totalQuestions: number;
  questions: Question[];
  metadata?: {
    originalFileName: string;
    fileSize: string;
    parsingDuration: string;
    accuracyScore: number;
    wordCount: number;
  };
}
```

### 2.2 任务与记录模型 (`src/types/record.ts`)
```typescript
export type ParseStatus = 'completed' | 'parsing' | 'failed';

export interface HistoryRecord {
  id: string;
  fileName: string;
  fileSize: string;
  uploadTime: string;
  status: ParseStatus;
  progress?: number;
  statusText?: string;
  questionnaire?: QuestionnaireData;
}
```

---

## 3. 全局状态管理层（Pinia Store）

在 `src/stores/useAppStore.ts` 中维护全局单一数据流：
- **历史记录列表**：`records: HistoryRecord[]`
- **当前处理文档**：`currentParsingFile`
- **解析弹窗与进度控制**：`isParsingModalOpen`, `parsingStep`, `parsingPercent`
- **系统通知与角标**：`notifications`, `unreadNotificationsCount`
- **反馈浮层**：`toasts`（支持 success / info / error）
- **核心动作**：
  - `startParsingProcess(file)`：触发真实文件上传或示例一键体验，驱动阶段动画；
  - `deleteRecord(id)` / `renameRecord(id, newName)`：提供乐观更新与反馈；
  - `openPreview(record)`：直接触发路由跳转至 `/preview/${record.id}`。

---

## 4. 路由系统规划（Vue Router）

在 `src/router/index.ts` 规划 4 条明确路由：
1. `/`：门户首页（`PortalView.vue`）
2. `/workbench`：工作台界面（`WorkbenchView.vue`）
3. `/history`：全量历史记录管理与搜索页（`FullHistoryView.vue`）
4. `/preview/:id`：**独立问卷结构化结果预览与答卷页（`PreviewView.vue`）**
5. `/preview`：重定向至默认基准示例 `/preview/rec-1`
