import { useEffect, useRef, useState } from 'react';
import { getApiErrorMessage } from '../services/api';
import { useChatStore } from '../stores/chatStore';
import { useNetworkStore } from '../stores/networkStore';

/**
 * Keep a persisted interaction (an ask_user question or a tuning panel) in
 * step with the server.
 *
 * The copy in the message is only what was true when it was written. The
 * agent, another tab or a newer panel can change it, so it is re-read
 * whenever the conversation moves: a turn starts or ends, a message arrives,
 * or the active network changes. Until the first read succeeds the
 * interaction is not `verified` and must not accept input.
 *
 * @param {() => Promise<{data: object}>} fetchLatest - reads the server copy
 * @param {(data: object) => void} onLatest - receives each server copy
 * @param {string} key - identifies the interaction; a new key restarts
 */
export const useLiveInteraction = (fetchLatest, onLatest, key) => {
  const isLoading = useChatStore((state) => state.isLoading);
  const messageCount = useChatStore((state) => state.messages.length);
  const networkId = useNetworkStore((state) => state.networkId);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState('');

  // Read through refs: callers pass fresh closures every render, and those
  // must not refetch on their own.
  const fetchRef = useRef(fetchLatest);
  const onLatestRef = useRef(onLatest);
  useEffect(() => {
    fetchRef.current = fetchLatest;
    onLatestRef.current = onLatest;
  });

  useEffect(() => {
    let active = true;
    setVerified(false);
    fetchRef.current().then(({ data }) => {
      if (!active) return;
      onLatestRef.current(data);
      setVerified(true);
      setError('');
    }).catch((failure) => {
      if (active) setError(getApiErrorMessage(failure));
    });
    return () => { active = false; };
  }, [key, isLoading, messageCount, networkId]);

  return { verified, error, setError };
};
