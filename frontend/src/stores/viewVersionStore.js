import { create } from 'zustand';
import { getViewVersionThumbnail, listViewVersions, restoreViewVersion } from '../services/api';
import { useNetworkStore } from './networkStore';

/**
 * The displays this chat showed, numbered (ADR 0028). Shared by the restore
 * button on a reply and the conversation rail (ADR 0057).
 */
export const useViewVersionStore = create((set, get) => ({
  chatId: null,
  versions: [],
  thumbnails: {},
  restoring: null,
  error: '',

  load: async (chatId) => {
    if (!chatId) return;
    if (get().chatId !== chatId) set({ chatId, versions: [], thumbnails: {}, error: '' });
    try {
      const { data } = await listViewVersions(chatId);
      if (get().chatId === chatId) set({ versions: data });
    } catch {
      // The rail and buttons simply do not appear; the chat still works.
    }
  },

  thumbnail: async (number) => {
    const { chatId, thumbnails } = get();
    if (thumbnails[number] !== undefined) return thumbnails[number];
    set({ thumbnails: { ...get().thumbnails, [number]: null } });
    try {
      const { data } = await getViewVersionThumbnail(chatId, number);
      set({ thumbnails: { ...get().thumbnails, [number]: data } });
      return data;
    } catch {
      const rest = { ...get().thumbnails };
      delete rest[number];
      set({ thumbnails: rest });
      return null;
    }
  },

  restore: async (number) => {
    const { chatId } = get();
    set({ restoring: number, error: '' });
    try {
      const { data } = await restoreViewVersion(chatId, number);
      if (data.visualization) useNetworkStore.getState().setNetworkData(data.visualization);
      await get().load(chatId);
    } catch (failure) {
      set({ error: failure?.response?.data?.detail ?? 'Restore failed' });
    } finally {
      set({ restoring: null });
    }
  },
}));

/** The latest version each reply produced, by message id. */
export const versionsByMessage = (versions) => {
  const map = new Map();
  for (const version of versions) {
    if (version.message_id != null) map.set(version.message_id, version);
  }
  return map;
};
