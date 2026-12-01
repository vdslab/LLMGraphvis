import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fillDays, localDateKey } from '../utils/usageDays';

describe('fillDays', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 0, 4, 12));
  });
  afterEach(() => vi.useRealTimers());

  it('fills every day up to today with zero usage', () => {
    const recorded = { date: '2026-01-02', input_tokens: 5, output_tokens: 1, estimated_cost_usd: 0.1 };

    const days = fillDays([recorded], new Date(2026, 0, 1).toISOString());

    expect(days.map((d) => d.date)).toEqual(['2026-01-01', '2026-01-02', '2026-01-03', '2026-01-04']);
    expect(days[1]).toBe(recorded);
    expect(days[0]).toMatchObject({ input_tokens: 0, output_tokens: 0, task_count: 0 });
  });

  it('starts at the first recorded day when the period is all time', () => {
    expect(fillDays([{ date: '2026-01-03' }], null).map((d) => d.date))
      .toEqual(['2026-01-03', '2026-01-04']);
  });

  it('is empty with nothing recorded and no start', () => {
    expect(fillDays([], null)).toEqual([]);
  });

  it('keys days by local date', () => {
    expect(localDateKey(new Date(2026, 8, 7))).toBe('2026-09-07');
  });
});
