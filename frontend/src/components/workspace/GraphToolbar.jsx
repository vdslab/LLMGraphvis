import { useState } from 'react';
import { Download, Menu, Tag } from 'lucide-react';
import { useChatStore } from '../../stores/chatStore';

const PILL = {
  padding: '6px 12px',
  fontSize: '0.8125rem',
  borderRadius: 'var(--md-sys-shape-full)',
  gap: '6px',
};

/**
 * The floating bar over the graph: open the chat list, toggle labels and
 * download the displayed network.
 */
const GraphToolbar = ({ chatId, hasNetwork, showChatListButton, onOpenChatList, showLabels, onToggleLabels }) => {
  const exportNetworkAsGraphML = useChatStore((state) => state.exportNetworkAsGraphML);
  const [isExporting, setIsExporting] = useState(false);

  const handleExport = async () => {
    setIsExporting(true);
    try {
      await exportNetworkAsGraphML(chatId);
    } catch (error) {
      // The api-error event has already shown the reason.
      console.error('GraphML export failed:', error);
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div
      style={{
        position: 'absolute',
        top: 14,
        left: 14,
        zIndex: 10,
        display: 'flex',
        alignItems: 'center',
        gap: '6px',
        padding: '4px 6px',
        backgroundColor: 'rgba(255, 255, 255, 0.92)',
        backdropFilter: 'blur(16px)',
        borderRadius: 'var(--md-sys-shape-full)',
        border: '1px solid var(--md-sys-color-outline-subtle)',
        boxShadow: 'var(--md-sys-elevation-2)',
      }}
    >
      {showChatListButton && (
        <button
          onClick={onOpenChatList}
          className="btn btn-ghost"
          style={{ ...PILL, color: 'var(--md-sys-color-on-surface)' }}
        >
          <Menu size={15} />
          <span>Chats</span>
        </button>
      )}

      {hasNetwork && (
        <button
          type="button"
          onClick={onToggleLabels}
          className={showLabels ? 'btn btn-secondary' : 'btn btn-ghost'}
          style={{
            ...PILL,
            backgroundColor: showLabels
              ? 'var(--md-sys-color-primary-container)'
              : 'transparent',
            color: showLabels
              ? 'var(--md-sys-color-on-primary-container)'
              : 'var(--md-sys-color-on-surface-variant)',
            border: 'none',
          }}
        >
          <Tag size={14} />
          <span>Labels</span>
        </button>
      )}

      {hasNetwork && (
        <button
          type="button"
          onClick={handleExport}
          disabled={isExporting}
          className="btn btn-ghost"
          title="Download the displayed network as GraphML"
          style={{ ...PILL, color: 'var(--md-sys-color-on-surface-variant)', border: 'none' }}
        >
          <Download size={14} />
          <span>{isExporting ? 'Exporting…' : 'Export'}</span>
        </button>
      )}
    </div>
  );
};

export default GraphToolbar;
