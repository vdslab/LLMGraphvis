import { useEffect, useState } from 'react';
import { getToolDescriptions } from '../services/api';

// The summaries change only when the backend is redeployed, so the whole page
// shares one request. A failed request is forgotten so a later mount retries;
// until then a tool call shows its bare name.
let cache = null;
let pending = null;

const load = () => {
  if (!pending) {
    pending = getToolDescriptions()
      .then((res) => {
        cache = Object.fromEntries((res.data || []).map((tool) => [tool.name, tool.summary]));
        return cache;
      })
      .catch(() => {
        pending = null;
        return null;
      });
  }
  return pending;
};

/** Map of tool name → one-paragraph summary of its description; empty until loaded. */
const useToolDescriptions = () => {
  const [descriptions, setDescriptions] = useState(cache || {});

  useEffect(() => {
    if (cache) return undefined;
    let active = true;
    load().then((loaded) => {
      if (active && loaded) setDescriptions(loaded);
    });
    return () => { active = false; };
  }, []);

  return descriptions;
};

export const resetToolDescriptionsForTest = () => {
  cache = null;
  pending = null;
};

export default useToolDescriptions;
