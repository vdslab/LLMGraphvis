/**
 * The transcript and the assistant message being streamed into it.
 *
 * Every update returns new message objects: components memoize on them, so a
 * message changed in place would not re-render.
 */

import { renderKeyOf } from '../../utils/messageKeys';

// The message chunks are streamed into: the one this turn created.
const streamingIndex = (state) => (state.streamingMessageId == null
  ? -1
  : state.messages.findIndex((m) => m.id === state.streamingMessageId));

// The message a finished reply replaces: the one streaming now, or the one an
// agent_error cut off, whose stored version arrives after the error.
const replyIndex = (state) => {
  const index = streamingIndex(state);
  if (index !== -1 || state.interruptedMessageId == null) return index;
  return state.messages.findIndex((m) => m.id === state.interruptedMessageId);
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
  // Set by endTurn (turnSlice) when a reply was still streaming.
  interruptedMessageId: null,

  /** A whole message (`message` SSE event). Terminal for its turn. */
  addMessage: (message) => {
    set((state) => {
      if (state.messages.some((m) => m.id === message.id)) return {};

      // The finished version of a message that was streaming replaces it.
      const index = message.role === 'assistant' ? replyIndex(state) : -1;
      if (index !== -1) {
        // Keep the streamed message's render key: a new key remounts it.
        const renderKey = renderKeyOf(state.messages[index]);
        return {
          messages: replaceAt(state.messages, index, { ...message, renderKey, isStreaming: false }),
          interruptedMessageId: null,
        };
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
        renderKey: String(id),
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
      const index = replyIndex(state);
      if (index !== -1) {
        const previous = state.messages[index];
        // The id becomes the stored one; the render key must not change with it.
        const message = { ...previous, renderKey: renderKeyOf(previous), isStreaming: false };
        if (realId) message.id = realId;
        if (content) message.content = content;
        if (toolExecutions) message.tool_executions = toolExecutions;
        return { messages: replaceAt(state.messages, index, message), interruptedMessageId: null };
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
