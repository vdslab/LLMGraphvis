import clsx from 'clsx';

/**
 * A few fixed next steps under the latest reply (ADR 0056). Faint while the
 * user is typing, so they never compete with what the user is writing.
 */
const QuickActions = ({ actions, faded, onPick }) => {
  if (!actions.length) return null;
  return (
    <div className={clsx('quick-actions', faded && 'is-faded')} role="group" aria-label="Quick actions">
      {actions.map((action) => (
        <button key={action.id} type="button" className="quick-actions__chip"
          title={action.message} onClick={() => onPick(action)}>
          {action.label}
        </button>
      ))}
    </div>
  );
};

export default QuickActions;
