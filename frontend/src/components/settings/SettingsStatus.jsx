/** The outcome of a settings action: `{ kind: 'success' | 'error' | null, message }`. */
const SettingsStatus = ({ status }) => (status.kind ? (
  <p className={`settings-status settings-status--${status.kind}`} role="status">{status.message}</p>
) : null);

export default SettingsStatus;
