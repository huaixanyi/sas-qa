import type { Question, QuestionOption, TextBinding } from '../types/questionnaire.ts';

const legacyPattern = /[【（(\[]\s*(?:插入|引用|代入)\s*([A-Za-z][A-Za-z0-9_.-]*)(?:\s*题)?\s*(?:的\s*)?(?:答案|回答)\s*[】）)\]]/g;
const fields = (q: Question) => [q.title, q.description || '', ...[...(q.options || []), ...(q.rows || []), ...(q.columns || [])].map(o => o.label)];
const empty = (value: unknown) => value == null || value === '' || (Array.isArray(value) && !value.length);
function uniqueOption(options: QuestionOption[] | undefined, alias: unknown): QuestionOption {
 const matches = (options || []).filter(o => [o.id, o.code, o.sourceCode].some(v => v != null && v === alias));
 if (matches.length !== 1) throw new Error('选项或矩阵行标识不存在或不唯一');
 return matches[0]!;
}

/** Only use the flow engine's active answers here; hidden answers must never be passed in. */
export function pipeQuestion(question: Question, questions: Question[], answers: Record<string, unknown>, attached: Record<string, Record<string, string>> = {}) {
 const warnings: string[] = [];
 const blockingErrors: string[] = [];
 const texts = fields(question);
 const bindings = [...(question.textBindings || [])];
 for (const text of texts) for (const match of text.matchAll(legacyPattern)) {
  if (!bindings.some(b => b.placeholder === match[0])) bindings.push({placeholder: match[0], sourceQuestionId: match[1]!, valueType: 'answer'});
 }
 const replacements = new Map<string, string>();
 const warn = (marker: string, reason: string) => warnings.push(`${question.code || question.id}：${marker || '答案引用'} — ${reason}`);
 const label = (source: Question, value: string) => {
  if ([...value.matchAll(legacyPattern)].length || (source.textBindings || []).some(b => b.placeholder && value.includes(b.placeholder))) throw new Error('来源标签含嵌套答案引用，请人工确认');
  return value;
 };
 const identity = (b: TextBinding) => JSON.stringify([b.sourceQuestionId, b.valueType ?? 'answer', b.optionCode ?? null, b.rowCode ?? null]);
 for (const binding of bindings) {
  const marker = binding.placeholder;
  try {
   if (!marker || !texts.some(t => t.includes(marker))) throw new Error('占位文本未出现在题干、说明或选项中');
   if (bindings.some(b => b.placeholder === marker && identity(b) !== identity(binding))) throw new Error('同一占位文本存在冲突绑定');
   if (bindings.some(b => b.placeholder && b.placeholder !== marker && (b.placeholder.includes(marker) || marker.includes(b.placeholder)))) throw new Error('占位文本互相重叠，请使用独立完整标记');
   const sources = questions.filter(q => q.id === binding.sourceQuestionId || q.code === binding.sourceQuestionId);
   if (sources.length !== 1) throw new Error('来源题号不存在或不唯一');
   const source = sources[0]!;
   const targetIndex = questions.indexOf(question);
   if (targetIndex < 0 || questions.indexOf(source) >= targetIndex) throw new Error('只能引用前面的题目');
   const answer = answers[source.id];
   const kind = binding.valueType || 'answer';
   if ((binding.optionCode != null && !['option_label','option_input'].includes(kind)) || (binding.rowCode != null && kind !== 'row_answer')) throw new Error('引用方式与选项或行标识不匹配');
   if (kind === 'answer') source.options?.forEach(option => label(source, option.label));
   if (kind === 'row_answer') source.columns?.forEach(column => label(source, column.label));
   let value = '';
   if (kind === 'option_label' || kind === 'option_input') {
    if (!['single_choice', 'multiple_choice'].includes(source.type)) throw new Error('该题型不支持指定选项引用');
    const option = uniqueOption(source.options, binding.optionCode);
    if (kind === 'option_input' && !option.hasInput) throw new Error('指定选项没有附加填空');
    if (kind === 'option_label') value = label(source, option.label);
    else {
     const selected = (Array.isArray(answer) ? answer : empty(answer) ? [] : [answer]).map(v => uniqueOption(source.options, v));
     if (selected.includes(option)) value = attached[source.id]?.[option.id] || '';
    }
   } else if (kind === 'row_answer') {
    if (source.type !== 'matrix' || (source.matrixType && source.matrixType !== 'single') || source.columns?.some(c => c.hasInput)) throw new Error('仅支持没有列填空的单选矩阵行答案');
    const row = uniqueOption(source.rows, binding.rowCode);
    if (!empty(answer)) {
     if (typeof answer !== 'object' || Array.isArray(answer)) throw new Error('矩阵答案格式不正确');
     const selected = answer![row.id];
     if (!empty(selected)) value = label(source, uniqueOption(source.columns, selected).label);
    }
   } else if (kind === 'answer') {
    if (!['text', 'number_input', 'single_choice', 'rating', 'nps'].includes(source.type)) throw new Error('该题型不支持整题答案引用，请指定选项或矩阵行');
    if (!empty(answer)) {
     if (typeof answer !== 'string' && typeof answer !== 'number') throw new Error('来源答案格式不正确');
     if (source.type === 'single_choice' || (['rating', 'nps'].includes(source.type) && source.options?.length)) {
      const option = uniqueOption(source.options, answer);
      value = option.hasInput ? attached[source.id]?.[option.id] || '' : label(source, option.label);
     } else value = String(answer) + (['rating', 'nps'].includes(source.type) ? '分' : '');
    }
   } else throw new Error('不支持的答案引用方式');
   replacements.set(marker, value);
   if (!value) warn(marker, '来源尚未作答、未选中或当前不可见，已显示为空');
  } catch (error) {
   warn(marker, error instanceof Error ? error.message : '无法解析答案引用');
   blockingErrors.push(warnings[warnings.length - 1]!);
  }
 }
 // Match only the original text. Inserted user content is never parsed again.
 const tokens = [...replacements.keys()].sort((a,b) => b.length-a.length);
 const interpolate = (text: string) => {
  let output = '', position = 0;
  while (position < text.length) {
   const token = tokens.find(t => text.startsWith(t, position));
   if (token) { output += replacements.get(token); position += token.length; }
   else output += text[position++];
  }
  return output;
 };
 const options = (values: QuestionOption[] | undefined) => values?.map(o => ({...o, label: interpolate(o.label)}));
 return {question: {...question, title: interpolate(question.title), description: question.description == null ? question.description : interpolate(question.description), options: options(question.options), rows: options(question.rows), columns: options(question.columns)}, warnings: [...new Set(warnings)], blockingErrors: [...new Set(blockingErrors)]};
}
