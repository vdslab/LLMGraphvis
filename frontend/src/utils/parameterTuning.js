// Pure helpers for the parameter tuning panel (ADR 0016). The server owns the
// ranges and steps; these only display values and keep input on that grid.

const decimals = (step) => {
  const text = String(step ?? '');
  return text.includes('.') ? text.split('.')[1].length : 0;
};

/** A value as the panel shows it: `auto` for unset, step precision for numbers. */
export const formatValue = (value, field) => {
  if (value === null || value === undefined) return 'auto';
  if (typeof value !== 'number' || field?.kind === 'select') return String(value);
  return field?.step ? value.toFixed(decimals(field.step)) : String(value);
};

/** Snap to the field's step grid so float noise never fails server validation. */
export const snap = (raw, field) => {
  const value = Number(raw);
  if (raw === '' || Number.isNaN(value)) return raw;
  if (!field.step) return value;
  const base = field.minimum ?? 0;
  const snapped = Math.round((value - base) / field.step) * field.step + base;
  return Number(snapped.toFixed(decimals(field.step)));
};

/** Where a value sits on the field's range, as a CSS percentage, or null. */
export const percent = (value, field) => {
  if (typeof value !== 'number' || field.minimum == null || field.maximum == null) return null;
  const ratio = (value - field.minimum) / (field.maximum - field.minimum);
  return `${Math.min(100, Math.max(0, ratio * 100))}%`;
};

/** Whether two value maps hold the same value for every key either has. */
export const sameValues = (a = {}, b = {}) =>
  Object.keys({ ...a, ...b }).every((key) => a[key] === b[key]);
