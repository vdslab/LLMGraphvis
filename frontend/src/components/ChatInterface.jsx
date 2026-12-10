import { useRef, useState, useEffect, useCallback, useMemo } from 'react';
import { useShallow } from 'zustand/react/shallow';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { useChatStore } from '../stores/chatStore';
import { useNetworkStore } from '../stores/networkStore';
import { useNetworkImport } from '../hooks/useNetworkImport';
import UsageBadge from './UsageBadge';
import ModelSelector from './ModelSelector';
import ChatMessage from './chat/ChatMessage';
import TurnStatus from './chat/TurnStatus';
import Composer from './chat/Composer';
import QuickActions from './chat/QuickActions';
import { quickActionsFor } from '../utils/quickActions';
import { useViewVersionStore, versionsByMessage } from '../stores/viewVersionStore';
import ConversationRail from './chat/ConversationRail';
import { MIN_MARKS, railMarks } from '../utils/railMarks';
import { interactionKey, isUnsent, latestInteraction, looksJapanese } from '../utils/chatInteraction';
import './chat/chat.css';

// How far from the bottom still counts as "following the conversation".
const AT_BOTTOM_PX = 60;
const SHOW_JUMP_PX = 140;
// How long a newly offered UI is held in view while the list settles.
const HOLD_INTERACTION_MS = 1200;
const USER_SCROLL_EVENTS = ['wheel', 'touchstart', 'keydown', 'pointerdown'];

const ChatInterface = ({ contextNode, onMessageSent, onCancelContext }) => {
  const {
    messages,
    sendMessage,
    retryMessage,
    releaseHeld,
    discardHeld,
    isLoading,
    thinkingMessage,
    progressSteps,
    runningTool,
    chatId,
  } = useChatStore(useShallow((state) => ({
    messages: state.messages,
    sendMessage: state.sendMessage,
    retryMessage: state.retryMessage,
    releaseHeld: state.releaseHeld,
    discardHeld: state.discardHeld,
    isLoading: state.isLoading,
    thinkingMessage: state.thinkingMessage,
    progressSteps: state.progressSteps,
    runningTool: state.runningTool,
    chatId: state.chatId,
  })));
  const nodes = useNetworkStore((state) => state.nodes);
  // Replacing the network from the composer's attach button.
  const { fileInputRef, handleFileUpload } = useNetworkImport(chatId, isLoading);

  const [input, setInput] = useState('');
  const { versions, loadVersions } = useViewVersionStore(useShallow((state) => ({
    versions: state.versions,
    loadVersions: state.load,
  })));
  const storedReplies = messages.filter((m) => m.id && !isUnsent(m)).length;
  // A finished turn may have recorded a version (ADR 0028).
  useEffect(() => {
    if (chatId && !isLoading) loadVersions(chatId);
  }, [chatId, isLoading, storedReplies, loadVersions]);
  const versionOf = useMemo(() => versionsByMessage(versions), [versions]);
  const currentVersion = versions.at(-1)?.number;
  const marks = useMemo(() => railMarks(messages, versionOf), [messages, versionOf]);
  const hasRail = marks.length >= MIN_MARKS;
  const scrollRef = useRef(null);
  const isAtBottomRef = useRef(true);
  const [showJump, setShowJump] = useState(false);
  // 'above' / 'below' while the active UI is out of sight, otherwise null.
  const [interactionOffscreen, setInteractionOffscreen] = useState(null);
  const seenInteraction = useRef(null);
  // Whether the last render had no messages, i.e. the chat is just opening.
  const wasEmpty = useRef(true);
  const interaction = latestInteraction(messages);
  const currentInteractionKey = interactionKey(interaction);
  const japaneseInteraction = looksJapanese(interaction?.data.question);
  // Typing while a question is on screen answers it (ADR 0039); a message
  // written during the turn was not, and is held instead.
  const answering = interaction?.kind === 'choice' && !isLoading;
  const jumpToInteractionLabel = interaction?.kind === 'choice'
    ? (japaneseInteraction ? '質問へ' : 'To the question')
    : (japaneseInteraction ? '調整パネルへ' : 'To the adjustment');

  // Whether the UI the reply is waiting on is out of sight, above or below.
  const checkInteractionVisible = useCallback(() => {
    const el = scrollRef.current;
    const target = el?.querySelector('[data-active-interaction]');
    if (!el || !target) {
      setInteractionOffscreen(null);
      return;
    }
    const view = el.getBoundingClientRect();
    const box = target.getBoundingClientRect();
    if (box.bottom < view.top + 24) setInteractionOffscreen('above');
    else if (box.top > view.bottom - 24) setInteractionOffscreen('below');
    else setInteractionOffscreen(null);
  }, []);

  // Where the UI's top sits 12px below the top of the list, or the bottom
  // if the list ends sooner: a tall panel scrolled to the bottom would hide
  // the question it starts with.
  const interactionTop = () => {
    const el = scrollRef.current;
    const target = el?.querySelector('[data-active-interaction]');
    if (!el || !target) return null;
    const offset = target.getBoundingClientRect().top - el.getBoundingClientRect().top;
    return Math.min(el.scrollTop + offset - 12, el.scrollHeight - el.clientHeight);
  };

  const scrollToInteraction = useCallback((behavior = 'smooth') => {
    const el = scrollRef.current;
    const top = interactionTop();
    if (top === null) return;
    isAtBottomRef.current = top >= el.scrollHeight - el.clientHeight - AT_BOTTOM_PX;
    el.scrollTo({ top, behavior });
  }, []);

  // The list keeps changing height for a moment after a UI arrives (folded
  // blocks, formulas, a panel loading its state), which moves the target.
  // Hold it in place briefly, unless the user takes over the scroll.
  const holdInteractionInView = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return () => {};
    let frame = 0;
    const until = performance.now() + HOLD_INTERACTION_MS;
    const release = () => {
      cancelAnimationFrame(frame);
      USER_SCROLL_EVENTS.forEach((type) => el.removeEventListener(type, release));
    };
    const step = () => {
      const top = interactionTop();
      if (top !== null && Math.abs(el.scrollTop - top) > 1) scrollToInteraction('instant');
      if (performance.now() < until) frame = requestAnimationFrame(step);
      else release();
    };
    USER_SCROLL_EVENTS.forEach((type) => el.addEventListener(type, release, { passive: true }));
    step();
    return release;
  }, [scrollToInteraction]);

  const scrollToBottom = useCallback((behavior = 'smooth') => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    isAtBottomRef.current = distance < AT_BOTTOM_PX;
    setShowJump(distance > SHOW_JUMP_PX);
    checkInteractionVisible();
  };

  // Follow new content only while the user is already at the bottom — reading
  // back through a long turn should not be interrupted by the agent's output.
  // Their own message is the exception; sending it is a request to see it.
  useEffect(() => {
    const last = messages[messages.length - 1];
    if (isAtBottomRef.current || last?.role === 'user') scrollToBottom();
  }, [messages, thinkingMessage, progressSteps, runningTool, isLoading, scrollToBottom]);

  // A newly offered UI is shown where it was offered, in the conversation
  // (ADR 0061). Someone following along is taken to it; someone reading
  // back is offered a button instead. Runs after the follow effect above.
  useEffect(() => {
    // A chat that has just opened has no reading position to keep, and the
    // follow effect's smooth scroll may already have reported one.
    const opening = wasEmpty.current;
    wasEmpty.current = messages.length === 0;
    if (currentInteractionKey && currentInteractionKey !== seenInteraction.current) {
      seenInteraction.current = currentInteractionKey;
      if (opening || isAtBottomRef.current) holdInteractionInView();
    } else if (!currentInteractionKey) {
      seenInteraction.current = null;
    }
    checkInteractionVisible();
  }, [currentInteractionKey, messages, holdInteractionInView, checkInteractionVisible]);

  const handleSend = async (event) => {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;

    const content = contextNode
      ? `${trimmed}\n\n[Context: User selected node ID: '${contextNode.id}', Label: '${contextNode.label}']`
      : trimmed;

    // Clear the box first: the message is already on screen by the time the
    // request is in flight, and a composer that empties on Enter is the whole
    // point of not blocking on the turn.
    setInput('');
    onMessageSent?.();
    sendMessage(content, answering ? { input_request_id: interaction.data.id } : null);
  };

  const queuedCount = messages.filter((m) => m.status === 'queued').length;
  const quickActions = isLoading ? [] : quickActionsFor(messages);
  const pickQuickAction = (action) => {
    onMessageSent?.();
    sendMessage(action.message);
  };

  return (
    <div className="chat">
      <div className="chat__header">
        <h3 className="chat__title">Chat</h3>
        <div className="chat__header-actions">
          <ModelSelector />
          <UsageBadge />
        </div>
      </div>

      <input
        type="file"
        ref={fileInputRef}
        style={{ display: 'none' }}
        onChange={handleFileUpload}
        accept=".graphml,.xml"
      />

      <div className="chat__body">
        <div className={hasRail ? 'chat__scroll chat__scroll--with-rail' : 'chat__scroll'}
          ref={scrollRef} onScroll={handleScroll}>
          {messages.length === 0 && !isLoading && (
            <div className="chat__empty">
              {nodes.length > 0
                ? 'Ask about this network — its communities, its central nodes, or how it should be drawn.'
                : 'Upload a GraphML file or choose a sample network to get started.'}
            </div>
          )}

          {messages.map((message) => (
            <ChatMessage key={message.id} message={message} onRetry={retryMessage}
              railKey={String(message.id ?? message.localId)}
              onRelease={(held, options) => releaseHeld(held.localId, options)}
              onDiscard={(held) => discardHeld(held.localId)}
              canAnswer={interaction?.kind === 'choice'}
              activeInteractionKey={currentInteractionKey}
              viewVersion={(() => {
                const version = versionOf.get(message.id);
                return version && version.number !== currentVersion ? version : null;
              })()} />
          ))}

          <TurnStatus
            isLoading={isLoading}
            progressSteps={progressSteps}
            runningTool={runningTool}
            thinkingMessage={thinkingMessage}
          />
        </div>

        <ConversationRail marks={marks} scrollRef={scrollRef} japanese={looksJapanese(messages.find((m) => m.role === 'user')?.content)} />

        {interaction && interactionOffscreen ? (
          <button
            type="button"
            className="chat__jump chat__jump--interaction"
            onClick={() => scrollToInteraction()}
          >
            {interactionOffscreen === 'above'
              ? <ArrowUp size={14} aria-hidden />
              : <ArrowDown size={14} aria-hidden />}
            {jumpToInteractionLabel}
          </button>
        ) : showJump && (
          <button
            type="button"
            className="chat__jump"
            onClick={() => scrollToBottom()}
            title="Jump to latest"
          >
            <ArrowDown size={14} aria-hidden />
          </button>
        )}
      </div>

      <QuickActions actions={quickActions} faded={Boolean(input.trim())} onPick={pickQuickAction} />
      <Composer
        value={input}
        onChange={setInput}
        onSubmit={handleSend}
        onAttach={nodes.length > 0 ? () => fileInputRef.current?.click() : null}
        contextNode={contextNode}
        onCancelContext={onCancelContext}
        queuedCount={queuedCount}
        busy={isLoading}
        answering={answering}
        japanese={looksJapanese(interaction?.data.question)}
      />
    </div>
  );
};

export default ChatInterface;
