import { useEffect, useState } from 'react';
import { getLayoutPreview } from '../../services/api';

// One fetch per chat, network and layout: a card re-renders often while open.
const cache = new Map();

const load = (chatId, networkId, layout) => {
  const key = `${chatId}:${networkId}:${layout}`;
  if (!cache.has(key)) {
    cache.set(key, getLayoutPreview(chatId, layout).then(({ data }) => data).catch((error) => {
      cache.delete(key);
      throw error;
    }));
  }
  return cache.get(key);
};

const WIDTH = 120;
const HEIGHT = 84;
const PAD = 6;
// Positions arrive on [-1000, 1000], like the main canvas (ADR 0055).
const sx = (x) => PAD + ((x + 1000) / 2000) * (WIDTH - 2 * PAD);
const sy = (y) => PAD + ((y + 1000) / 2000) * (HEIGHT - 2 * PAD);

/**
 * A thumbnail of one layout on the chat's network, beside a layout choice.
 * A sketch only: large networks are cut down and iterations stop early.
 */
export default function LayoutPreview({ chatId, networkId, layout, label }) {
  const [state, setState] = useState({ data: null, failed: false });

  useEffect(() => {
    let live = true;
    load(chatId, networkId, layout)
      .then((data) => live && setState({ data, failed: false }))
      .catch(() => live && setState({ data: null, failed: true }));
    return () => { live = false; };
  }, [chatId, networkId, layout]);

  if (state.failed) return null;
  const { data } = state;
  const at = data ? Object.fromEntries(data.nodes.map(([id, x, y]) => [id, [sx(x), sy(y)]])) : {};
  const radius = data && data.nodes.length > 120 ? 1.2 : 2;
  // Hundreds of overlapping lines turn a thumbnail into a grey disc; fade
  // them as they multiply so the layout's shape stays readable (ADR 0062).
  const edgeOpacity = data ? Math.min(0.45, 0.45 * Math.sqrt(150 / Math.max(1, data.edges.length))) : 0;

  return (
    <svg className="layout-preview" width={WIDTH} height={HEIGHT} viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      role="img" aria-label={label ?? layout}>
      {!data && <rect className="layout-preview__loading" x="0" y="0" width={WIDTH} height={HEIGHT} rx="6" />}
      {data && (
        <>
          <g className="layout-preview__edges" style={{ '--edge-opacity': edgeOpacity.toFixed(2) }}>
            {data.edges.map(([a, b]) => at[a] && at[b] && (
              <line key={`${a}-${b}`} x1={at[a][0]} y1={at[a][1]} x2={at[b][0]} y2={at[b][1]} />
            ))}
          </g>
          <g className="layout-preview__nodes">
            {data.nodes.map(([id]) => <circle key={id} cx={at[id][0]} cy={at[id][1]} r={radius} />)}
          </g>
        </>
      )}
    </svg>
  );
}
