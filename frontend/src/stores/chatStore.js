import { create } from 'zustand';
import { createCatalogSlice } from './chat/catalogSlice';
import { createSendingSlice } from './chat/sendingSlice';
import { createSessionSlice } from './chat/sessionSlice';
import { createStreamingSlice } from './chat/streamingSlice';
import { createTurnSlice } from './chat/turnSlice';
import { createUsageSlice } from './chat/usageSlice';

export { EMPTY_USAGE_TOTALS } from './chat/usageSlice';

/**
 * One store for the open chat, composed of slices that each own one concern.
 * Slices call each other through get(), so the public API is the flat union:
 *
 * - session:   which chat is open, its settings, history and imports
 * - turn:      the lifecycle of one agent turn (beginTurn / endTurn)
 * - streaming: the transcript and the message being streamed into it
 * - sending:   user messages, their queue and held state
 * - usage:     stored and live token/cost usage
 * - catalog:   provider/model options and sample networks
 */
export const useChatStore = create((...args) => ({
  ...createSessionSlice(...args),
  ...createTurnSlice(...args),
  ...createStreamingSlice(...args),
  ...createSendingSlice(...args),
  ...createUsageSlice(...args),
  ...createCatalogSlice(...args),
}));
