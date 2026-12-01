import { describe, expect, it } from 'vitest';
import { formatValue, percent, sameValues, snap } from '../utils/parameterTuning';

const field = { minimum: 0.2, maximum: 3, step: 0.1 };

describe('parameter tuning helpers', () => {
  it('snaps to the step grid from the minimum, without float noise', () => {
    expect(snap('1.04', field)).toBe(1.0);
    expect(snap('0.36', field)).toBe(0.4);
    expect(snap('', field)).toBe('');
  });

  it('formats at the step precision and shows unset as auto', () => {
    expect(formatValue(1, field)).toBe('1.0');
    expect(formatValue(null, field)).toBe('auto');
    expect(formatValue('spring', { kind: 'select' })).toBe('spring');
  });

  it('places a value on the range, clamped', () => {
    expect(percent(3, field)).toBe('100%');
    expect(percent(10, field)).toBe('100%');
    expect(percent('x', field)).toBeNull();
  });

  it('compares value maps by every key either has', () => {
    expect(sameValues({ a: 1 }, { a: 1 })).toBe(true);
    expect(sameValues({ a: 1 }, { a: 1, b: 2 })).toBe(false);
  });
});
