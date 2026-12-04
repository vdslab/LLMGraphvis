import { useCallback, useState } from 'react';
import { getNodeDetails } from '../services/api';
import { useChatStore } from '../stores/chatStore';
import { useNetworkStore } from '../stores/networkStore';

// The network a node belongs to. A chat loaded before its network existed has
// no id yet, so reload the chat once to learn it.
const resolveNetworkId = async (chatId) => {
  const known = useNetworkStore.getState().networkId;
  if (known || !chatId) return known;
  try {
    await useChatStore.getState().fetchChat(chatId);
  } catch (error) {
    console.error('Failed to recover the network id:', error);
  }
  return useNetworkStore.getState().networkId;
};

/**
 * The node open in the details panel, and the node attached to the next
 * chat message ("ask about this node").
 *
 * Handlers passed to the memoized graph are stable; only handleAskAboutNode
 * changes with the selection, and it goes to the details panel alone.
 */
export const useNodeSelection = (chatId) => {
  const networkId = useNetworkStore((state) => state.networkId);
  const [selectedNode, setSelectedNode] = useState(null);
  const [contextNode, setContextNode] = useState(null);

  // A selection belongs to one chat's network. Opening another chat, or a
  // network replacing the current one, clears it, so a `[Context: …]` for a
  // node from elsewhere is never sent. Learning the id of a network that had
  // none yet (resolveNetworkId) is the same network and keeps it.
  const [scope, setScope] = useState({ chatId, networkId });
  if (scope.chatId !== chatId || scope.networkId !== networkId) {
    const otherNetwork = scope.chatId !== chatId
      || (scope.networkId != null && scope.networkId !== networkId);
    setScope({ chatId, networkId });
    if (otherNetwork) {
      setSelectedNode(null);
      setContextNode(null);
    }
  }

  const handleNodeClick = useCallback(async (node) => {
    // Open the panel at once; details fill in when they arrive.
    setSelectedNode({ id: node.id, label: node.label });
    // Details land only on the node they were fetched for: the panel may have
    // been closed, or another node opened, while the request was in flight.
    const showDetails = (nodeId, details) => setSelectedNode(
      (prev) => (prev?.id === nodeId ? { ...prev, details } : prev),
    );

    const networkId = await resolveNetworkId(useChatStore.getState().chatId || chatId);
    if (!networkId) return;

    try {
      const { data } = await getNodeDetails(networkId, node.id);
      if (data) showDetails(node.id, data);
    } catch (error) {
      console.error('Failed to fetch node details:', error);
      showDetails(node.id, { description: 'Failed to load details.' });
    }
  }, [chatId]);

  const clearSelection = useCallback(() => setSelectedNode(null), []);
  const handleAskAboutNode = useCallback(() => setContextNode(selectedNode), [selectedNode]);
  const clearContextNode = useCallback(() => setContextNode(null), []);

  return {
    selectedNode,
    contextNode,
    handleNodeClick,
    clearSelection,
    handleAskAboutNode,
    clearContextNode,
  };
};
