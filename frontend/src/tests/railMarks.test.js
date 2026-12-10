import { describe, expect, it } from 'vitest';
import { railMarks } from '../utils/railMarks';

const askUser = (id, question) => ({
  id,
  role: 'assistant',
  content: '',
  tool_executions: [{
    tool_name: 'ask_user', status: 'completed', result: { input_request: { id: `q${id}`, question } },
  }],
});

describe('railMarks', () => {
  it('marks requests, questions with their answers, and display changes', () => {
    const messages = [
      { id: 1, role: 'user', content: '中心性を見たい' },
      askUser(2, 'どの中心性にしますか？'),
      { id: 3, role: 'user', content: '次数' },
      { id: 4, role: 'assistant', content: '描きました', tool_executions: [] },
      { localId: 'x', role: 'user', content: 'queued', status: 'queued' },
    ];
    const marks = railMarks(messages, new Map([[4, { number: 1 }]]));
    expect(marks.map((m) => [m.kind, m.key])).toEqual([
      ['request', '1'], ['question', '2'], ['view', '4'],
    ]);
    expect(marks[1].answer).toBe('次数');
    expect(marks[2].version.number).toBe(1);
  });

  it('leaves an unanswered question without an answer', () => {
    const [, question] = railMarks([{ id: 1, role: 'user', content: 'a' }, askUser(2, 'Which?')]);
    expect(question.answer).toBeNull();
  });
});
