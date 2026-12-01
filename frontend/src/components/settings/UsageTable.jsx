import { formatTotalCost } from '../../utils/usageFormat';

const UsageTable = ({ caption, rows, nameOf }) => (
  <div className="usage-table-wrap">
  <table className="usage-table">
    <caption>{caption}</caption>
    <thead>
      <tr><th>Name</th><th>Input</th><th>Cached</th><th>Output</th><th>Reasoning</th><th>Requests</th><th>Est. cost</th></tr>
    </thead>
    <tbody>
      {rows.map((row) => (
        <tr key={nameOf(row).key}>
          <td>{nameOf(row).node}</td>
          <td>{row.input_tokens.toLocaleString()}</td>
          <td>{row.cached_input_tokens.toLocaleString()}</td>
          <td>{row.output_tokens.toLocaleString()}</td>
          <td>{row.reasoning_tokens.toLocaleString()}</td>
          <td>{row.request_count.toLocaleString()}</td>
          <td>{formatTotalCost(row)}</td>
        </tr>
      ))}
    </tbody>
  </table>
  </div>
);

export default UsageTable;
