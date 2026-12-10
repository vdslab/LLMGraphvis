import { processMessage } from '../../services/api';
import { latestInteraction } from '../../utils/chatInteraction';

const newLocalId = () => `local-${Date.now()}-${Math.random().toString(36).slice(2)}`;

const updateMessage = (messages, localId, changes) => messages.map(
  (message) => (message.localId === localId ? { ...message, ...changes } : message),
);

/**
 * Sending user messages.
 *
 * A user message appears the instant the user hits send and carries a status
 * ('sending' | 'sent' | 'queued' | 'held' | 'failed'). Sending during a turn
 * is allowed: one turn at a time is a backend constraint (a turn reads the
 * history it is about to extend), not a reason to take the keyboard away.
 */
export const createSendingSlice = (set, get) => ({
  setMessageStatus: (localId, status) => set((state) => ({
    messages: updateMessage(state.messages, localId, { status }),
  })),

  /** Show the user's message immediately, then send it or queue it. */
  sendMessage: async (content, inputResponse = null) => {
    const localId = newLocalId();
    const busy = get().isLoading;

    set((state) => ({
      messages: [...state.messages, {
        id: localId,
        localId,
        renderKey: String(localId),
        role: 'user',
        content,
        inputResponse,
        created_at: new Date().toISOString(),
        status: busy ? 'queued' : 'sending',
      }],
    }));

    if (busy) return;
    return await get().dispatchMessage(localId);
  },

  /** Post a message that is already on screen and open a turn for it. */
  dispatchMessage: async (localId) => {
    const message = get().messages.find((m) => m.localId === localId);
    if (!message) return;

    const chatId = get().chatId;
    get().beginTurn();
    get().setMessageStatus(localId, 'sending');

    try {
      const response = message.inputResponse
        ? await processMessage(chatId, message.content, message.inputResponse)
        : await processMessage(chatId, message.content);
      // The user opened another chat meanwhile: its turn is not this one.
      if (get().chatId !== chatId) return true;
      if (response?.data?.status === 'already_accepted') {
        await get().fetchMessages();
        get().endTurn();
        return true;
      }
      // 202 Accepted; SSE carries the rest of the turn.
      get().setMessageStatus(localId, 'sent');
      return true;
    } catch (error) {
      if (get().chatId !== chatId) return false;
      const freeTextAnswer = message.inputResponse?.input_request_id
        && !message.inputResponse.input_values;
      if (freeTextAnswer && error?.response?.status === 409) {
        // The question closed before this reply reached it; the text still
        // stands as a message of its own.
        set((state) => ({
          messages: updateMessage(state.messages, localId, { inputResponse: null }),
          isLoading: false,
        }));
        return get().dispatchMessage(localId);
      }
      console.error('Failed to send message:', error);
      get().setMessageStatus(localId, 'failed');
      set({ isLoading: false, thinkingMessage: null, progressSteps: [] });
      return false;
    }
  },

  /**
   * Send the next queued message, unless the turn that just ended asked the
   * user something. A message queued before that question or panel arrived
   * was written without seeing it, so it is held until the user says whether
   * it is an answer or a new request (ADR 0039). Released messages go out.
   */
  dispatchQueued: () => {
    if (get().isLoading) return;
    if (!get().messages.some((message) => message.status === 'queued')) return;
    if (latestInteraction(get().messages)) {
      set((state) => ({
        messages: state.messages.map((message) =>
          message.status === 'queued' && !message.released
            ? { ...message, status: 'held' }
            : message
        ),
      }));
    }
    const next = get().messages.find((message) => message.status === 'queued');
    if (next) get().dispatchMessage(next.localId);
  },

  /**
   * Send a held message, as an answer to the open question or as a new
   * request. It moves to the end of the conversation, where it is sent.
   */
  releaseHeld: (localId, { asAnswer = false } = {}) => {
    const interaction = latestInteraction(get().messages);
    const inputResponse = asAnswer && interaction?.kind === 'choice'
      ? { input_request_id: interaction.data.id }
      : null;
    set((state) => {
      const message = state.messages.find((m) => m.localId === localId);
      if (!message) return {};
      return {
        messages: [
          ...state.messages.filter((m) => m.localId !== localId),
          { ...message, inputResponse, released: true, status: 'queued' },
        ],
      };
    });
    get().dispatchQueued();
  },

  discardHeld: (localId) => set((state) => ({
    messages: state.messages.filter((message) => message.localId !== localId),
  })),

  retryMessage: async (message) => {
    if (get().isLoading) {
      get().setMessageStatus(message.localId, 'queued');
      return;
    }
    await get().dispatchMessage(message.localId);
  },
});
