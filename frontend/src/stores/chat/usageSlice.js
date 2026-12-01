import { getChatUsage } from '../../services/api';

export const EMPTY_USAGE_TOTALS = {
  input_tokens: 0,
  output_tokens: 0,
  cached_input_tokens: 0,
  cache_write_tokens: 0,
  reasoning_tokens: 0,
  estimated_cost_usd: 0,
  unpriced_count: 0,
  task_count: 0,
  request_count: 0,
};
const EMPTY_CHAT_USAGE = { chatId: null, totals: EMPTY_USAGE_TOTALS, entries: [] };
const EMPTY_TURN_USAGE = {
  input_tokens: 0,
  output_tokens: 0,
  cached_input_tokens: 0,
  cache_write_tokens: 0,
  reasoning_tokens: 0,
  estimated_cost_usd: 0,
  provider: null,
  model: null,
};

/**
 * Token/cost usage (ADR 0025). chatUsage is what the backend stored for this
 * chat, the only source of truth; currentTurnUsage is the live running total
 * of the turn in progress, shown on top of it until the turn is stored.
 */
export const createUsageSlice = (set, get) => ({
  chatUsage: EMPTY_CHAT_USAGE,
  currentTurnUsage: EMPTY_TURN_USAGE,

  // Load what the backend stored for this chat: every turn and chat title,
  // including turns that ended in an error. Replaces the live turn total.
  fetchChatUsage: async (chatId = null) => {
    const id = chatId || get().chatId;
    if (!id) return null;
    const res = await getChatUsage(id);
    if (get().chatId !== id) return null;
    set({
      chatUsage: { chatId: id, totals: res.data.totals, entries: res.data.entries },
      currentTurnUsage: EMPTY_TURN_USAGE,
    });
    return res.data;
  },

  // usage_update SSE events carry a RUNNING TOTAL for the in-progress turn (not
  // deltas), so this replaces currentTurnUsage wholesale each time.
  setCurrentTurnUsage: (data) => set({
    currentTurnUsage: { ...EMPTY_TURN_USAGE, ...data },
  }),

  // The turn (or a chat title) has been stored: reload the stored totals, which
  // now include it, instead of adding the live numbers client-side.
  refreshUsage: () => {
    get().fetchChatUsage().catch((error) => {
      console.warn('Failed to refresh chat usage:', error);
    });
  },

  resetUsage: () => set({
    chatUsage: EMPTY_CHAT_USAGE,
    currentTurnUsage: EMPTY_TURN_USAGE,
  }),
});
