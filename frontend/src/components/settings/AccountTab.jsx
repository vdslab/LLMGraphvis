import { useState } from 'react';
import { useAuthStore } from '../../stores/authStore';
import { useSettingsStore } from '../../stores/settingsStore';
import { getApiErrorMessage } from '../../services/api';
import SettingsStatus from './SettingsStatus';

const MIN_PASSWORD_LENGTH = 8;

const AccountTab = () => {
  const user = useAuthStore((state) => state.user);
  const changePassword = useSettingsStore((state) => state.changePassword);
  const [form, setForm] = useState({ current: '', next: '', confirm: '' });
  const [status, setStatus] = useState({ kind: null, message: '' });
  const [saving, setSaving] = useState(false);

  const update = (field) => (event) => setForm({ ...form, [field]: event.target.value });

  const mismatch = form.confirm && form.next !== form.confirm;
  const tooShort = form.next && form.next.length < MIN_PASSWORD_LENGTH;
  const canSubmit = form.current && form.next && form.confirm && !mismatch && !tooShort && !saving;

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSaving(true);
    setStatus({ kind: null, message: '' });
    try {
      await changePassword(form.current, form.next);
      setForm({ current: '', next: '', confirm: '' });
      setStatus({
        kind: 'success',
        message: 'Password changed. Other devices have been signed out.',
      });
    } catch (error) {
      setStatus({ kind: 'error', message: getApiErrorMessage(error) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="settings-section" aria-labelledby="settings-password">
      <div className="settings-field-row">
        <span className="settings-label">Username</span>
        <span>{user?.username}</span>
      </div>

      <h3 id="settings-password" className="settings-section__title">Change password</h3>
      <form className="settings-form" onSubmit={handleSubmit}>
        <label className="settings-field">
          <span className="settings-label">Current password</span>
          <input className="input" type="password" autoComplete="current-password"
            value={form.current} onChange={update('current')} />
        </label>
        <label className="settings-field">
          <span className="settings-label">New password</span>
          <input className="input" type="password" autoComplete="new-password"
            value={form.next} onChange={update('next')} aria-invalid={Boolean(tooShort)} />
          <span className={`settings-hint${tooShort ? ' settings-hint--error' : ''}`}>
            At least {MIN_PASSWORD_LENGTH} characters.
          </span>
        </label>
        <label className="settings-field">
          <span className="settings-label">Confirm new password</span>
          <input className="input" type="password" autoComplete="new-password"
            value={form.confirm} onChange={update('confirm')} aria-invalid={Boolean(mismatch)} />
          {mismatch && <span className="settings-hint settings-hint--error">Passwords do not match.</span>}
        </label>
        <SettingsStatus status={status} />
        <div>
          <button className="btn btn-primary" type="submit" disabled={!canSubmit}>
            {saving ? 'Changing…' : 'Change password'}
          </button>
        </div>
      </form>
    </section>
  );
};

export default AccountTab;
