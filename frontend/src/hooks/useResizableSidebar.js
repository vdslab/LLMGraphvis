import { useRef, useState } from 'react';

export const SIDEBAR_MIN = 280;
export const SIDEBAR_MAX = 800;
// The graph keeps at least this much width beside the chat panel.
const GRAPH_MIN = 240;
const KEY_STEP = 20;
const KEY_STEP_LARGE = 50;

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

/**
 * Width of the chat panel beside the graph, resizable by pointer drag on a
 * separator or by arrow / Home / End keys on it.
 */
export const useResizableSidebar = () => {
  const splitRef = useRef(null);
  const [width, setWidth] = useState(() => clamp(window.innerWidth / 3, SIDEBAR_MIN, 520));
  const [isResizing, setIsResizing] = useState(false);

  const maximum = () => clamp(
    (splitRef.current?.clientWidth ?? window.innerWidth) - GRAPH_MIN, SIDEBAR_MIN, SIDEBAR_MAX,
  );
  const setClampedWidth = (next) => setWidth(clamp(next, SIDEBAR_MIN, maximum()));
  const stopResizing = () => setIsResizing(false);

  const handlers = {
    onPointerDown: (event) => {
      event.currentTarget.setPointerCapture(event.pointerId);
      setIsResizing(true);
    },
    onPointerMove: (event) => {
      if (!isResizing) return;
      setClampedWidth(splitRef.current.getBoundingClientRect().right - event.clientX);
    },
    onPointerUp: stopResizing,
    onPointerCancel: stopResizing,
    onLostPointerCapture: stopResizing,
    onKeyDown: (event) => {
      const step = event.shiftKey ? KEY_STEP_LARGE : KEY_STEP;
      const widths = {
        ArrowLeft: width + step,
        ArrowRight: width - step,
        Home: SIDEBAR_MIN,
        End: maximum(),
      };
      if (Object.hasOwn(widths, event.key)) {
        event.preventDefault();
        setClampedWidth(widths[event.key]);
      }
    },
  };

  return { splitRef, width, isResizing, handlers };
};
