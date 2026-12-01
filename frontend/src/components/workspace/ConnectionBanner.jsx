import { AlertTriangle } from 'lucide-react';

/** The live stream to the backend is down (see useNetworkRealtime). */
const ConnectionBanner = ({ message }) => (
  <div
    role="status"
    style={{
      padding: '8px 16px',
      backgroundColor: 'var(--md-sys-color-error-container)',
      color: 'var(--md-sys-color-on-error-container)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: '8px',
      fontSize: '0.8125rem',
      fontWeight: 600,
      borderBottom: '1px solid rgba(186, 26, 26, 0.2)',
    }}
  >
    <AlertTriangle size={15} />
    <span>{message}</span>
  </div>
);

export default ConnectionBanner;
