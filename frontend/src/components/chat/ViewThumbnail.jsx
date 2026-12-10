const WIDTH = 160;
const HEIGHT = 112;
const PAD = 6;
// Drawn positions are on [-1000, 1000], like the main canvas (ADR 0028).
const sx = (x) => PAD + ((x + 1000) / 2000) * (WIDTH - 2 * PAD);
const sy = (y) => PAD + ((y + 1000) / 2000) * (HEIGHT - 2 * PAD);

/**
 * How a recorded display looked: its largest nodes in their colours, the
 * links between them, and dimmed nodes faint. For looking only.
 */
export default function ViewThumbnail({ thumbnail, label }) {
  if (!thumbnail) {
    return <div className="view-thumbnail view-thumbnail--loading" style={{ width: WIDTH, height: HEIGHT }} />;
  }
  const { nodes, edges } = thumbnail;
  const radius = nodes.length > 120 ? 1.4 : 2.4;
  return (
    <svg className="view-thumbnail" width={WIDTH} height={HEIGHT} viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      role="img" aria-label={label}>
      <g className="view-thumbnail__edges">
        {edges.map(([a, b], i) => (
          <line key={i} x1={sx(nodes[a][0])} y1={sy(nodes[a][1])} x2={sx(nodes[b][0])} y2={sy(nodes[b][1])} />
        ))}
      </g>
      <g>
        {nodes.map(([x, y, color, dimmed], i) => (
          <circle key={i} cx={sx(x)} cy={sy(y)} r={radius} fill={color} opacity={dimmed ? 0.25 : 1} />
        ))}
      </g>
    </svg>
  );
}
