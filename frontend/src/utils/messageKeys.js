/**
 * Stable render keys for the transcript.
 *
 * A message changes id during its life: a streamed reply starts with a
 * temporary id and gets the stored one when it finishes; a user message has a
 * local id until the history is reloaded. Keying the list on `id` remounted the
 * whole message at those moments, which collapsed what the user had opened and
 * changed the list's height under the scroll position (it jumped up, then slid
 * back down). `renderKey` is set once and carried across those swaps.
 */

export const renderKeyOf = (message) => String(
  message.renderKey ?? message.id ?? message.localId,
);

/**
 * Give stored messages the render keys of the messages already on screen.
 *
 * A message is matched by id first (a reply that finished over the stream
 * already holds its stored id). A user message, whose stored id was never
 * seen here, is matched to the earliest unmatched one with the same text.
 */
export const carryRenderKeys = (previous, stored) => {
  if (!previous?.length) return stored;
  const byId = new Map(previous.filter((m) => m.id != null).map((m) => [m.id, m]));
  const used = new Set();
  const userCandidates = previous.filter((m) => m.role === 'user');

  return stored.map((message) => {
    let match = byId.get(message.id);
    if (match && used.has(match)) match = null;
    if (!match && message.role === 'user') {
      match = userCandidates.find((m) => !used.has(m) && m.content === message.content);
    }
    if (!match) return message;
    used.add(match);
    return { ...message, renderKey: renderKeyOf(match) };
  });
};
