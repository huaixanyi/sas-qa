import { HistoryRecord, QuestionnaireData, NotificationItem } from '../types';

export const mockSampleQuestionnaire: QuestionnaireData = {
  id: 'q-sample-01',
  title: '2024年智能办公软件用户满意度与需求调研',
  subtitle: '本问卷由 Word 文档《产品需求文档.docx》经 SAS-QA AI 自动化解析生成',
  description: '尊敬的用户您好，为了持续改善智能办公产品的使用体验，我们需要了解您的工作习惯及核心诉求。本问卷大约占用您 3-5 分钟时间。',
  createdAt: '2024-09-12 14:30',
  updatedAt: '2024-09-12 14:31',
  totalQuestions: 6,
  metadata: {
    originalFileName: '产品需求文档.docx',
    fileSize: '3.8 MB',
    parsingDuration: '4.2 秒',
    accuracyScore: 99.2,
    wordCount: 1420
  },
  questions: [
    {
      id: 'q1',
      number: 1,
      type: 'single_choice',
      title: '您当前所在的行业领域是？',
      description: '请选择与您日常业务最贴合的行业类别',
      isRequired: true,
      options: [
        { id: 'opt-1-1', code: 'A', label: '互联网 / 软件 / IT信息技术' },
        { id: 'opt-1-2', code: 'B', label: '金融 / 银行 / 证券保险' },
        { id: 'opt-1-3', code: 'C', label: '教育 / 科研 / 咨询学术机构' },
        { id: 'opt-1-4', code: 'D', label: '制造业 / 消费品 / 供应链' },
        { id: 'opt-1-5', code: 'E', label: '其他（请注明）', hasInput: true }
      ]
    },
    {
      id: 'q2',
      number: 2,
      type: 'multiple_choice',
      title: '您日常处理问卷或结构化文档时，最常遇到的痛点是什么？',
      description: '【多选题】最多可选择 3 项',
      isRequired: true,
      minSelect: 1,
      maxSelect: 3,
      options: [
        { id: 'opt-2-1', code: 'A', label: 'Word文档格式复杂，人工录入问卷系统耗时费力' },
        { id: 'opt-2-2', code: 'B', label: '题目与选项逻辑关系容易错漏，人工核对成本高' },
        { id: 'opt-2-3', code: 'C', label: '版本更迭频繁，难以快速在线同步协同与导出' },
        { id: 'opt-2-4', code: 'D', label: '问卷多端适配效果差，移动端体验不佳' },
        { id: 'opt-2-5', code: 'E', label: '缺少自动化的数据汇总与分析能力' }
      ]
    },
    {
      id: 'q3',
      number: 3,
      type: 'single_choice',
      title: '您是否使用过 AI 辅助的文档解析工具？',
      isRequired: true,
      options: [
        { id: 'opt-3-1', code: 'A', label: '经常使用，已经是工作流的必备部分' },
        { id: 'opt-3-2', code: 'B', label: '偶尔尝试，但现有工具准确率不够理想' },
        { id: 'opt-3-3', code: 'C', label: '从未听说或使用过此类工具' }
      ],
      logicRules: [
        {
          targetQuestionId: 'q4',
          condition: 'equals',
          conditionValue: 'opt-3-1',
          action: 'show'
        }
      ]
    },
    {
      id: 'q4',
      number: 4,
      type: 'rating',
      title: '若使用过 AI 解析，您对其整体准确率与排版保持程度的评分是：',
      description: '1分代表非常不满意，5分代表完全符合预期',
      isRequired: false,
      maxScore: 5
    },
    {
      id: 'q5',
      number: 5,
      type: 'multiple_choice',
      title: '您希望 SAS-QA 优先提供哪些格式的结构化导出能力？',
      description: '【多选题】请选择您期望的输出格式',
      isRequired: true,
      options: [
        { id: 'opt-5-1', code: 'A', label: '主流在线问卷平台一键导入（腾讯问卷 / 问卷星）' },
        { id: 'opt-5-2', code: 'B', label: '标准化 JSON / API 接口数据输出' },
        { id: 'opt-5-3', code: 'C', label: 'Excel / CSV 题库表格' },
        { id: 'opt-5-4', code: 'D', label: '清洗整理后的规范化 Word / PDF' }
      ]
    },
    {
      id: 'q6',
      number: 6,
      type: 'text',
      title: '您对 SAS-QA 还有哪些功能建议或期待？',
      description: '您的建议将直接反馈给产研团队，非常感谢您的支持！',
      isRequired: false
    }
  ]
};

export const mockBusinessPlanQuestionnaire: QuestionnaireData = {
  id: 'q-sample-02',
  title: '企业数字化转型战略规划评估调研表',
  subtitle: '源自《商业计划书.docx》附件4 问卷结构提取',
  description: '本评估表用于梳理企业在数字化底座、业务上云及AI智能化建设方面的现状与预算规划。',
  createdAt: '2024-09-10 14:20',
  updatedAt: '2024-09-10 14:22',
  totalQuestions: 4,
  metadata: {
    originalFileName: '商业计划书.docx',
    fileSize: '5.2 MB',
    parsingDuration: '5.1 秒',
    accuracyScore: 98.6,
    wordCount: 2310
  },
  questions: [
    {
      id: 'bp-1',
      number: 1,
      type: 'single_choice',
      title: '企业当前处于数字化转型的哪一发展阶段？',
      isRequired: true,
      options: [
        { id: 'bp-1-1', code: 'A', label: '初步信息化阶段（以单机办公软件为主）' },
        { id: 'bp-1-2', code: 'B', label: '系统集成阶段（ERP/CRM等核心系统初步连通）' },
        { id: 'bp-1-3', code: 'C', label: '数据驱动阶段（全链路数据打通，具备BI与决策看板）' },
        { id: 'bp-1-4', code: 'D', label: '全面智能化阶段（广泛引入AI Agent与自动化大模型）' }
      ]
    },
    {
      id: 'bp-2',
      number: 2,
      type: 'rating',
      title: '团队对引入前沿 AI 工具（如智能文档解析、自动生成报告）的开放意愿度：',
      isRequired: true,
      maxScore: 5
    },
    {
      id: 'bp-3',
      number: 3,
      type: 'multiple_choice',
      title: '下一年度在企业数字化软硬件投入的重点预算方向：',
      isRequired: true,
      options: [
        { id: 'bp-3-1', code: 'A', label: '自动化办公与生产力增强工具（SaaS）' },
        { id: 'bp-3-2', code: 'B', label: '私有化部署大模型与数据安全网关' },
        { id: 'bp-3-3', code: 'C', label: '客户关系与营销全渠道打通' },
        { id: 'bp-3-4', code: 'D', label: '内部员工培训与数字人才建设' }
      ]
    },
    {
      id: 'bp-4',
      number: 4,
      type: 'text',
      title: '推进数字化转型过程中最担忧的安全或合规隐患：',
      isRequired: false
    }
  ]
};

export const mockMeetingNotesQuestionnaire: QuestionnaireData = {
  id: 'q-sample-03',
  title: '跨部门敏捷协同与需求评审反馈问卷',
  subtitle: '源自《会议纪要.docx》中列席人员议题评测表',
  description: '快速收集各职能线对本次版本迭代周期的评审效率与阻塞点反馈。',
  createdAt: '2024-09-05 09:40',
  updatedAt: '2024-09-05 09:42',
  totalQuestions: 3,
  metadata: {
    originalFileName: '会议纪要.docx',
    fileSize: '1.4 MB',
    parsingDuration: '2.8 秒',
    accuracyScore: 99.8,
    wordCount: 880
  },
  questions: [
    {
      id: 'mn-1',
      number: 1,
      type: 'single_choice',
      title: '本次会议议题的讨论充分度及结论明确度：',
      isRequired: true,
      options: [
        { id: 'mn-1-1', code: 'A', label: '非常充分，各方分工与时间节点清晰' },
        { id: 'mn-1-2', code: 'B', label: '基本明确，部分边缘逻辑待离线确认' },
        { id: 'mn-1-3', code: 'C', label: '欠缺共识，需组织二次专项专题研讨' }
      ]
    },
    {
      id: 'mn-2',
      number: 2,
      type: 'rating',
      title: '对本次评审效率与会前材料准备的整体评分：',
      isRequired: true,
      maxScore: 5
    },
    {
      id: 'mn-3',
      number: 3,
      type: 'text',
      title: '需要主会人进一步推进或协调的外部依赖事项：',
      isRequired: false
    }
  ]
};

export const mockInitialRecords: HistoryRecord[] = [
  {
    id: 'rec-1',
    fileName: '产品需求文档.docx',
    fileSize: '3.8 MB',
    uploadTime: '2024-09-12 14:30',
    status: 'completed',
    statusText: '解析完成',
    questionnaire: mockSampleQuestionnaire
  },
  {
    id: 'rec-2',
    fileName: '商业计划书.docx',
    fileSize: '5.2 MB',
    uploadTime: '2024-09-10 14:20',
    status: 'completed',
    statusText: '解析完成',
    questionnaire: mockBusinessPlanQuestionnaire
  },
  {
    id: 'rec-3',
    fileName: '项目方案.docx',
    fileSize: '4.6 MB',
    uploadTime: '2024-09-08 10:15',
    status: 'parsing',
    progress: 68,
    statusText: '解析中',
    questionnaire: {
      id: 'q-sample-parsing',
      title: '项目方案核心指标与风险排查表',
      totalQuestions: 5,
      createdAt: '2024-09-08 10:15',
      updatedAt: '2024-09-08 10:15',
      questions: []
    }
  },
  {
    id: 'rec-4',
    fileName: '会议纪要.docx',
    fileSize: '1.4 MB',
    uploadTime: '2024-09-05 09:40',
    status: 'completed',
    statusText: '解析完成',
    questionnaire: mockMeetingNotesQuestionnaire
  }
];

export const mockNotifications: NotificationItem[] = [
  {
    id: 'notif-1',
    title: '文档解析成功',
    content: '《产品需求文档.docx》已完成结构化问卷提取，共提取6道题目。',
    time: '10分钟前',
    read: false,
    type: 'success'
  },
  {
    id: 'notif-2',
    title: '系统升级通知',
    content: 'SAS-QA AI 2.0 深度语义模型已上线，复杂跳题逻辑识别率提升40%。',
    time: '2天前',
    read: true,
    type: 'info'
  },
  {
    id: 'notif-3',
    title: '导出成功',
    content: '《商业计划书.docx》已成功导出为标准问卷星格式。',
    time: '2024-09-10',
    read: true,
    type: 'success'
  }
];
