export type QuestionType = 
  | 'single_choice' 
  | 'multiple_choice' 
  | 'text' 
  | 'number_input'
  | 'rating' 
  | 'ranking'
  | 'matrix' 
  | 'nps' | 'description';

export type Outcome = 'success' | 'screenout' | 'overquota' | 'refusal' | 'callback';
export interface ReviewIssue { code: string; message: string; questionId?: string | null; sourceIds: string[]; blocking: boolean }
export interface UnresolvedSemantic { kind: 'loop' | 'randomization' | 'carry_forward' | 'quota' | 'matrix_branch' | 'dynamic_binding'; sourceQuestionCode?: string | null; targetQuestionCode?: string | null; rawText: string; sourceIds: string[] }
export interface QuestionMapItem { code: string; type: QuestionType; captureKind: 'simple' | 'numeric_with_coded_band'; boundaryStartSourceId: string; boundaryEndSourceId: string; typeEvidenceSourceIds: string[]; boundaryEvidenceSourceIds: string[]; confidence: number; rationale: string }
export interface SharedOptionLink { questionCode: string; tableSourceId: string; columnIndex: number; optionSourceIds: string[] }
export interface QuestionDetailArtifact { code: string; type: QuestionType; sourceIds: string[]; sharedOptionLinks: SharedOptionLink[] }
export interface RuleMapArtifact { rules: Record<string, unknown>[]; textBindings: Record<string, unknown>[]; optionVisibilityRules: Record<string, unknown>[]; unresolvedSemantics: UnresolvedSemantic[] }
export interface ExtractionArtifacts { questionMap: QuestionMapItem[]; questionDetails: QuestionDetailArtifact[]; ruleMap: RuleMapArtifact }
export interface SourceBlock { id:string;kind:string;text:string;location:string;story:'body'|'header'|'footer';orderIndex:number;cells?:{row:number;column:number;location:string;text:string}[];structure?:Record<string,unknown> }
export interface ConditionExpression { op:'all'|'any'|'not'|'eq'|'ne'|'in'|'not_in'|'gt'|'gte'|'lt'|'lte'|'answered'|'not_answered';questionId?:string|null;value?:string|number|string[]|null;children:ConditionExpression[] }
export interface SurveyCapability { key:string;label:string;status:'supported'|'manual';description:string;evidence:string }
export interface SurveyAnalysis { issues:ReviewIssue[];canExportSur2:boolean;capabilities:SurveyCapability[];flowVersion:string;verificationScope?:string }

export interface QuestionOption {
  visibleWhen?: ConditionExpression | null;
  id: string;
  code: string; // e.g. 'A', 'B', 'C'
  sourceCode?: string | null;
  label: string;
  hasInput?: boolean; // If option has "Other, please specify"
  isExclusive?: boolean; // If option is mutually exclusive like "None of the above"
  quota?: number;
  instruction?: string | null;
  sourceIds?: string[];
  outcome?: Outcome | null;
  isTerminate?: boolean;
  jumpTo?: string | null;
}

export interface LogicRule {
  targetQuestionId: string;
  condition?: 'equals' | 'includes' | 'not_equals';
  conditionValue?: string | number | string[] | null;
  when?: ConditionExpression | null;
  action: 'show' | 'hide' | 'jump_to' | 'terminate';
  outcome?: Outcome | null;
  sourceIds?: string[];
  rawText?: string | null;
}

export interface TextBinding {
  placeholder: string;
  sourceQuestionId: string;
  valueType?: 'answer' | 'option_label' | 'option_input' | 'row_answer';
  optionCode?: string | null;
  rowCode?: string | null;
  sourceIds?: string[];
}

export interface Question {
  textBindings?: TextBinding[];
  id: string;
  code?: string | null;
  number: number;
  type: QuestionType;
  matrixType?: 'single'|'multiple'|'text';
  title: string;
  description?: string;
  isRequired: boolean;
  options?: QuestionOption[];
  rows?: QuestionOption[];
  columns?: QuestionOption[];
  minSelect?: number;
  maxSelect?: number;
  maxScore?: number;
  minValue?: number;
  maxValue?: number;
  mutexPairs?: string[][];
  logicRules?: LogicRule[];
  role?: 'research' | 'screening' | 'contact' | 'callback';
  audience?: 'respondent' | 'interviewer' | 'system';
  interviewerInstruction?: string | null;
  sourceIds?: string[];
  rawText?: string | null;
  isHidden?: boolean;
  isSilentRecord?: boolean;
  minScore?: number | null;
  requiredSource?: 'explicit' | 'default' | 'unspecified';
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
  sourceBlocks?:SourceBlock[];
  surveyMode?: 'unknown' | 'cati' | 'cawi';
  welcomeText?: string | null;
  endText?: string | null;
  contentBlocks?: { id: string; kind: 'introduction' | 'closing' | 'section' | 'admin' | 'unclassified'; text: string; sourceIds: string[]; audience: 'respondent' | 'interviewer' | 'system'; orderIndex?: number | null }[];
  issues?: ReviewIssue[];
  unresolvedSemantics?: UnresolvedSemantic[];
  extractionArtifacts?: ExtractionArtifacts;
  reviewStatus?: 'unreviewed' | 'reviewed';
  metadata?: {
    originalFileName: string;
    fileSize: string;
    parsingDuration: string;
    accuracyScore?: number | null;
    parserMode?: 'llm' | 'heuristics' | 'fallback' | 'legacy';
    fallbackReason?: string | null;
    wordCount: number;
  };
}
