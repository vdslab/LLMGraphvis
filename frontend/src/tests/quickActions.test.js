import { describe, expect, it } from 'vitest';
import { MAX_QUICK_ACTIONS, quickActionsFor } from '../utils/quickActions';

const reply = (tools, content = '描画しました。') => ({
  role: 'assistant',
  content,
  tool_executions: tools.map((tool_name) => ({ tool_name, status: 'completed', result: {} })),
});

describe('quickActionsFor', () => {
  it('offers fixed defaults after a reply with no tools', () => {
    const ids = quickActionsFor([reply([])]).map((a) => a.id);
    expect(ids).toEqual(['overview', 'findKey', 'groups']);
  });

  it('follows what the tools did, at most three, in priority order', () => {
    const actions = quickActionsFor([
      reply(['visualization_set_filter', 'layout_forceatlas2', 'analysis_louvain_communities']),
    ]);
    expect(actions.map((a) => a.id)).toEqual(['extract', 'compareLayouts', 'tuneLayout']);
    expect(actions).toHaveLength(MAX_QUICK_ACTIONS);
    expect(actions[0].label).toBe('この条件で抽出する');
  });

  it('speaks the language of the reply', () => {
    const [first] = quickActionsFor([reply(['analysis_pagerank'], 'Done.')]);
    expect(first.label).toBe('Emphasize key nodes');
  });

  it('stays out of the way of a question and of the user’s own last message', () => {
    const question = reply([]);
    question.tool_executions = [{
      tool_name: 'ask_user', status: 'completed', result: { input_request: { id: 'q1' } },
    }];
    expect(quickActionsFor([question])).toEqual([]);
    expect(quickActionsFor([reply([]), { role: 'user', content: 'hi' }])).toEqual([]);
  });

  it('offers layout tuning only after a layout that has knobs', () => {
    const ids = quickActionsFor([reply(['layout_circular'])]).map((a) => a.id);
    expect(ids).toEqual(['compareLayouts']);
  });

  it('ignores failed tools and offers thinning for a hairball', () => {
    const message = reply(['layout_spring']);
    message.tool_executions[0].result = { layout_quality: { issues: ['dense_edges'] } };
    message.tool_executions.push({ tool_name: 'visualization_set_filter', status: 'failed' });
    expect(quickActionsFor([message]).map((a) => a.id)).toEqual(['thin', 'compareLayouts', 'tuneLayout']);
  });
});
