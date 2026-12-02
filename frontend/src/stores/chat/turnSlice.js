/**
 * Turn lifecycle.
 *
 * A turn is one POST that the backend answers 202 to, followed by SSE events
 * until a terminal one (message / message_complete / error). Everything that
 * is only true *during* a turn is set and cleared here, in one place, so a
 * mid-turn event like render_update can never half-end the turn.
 *
 * Only a terminal event, or a resync that finds the reply already stored,
 * may call endTurn() (ADR 0037).
 */
const IDLE_TURN = {
  thinkingMessage: null,
  progressSteps: [],
  runningTool: null,
  pendingToolExecutions: [],
};

export const createTurnSlice = (set, get) => ({
  isLoading: false,
  thinkingMessage: null,
  runningTool: null,
  // Backend pipeline steps for the turn in progress. Kept apart from
  // thinkingMessage on purpose: these are our labels, not model reasoning.
  progressSteps: [],
  // Bumped whenever a turn begins, ends or is abandoned, so async work that
  // awaited across one (a resync) can tell the turn it saw is gone.
  turnSeq: 0,

  beginTurn: () => set((state) => ({
    ...IDLE_TURN, isLoading: true, turnSeq: state.turnSeq + 1,
  })),

  endTurn: () => {
    set((state) => ({
      ...IDLE_TURN, isLoading: false, streamingMessageId: null, turnSeq: state.turnSeq + 1,
    }));
    // A message the user wrote while this turn was running goes out now.
    get().dispatchQueued();
  },

  // Drop the turn without finishing it: the chat it belonged to is no longer
  // open, so nothing it queued may go out and none of its events will arrive.
  abandonTurn: () => set((state) => ({
    ...IDLE_TURN, isLoading: false, streamingMessageId: null, turnSeq: state.turnSeq + 1,
  })),

  // A new running step implicitly finishes the previous one, so the backend
  // only has to name what it is starting.
  setProgress: ({ label, status }) => set((state) => {
    const steps = state.progressSteps.map((step) => ({ ...step, status: 'done' }));
    const existing = steps.findIndex((step) => step.label === label);
    if (existing !== -1) {
      steps[existing].status = status;
      return { progressSteps: steps, isLoading: true };
    }
    return { progressSteps: [...steps, { label, status }], isLoading: true };
  }),

  setThinkingMessage: (message) => set({ thinkingMessage: message }),
  appendThinkingMessage: (chunk) => set((state) => ({
    thinkingMessage: (state.thinkingMessage || '') + chunk,
  })),
  setRunningTool: (tool) => set({ runningTool: tool }),
  setIsLoading: (loading) => set({ isLoading: loading }),
});
