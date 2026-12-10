import { interactionForExecution, isUnsent } from './chatInteraction';

/**
 * The marks of the conversation rail (ADR 0057): what the user asked, what the
 * agent asked and was answered, and where the display changed.
 *
 * `versionOf` maps a reply's message id to the view version it recorded
 * (ADR 0028). A user message that answers a question is part of that
 * question's mark, not a request of its own.
 */
export const MARK_KINDS = ['request', 'question', 'view'];
export const MIN_MARKS = 3;

const keyOf = (message) => String(message.id ?? message.localId);

const questionOf = (message) => {
  for (const execution of message.tool_executions ?? []) {
    const interaction = interactionForExecution(execution);
    if (interaction?.kind === 'choice') return interaction.data;
  }
  return null;
};

export const railMarks = (messages, versionOf = new Map()) => {
  const marks = [];
  const sent = messages.filter((m) => !isUnsent(m));
  sent.forEach((message, i) => {
    const key = keyOf(message);
    if (message.role === 'user') {
      const previous = sent[i - 1];
      const answers = previous && previous.role !== 'user' && questionOf(previous);
      if (!answers) marks.push({ key, kind: 'request', text: message.content });
      return;
    }
    const question = questionOf(message);
    if (question) {
      const next = sent[i + 1];
      marks.push({
        key,
        kind: 'question',
        text: question.question,
        answer: next?.role === 'user' ? next.content : null,
      });
    }
    const version = message.id != null ? versionOf.get(message.id) : null;
    if (version) marks.push({ key, kind: 'view', text: '', version });
  });
  return marks;
};
