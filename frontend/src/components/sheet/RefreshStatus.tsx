import { formatClock } from '../../lib/clock';

interface RefreshStatusProps {
  refreshing: boolean;
  failed: boolean;
  lastUpdated: Date | null;
}

/** Thin bar at the top edge of the page, over the content so it never moves anything: runs while
 *  the sheet reloads in the background, and stays red with a message once that fails. */
export function RefreshStatus({ refreshing, failed, lastUpdated }: RefreshStatusProps) {
  if (!refreshing && !failed) return null;
  return (
    <div className={`refresh-status${failed ? ' failed' : ''}${refreshing ? ' running' : ''}`} role="status">
      <div className="refresh-status-bar" />
      {failed && (
        <span className="refresh-status-text">
          Keine Verbindung{lastUpdated && `, Stand von ${formatClock(lastUpdated)}`}
        </span>
      )}
    </div>
  );
}
