/**
 * The transcript and the assistant message being streamed into it.
 *
 * Every update returns new message objects: components memoize on them, so a
 * message changed in place would not re-render.
 */

// The message chunks are streamed into: the one this turn created, or, after a
// lost id, the last assistant message still marked as streaming.
const streamingIndex = (state) => {
  if (state.streamingMessageId != null) {
    const index = state.messages.findIndex((m) => m.id === state.streamingMessageId);
    if (index !== -1) return index;
  }
  return state.messages.findLastIndex((m) => m.isStreaming && m.role === 'assistant');
};

const replaceAt = (messages, index, message) => messages.map(
  (existing, i) => (i === index ? message : existing),
);

export const createStreamingSlice = (set, get) => ({
  messages: [],
  streamingMessageId: null,
  // Tool results that finished before the assistant message they belong to
  // existed; adopted by appendMessageChunk when it creates that message.
  pendingToolExecutions: [],

  /** A whole message (`message` SSE event). Terminal for its turn. */
  addMessage: (message) => {
    set((state) => {
      if (state.messages.some((m) => m.id === message.id)) return {};

      // The finished version of a message that was streaming replaces it.
      const index = message.role === 'assistant' ? streamingIndex(state) : -1;
      if (index !== -1) {
        return { messages: replaceAt(state.messages, index, { ...message, isStreaming: false }) };
      }
      return { messages: [...state.messages, message] };
    });
    // `message` is terminal for the turn that produced it (the upload
    // pipeline's only output, or an assistant reply delivered whole).
    get().endTurn();
  },

  appendMessageChunk: (content) => set((state) => {
    const index = streamingIndex(state);
    if (index !== -1) {
      const message = state.messages[index];
      return {
        messages: replaceAt(state.messages, index, { ...message, content: message.content + content }),
        thinkingMessage: null,
      };
    }

    // First chunk: create the message, adopting any tool results that
    // finished before there was a message to hold them.
    const id = Date.now();
    return {
      messages: [...state.messages, {
        role: 'assistant',
        content,
        id,
        created_at: new Date().toISOString(),
        isStreaming: true,
        tool_executions: state.pendingToolExecutions,
      }],
      thinkingMessage: null,
      streamingMessageId: id,
      pendingToolExecutions: [],
    };
  }),

  addToolExecutionToStreamingMessage: (toolData) => set((state) => {
    // A tool can finish before the assistant has emitted any text, so there
    // is no message to attach it to yet. Hold it: the transcript marker that
    // refers to it by index arrives moments later, and dropping it here left
    // that marker rendering as a tool stuck on "running" for the whole turn.
    if (!state.streamingMessageId) {
      return { pendingToolExecutions: [...state.pendingToolExecutions, toolData] };
    }

    const index = state.messages.findIndex((m) => m.id === state.streamingMessageId);
    if (index === -1) return {};
    const message = state.messages[index];
    return {
      messages: replaceAt(state.messages, index, {
        ...message,
        tool_executions: [...(message.tool_executions || []), toolData],
      }),
    };
  }),

  /** The stored reply (`message_complete` SSE event). Terminal for its turn. */
  finalizeStreamingMessage: (realId, content = null, toolExecutions = null) => {
    set((state) => {
      const index = streamingIndex(state);
      if (index !== -1) {
        const message = { ...state.messages[index], isStreaming: false };
        if (realId) message.id = realId;
        if (content) message.content = content;
        if (toolExecutions) message.tool_executions = toolExecutions;
        return { messages: replaceAt(state.messages, index, message) };
      }
      if (realId && content && !state.messages.some((m) => m.id === realId)) {
        // Nothing streamed (e.g. the model failed before its first chunk):
        // the stored reply arrives only here, so add it.
        return {
          messages: [...state.messages, {
            id: realId,
            role: 'assistant',
            content,
            created_at: new Date().toISOString(),
            tool_executions: toolExecutions || [],
          }],
        };
      }
      return {};
    });
    get().endTurn();
  },
});
