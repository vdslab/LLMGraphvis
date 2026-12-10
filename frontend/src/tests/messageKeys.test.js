import { describe, it, expect } from 'vitest';
import { carryRenderKeys, renderKeyOf } from '../utils/messageKeys';

describe('message render keys', () => {
  it('prefers the render key over the id', () => {
    expect(renderKeyOf({ id: 99, renderKey: 'stream-1' })).toBe('stream-1');
    expect(renderKeyOf({ id: 99 })).toBe('99');
  });

  it('keeps the keys of messages already on screen when the history reloads', () => {
    const previous = [
      { id: 'local-a', localId: 'local-a', renderKey: 'local-a', role: 'user', content: 'hello' },
      { id: 42, renderKey: '1700000000000', role: 'assistant', content: 'hi' },
    ];
    const stored = [
      { id: 41, role: 'user', content: 'hello' },
      { id: 42, role: 'assistant', content: 'hi' },
      { id: 43, role: 'assistant', content: 'new' },
    ];

    expect(carryRenderKeys(previous, stored).map(renderKeyOf))
      .toEqual(['local-a', '1700000000000', '43']);
  });

  it('matches each earlier user message at most once', () => {
    const previous = [{ id: 'l1', renderKey: 'l1', role: 'user', content: 'again' }];
    const stored = [
      { id: 1, role: 'user', content: 'again' },
      { id: 2, role: 'user', content: 'again' },
    ];

    expect(carryRenderKeys(previous, stored).map(renderKeyOf)).toEqual(['l1', '2']);
  });
});
