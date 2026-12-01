import {
  getApiErrorMessage,
  getLlmProviders,
  getSampleNetworks,
} from '../../services/api';

/**
 * Server-side catalogs the UI offers but never hardcodes: the provider/model
 * options a chat can be pinned to, and the bundled sample networks.
 * Both are fetched once per session.
 */
export const createCatalogSlice = (set, get) => ({
  llmProviders: [],

  sampleNetworks: [],
  sampleNetworksStatus: 'idle',
  sampleNetworksError: null,

  fetchLlmProviders: async () => {
    if (get().llmProviders.length > 0) return get().llmProviders;
    const res = await getLlmProviders();
    set({ llmProviders: res.data });
    return res.data;
  },

  fetchSampleNetworks: async () => {
    if (get().sampleNetworksStatus === 'success') return get().sampleNetworks;

    set({ sampleNetworksStatus: 'loading', sampleNetworksError: null });
    try {
      const res = await getSampleNetworks();
      set({ sampleNetworks: res.data, sampleNetworksStatus: 'success' });
      return res.data;
    } catch (error) {
      set({
        sampleNetworksStatus: 'error',
        sampleNetworksError: getApiErrorMessage(error),
      });
      throw error;
    }
  },
});
