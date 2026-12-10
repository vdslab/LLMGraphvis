import { useRef, useState, useEffect, useCallback, useMemo } from 'react';
import { useShallow } from 'zustand/react/shallow';
import { ArrowDown } from 'lucide-react';
import { useChatStore } from '../stores/chatStore';
import { useNetworkStore } from '../stores/networkStore';
import { useNetworkImport } from '../hooks/useNetworkImport';
import UsageBadge from './UsageBadge';
import ModelSelector from './ModelSelector';
import ChatMessage from './chat/ChatMessage';
import TurnStatus from './chat/TurnStatus';
import Composer from './chat/Composer';
import InputRequest from './chat/InputRequest';
import ParameterTuning from './chat/ParameterTuning';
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
  const [activeView, setActiveView] = useState('conversation');
  const seenInteraction = useRef(null);
  const interaction = latestInteraction(messages);
  const currentInteractionKey = interactionKey(interaction);
  const japaneseInteraction = looksJapanese(interaction?.data.question);
  // Typing while a question is on screen answers it (ADR 0039); a message
  // written during the turn was not, and is held instead.
  const answering = interaction?.kind === 'choice' && !isLoading;
  const interactionLabel = interaction?.kind === 'choice'
    ? (japaneseInteraction ? '選択' : 'Choice')
    : (japaneseInteraction ? '調整' : 'Adjust');

  useEffect(() => {
    if (currentInteractionKey && currentInteractionKey !== seenInteraction.current) {
      seenInteraction.current = currentInteractionKey;
      setActiveView('interaction');
    } else if (!currentInteractionKey) {
      seenInteraction.current = null;
      setActiveView('conversation');
    }
  }, [currentInteractionKey]);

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
  };

  // Follow new content only while the user is already at the bottom — reading
  // back through a long turn should not be interrupted by the agent's output.
  // Their own message is the exception; sending it is a request to see it.
  useEffect(() => {
    const last = messages[messages.length - 1];
    if (isAtBottomRef.current || last?.role === 'user') scrollToBottom();
  }, [messages, thinkingMessage, progressSteps, runningTool, isLoading, scrollToBottom]);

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
    setActiveView('conversation');
    onMessageSent?.();
    sendMessage(content, answering ? { input_request_id: interaction.data.id } : null);
  };

  const queuedCount = messages.filter((m) => m.status === 'queued').length;
  const quickActions = isLoading ? [] : quickActionsFor(messages);
  const pickQuickAction = (action) => {
    setActiveView('conversation');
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

      {interaction && (
        <div className="chat__tabs" role="tablist" aria-label="Chat panel view">
          <button type="button" role="tab" id="chat-conversation-tab"
            aria-controls="chat-conversation-panel" aria-selected={activeView === 'conversation'}
            onClick={() => setActiveView('conversation')}>
            {japaneseInteraction ? '会話' : 'Chat'}
          </button>
          <button type="button" role="tab" id="chat-interaction-tab"
            aria-controls="chat-interaction-panel" aria-selected={activeView === 'interaction'}
            onClick={() => setActiveView('interaction')}>
            {interactionLabel}
          </button>
        </div>
      )}

      <input
        type="file"
        ref={fileInputRef}
        style={{ display: 'none' }}
        onChange={handleFileUpload}
        accept=".graphml,.xml"
      />

      <div className="chat__body">
        <div className={hasRail ? 'chat__scroll chat__scroll--with-rail' : 'chat__scroll'}
          id="chat-conversation-panel"
          role={interaction ? 'tabpanel' : undefined}
          aria-labelledby={interaction ? 'chat-conversation-tab' : undefined}
          ref={scrollRef} onScroll={handleScroll}
          style={{ display: activeView === 'conversation' ? undefined : 'none' }}>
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
              detachedInteractionKey={currentInteractionKey}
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

        {interaction && activeView === 'interaction' && (
          <div className="chat__interaction-scroll" id="chat-interaction-panel"
            role="tabpanel" aria-labelledby="chat-interaction-tab"
            aria-label={interactionLabel}>
            {interaction.kind === 'choice'
              ? <InputRequest request={interaction.data} />
              : <ParameterTuning tuning={interaction.data} />}
            <button type="button" className="chat__back-to-conversation"
              onClick={() => setActiveView('conversation')}>
              {japaneseInteraction ? 'チャットで答える' : 'Reply in chat instead'}
            </button>
          </div>
        )}

        {activeView === 'conversation' && (
          <ConversationRail marks={marks} scrollRef={scrollRef} japanese={looksJapanese(messages.find((m) => m.role === 'user')?.content)} />
        )}

        {showJump && activeView === 'conversation' && (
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

      {activeView === 'conversation' && (
        <QuickActions actions={quickActions} faded={Boolean(input.trim())} onPick={pickQuickAction} />
      )}
      {activeView === 'conversation' && <Composer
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
      />}
    </div>
  );
};

export default ChatInterface;
