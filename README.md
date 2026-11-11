# SAS-QA 前端项目

基于 **Vue 3 + TypeScript + Tailwind CSS + Pinia + Vite** 构建的智能 Word 问卷结构化解析 SaaS 前端平台。
高精还原并实现了两套核心视觉样式：
1. **产品门户页**（参考 `门户页样式.png`）
2. **工作台页面**（参考 `工作台前端样式.png`）

---

## 🌟 核心视觉与交互特色

- **高精视觉还原**：
  - 渐变立体 Brand Logo 与微交互（紫绿蓝渐变与星芒微光）
  - 独特的霓虹柠檬绿（Neon Lime `#C8F532`）与深沉岩黑（`#111827`）按钮配色体系
  - 萌趣手绘风涂鸦标注（紫色弧线箭头、手绘字“让文档变成可用的数据！”、“AI 助力 高效解析”、“拖拽文件到这里开始解析吧！”）
  - 3D 拟真 Word 文档上传插画（带蓝色 W 标识、黄色火花与立体折角纸张）
  - 弥散柔光背景（Mint / Lilac / Purple Mesh Gradients）
- **完整的 Mock 接口模拟与状态流转**：
  - 真实拖拽与点击上传（支持 `.doc` / `.docx`，支持体积校验，支持预设示例一键解析）
  - 仿真多阶段 AI 智能解析弹窗动画（段落提取 → AI 语义分析 → 逻辑分支关联 → 结构化生成）
  - 烟花彩带与 Toast 交互反馈（Canvas Confetti）
  - 问卷结构化结果在线抽屉/弹窗预览（含单选、多选、评分、问答题型渲染，支持“答卷人体验模式”及“JSON Schema 导出”）
  - 历史记录管理（重命名、重新解析、删除、状态过滤、全文检索）

---

## 📁 功能模块清晰拆分架构

```text
sas-qa/
├── public/
│   └── logo.svg                     # 品牌 SVG 矢量图标
├── src/
│   ├── api/                         # 接口层（先期 Mock 数据，后续可无缝对接后端接口）
│   │   ├── index.ts                 # 统一 API 客户端（包含本地缓存与模拟延时）
│   │   └── mockData.ts              # 预设历史记录、问卷 Schema、通知消息
│   ├── types/                       # 全局 TypeScript 类型定义
│   │   ├── questionnaire.ts         # 问卷、题目、选项、跳题规则定义
│   │   ├── record.ts                # 上传任务、解析状态、历史记录定义
│   │   └── index.ts
│   ├── stores/                      # Pinia 状态管理
│   │   └── useAppStore.ts           # 历史列表、解析队列、预览弹窗、通知等全局状态
│   ├── router/                      # Vue Router 路由配置
│   │   └── index.ts                 # 门户页 (/)、工作台 (/workbench)、全部历史 (/history)
│   ├── components/
│   │   ├── common/                  # 通用原子与微交互组件
│   │   │   ├── BrandLogo.vue        # 品牌 Logo 及工作台面包屑
│   │   │   ├── StatusBadge.vue      # "解析完成" / "解析中" / "解析失败" 徽标
│   │   │   ├── WordDocGraphic.vue   # 3D Word 文档拟真插画
│   │   │   ├── DoodleDecorations.vue# 紫色手绘涂鸦文案与箭头装饰
│   │   │   ├── NotificationPopover.vue # 顶部通知气泡下拉
│   │   │   ├── UserAvatarMenu.vue   # 用户头像菜单与重置数据
│   │   │   └── ToastNotification.vue# 悬浮操作提示 Toast
│   │   ├── portal/                  # 门户页模块
│   │   │   ├── PortalNavbar.vue     # 门户顶部导航（产品、方案、资源、定价、立即使用）
│   │   │   ├── PortalHero.vue       # 视觉 Hero 区域与 CTA 按钮
│   │   │   ├── PortalInteractiveCard.vue # 门户内嵌的拟真工作台预览卡片
│   │   │   ├── PortalFeatures.vue   # 4 大核心特性（Word支持、安全可靠、AI解析、结构化结果）
│   │   │   ├── PortalStats.vue      # 统计数据栏（50万+、98%、10倍）
│   │   │   └── PortalFooter.vue     # 网站页脚
│   │   ├── workbench/               # 工作台模块
│   │   │   ├── WorkbenchNavbar.vue  # 工作台导航条（空间切换、历史记录、通知、头像）
│   │   │   ├── UploadDropzone.vue   # 拖拽上传区域（支持真文件与示例一键体验）
│   │   │   ├── WorkbenchFeatures.vue# 工作台 3 大特性横条
│   │   │   ├── HistorySection.vue   # 历史解析记录区域
│   │   │   ├── HistoryCard.vue      # 历史记录单卡片（更多菜单、预览、状态）
│   │   │   └── ParsingModal.vue     # AI 解析 4 步流程动画模拟
│   │   └── questionnaire/           # 问卷结构化结果模块
│   │       ├── QuestionnaireModal.vue   # 问卷全屏/弹窗预览（结构视图/答卷模式/JSON）
│   │       └── QuestionCard.vue     # 单题渲染（单选、多选、评分、文本、逻辑规则）
│   ├── views/                       # 顶层页面视图
│   │   ├── PortalView.vue           # 门户首页
│   │   ├── WorkbenchView.vue        # 工作台主页
│   │   └── FullHistoryView.vue      # 全部历史记录管理与搜索页
│   ├── App.vue
│   ├── main.ts
│   └── style.css                    # Tailwind CSS v4 与自定义动画样式
├── package.json
├── vite.config.ts
└── tsconfig.json
```

---

## 🚀 启动与运行指南

详见完整的启动与环境部署文档：[`start.md`](./start.md) 或双击运行根目录的 [`start.bat`](./start.bat)。

### 1. 后端服务启动
```bash
pip install -r backend/requirements.txt
python backend/run.py
```
- 后端 Swagger 接口文档：`http://localhost:8000/api/v1/docs`
- 完整 API 接口文档：[`api.md`](./api.md)
- 后端架构方案与设计：[`back.md`](./back.md)

### 2. 前端服务启动
```bash
pnpm install
pnpm dev
```
启动后在浏览器访问：`http://localhost:5173`

---

## 💡 快捷页面路由
- `http://localhost:5173/`：产品门户首页（产品介绍、3步流程、对比演示、使用场景）
- `http://localhost:5173/workbench`：工作台界面（对应 `工作台前端样式.png`，拖拽上传、AI解析）
- `http://localhost:5173/history`：全部历史解析记录与搜索管理页
- `http://localhost:5173/preview/:id`：**独立问卷结构化结果预览与答卷工作台页面**（无弹框，支持结构化视图、答卷人体验模式、JSON Schema、题目大纲跳转及多端格式导出）
