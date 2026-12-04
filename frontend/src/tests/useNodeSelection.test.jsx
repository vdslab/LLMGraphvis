import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useNodeSelection } from '../hooks/useNodeSelection';
import { useNetworkStore } from '../stores/networkStore';
import * as api from '../services/api';

vi.mock('../services/api');

const selectAndAsk = async (result) => {
  await act(() => result.current.handleNodeClick({ id: 'n1', label: 'Node 1' }));
  act(() => result.current.handleAskAboutNode());
  expect(result.current.selectedNode?.id).toBe('n1');
  expect(result.current.contextNode?.id).toBe('n1');
};

describe('useNodeSelection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.getNodeDetails.mockResolvedValue({ data: { degree: 3 } });
    act(() => useNetworkStore.getState().setNetworkId(10));
  });

  it('clears the selection and context node when the chat changes', async () => {
    const { result, rerender } = renderHook(({ chatId }) => useNodeSelection(chatId), {
      initialProps: { chatId: 1 },
    });
    await selectAndAsk(result);

    rerender({ chatId: 2 });

    expect(result.current.selectedNode).toBeNull();
    expect(result.current.contextNode).toBeNull();
  });

  it('clears the selection and context node when the network changes', async () => {
    const { result } = renderHook(() => useNodeSelection(1));
    await selectAndAsk(result);

    act(() => useNetworkStore.getState().setNetworkId(11));

    expect(result.current.selectedNode).toBeNull();
    expect(result.current.contextNode).toBeNull();
  });

  it('keeps the selection when the network id is first learned', async () => {
    act(() => useNetworkStore.getState().setNetworkId(null));
    const { result } = renderHook(() => useNodeSelection(1));
    act(() => { result.current.handleNodeClick({ id: 'n1', label: 'Node 1' }); });

    act(() => useNetworkStore.getState().setNetworkId(10));

    expect(result.current.selectedNode?.id).toBe('n1');
  });
});
