import { formatTokenCount, formatTotalCost } from '../../utils/usageFormat';

const DailyChart = ({ days, metric }) => {
  const max = Math.max(...days.map(metric.value), 0);
  if (days.length === 0 || max === 0) {
    return <p className="settings-description">No usage in this period.</p>;
  }
  return (
    <div className="daily-chart" role="img"
      aria-label={`${metric.label} per day; exact values are in the table below.`}>
      <div className="daily-chart__plot">
        {days.map((day) => {
          const value = metric.value(day);
          return (
            <div key={day.date} className="daily-chart__slot" tabIndex={0}>
              <div className="daily-chart__bar" style={{ height: `${Math.max((value / max) * 100, value ? 2 : 0)}%` }} />
              <div className="daily-chart__tip" role="tooltip">
                <strong>{day.date}</strong>
                <span>{formatTokenCount(day.input_tokens)} in · {formatTokenCount(day.output_tokens)} out</span>
                <span>{formatTotalCost(day)} · {day.task_count} tasks</span>
              </div>
            </div>
          );
        })}
      </div>
      <div className="daily-chart__axis">
        <span>{days[0].date}</span>
        <span>max {metric.format(max)}</span>
        <span>{days[days.length - 1].date}</span>
      </div>
    </div>
  );
};

export default DailyChart;
