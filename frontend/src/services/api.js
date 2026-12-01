import axios from 'axios';
// import { useAuthStore } from '../stores/authStore';

const api = axios.create({
  baseURL: '/api', // Proxy handles the rest
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true, // Important for HttpOnly cookies
  timeout: 60000, // 60 seconds timeout
});

// Retry configuration
const RETRY_COUNT = 3;
const RETRY_DELAY = 1000; // 1 second

export const getApiErrorMessage = (error) => {
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => item?.msg).filter(Boolean);
    if (messages.length > 0) return messages.join(', ');
  }
  if (detail && typeof detail.message === 'string') return detail.message;
  return error.message || 'Unknown error occurred';
};

// A `responseType: 'blob'` request gets its JSON error body as a Blob too,
// which would hide FastAPI's `detail` from getApiErrorMessage.
export const readBlobErrorBody = async (data) => {
  if (!(data instanceof Blob)) return data;
  try {
    return JSON.parse(await data.text());
  } catch {
    return data;
  }
};

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const config = error.config;

    // If config does not exist or the retry option is not set, reject
    if (!config || !config.retry) {
        // Set default retry count if not present
        if (config && !config.retryCount) {
            config.retryCount = 0;
        }
    }

    // Check if we should retry
    // Retry on network errors or 5xx server errors
    // Don't retry if we've reached max retries
    if (
      config &&
      config.retryCount < RETRY_COUNT &&
      (error.code === 'ECONNABORTED' || 
       error.message === 'Network Error' || 
       (error.response && error.response.status >= 500))
    ) {
      config.retryCount += 1;
      
      // Exponential backoff
      const backoff = new Promise((resolve) => {
        setTimeout(() => {
          resolve();
        }, RETRY_DELAY * Math.pow(2, config.retryCount - 1));
      });

      await backoff;
      return api(config);
    }

    if (error.response && error.response.status === 401) {
      // Auth endpoints handle their own 401s (wrong credentials, checkAuth for
      // logged-out visitors). Redirecting here would reload the page and wipe
      // the error message the form is about to show.
      if (error.config.url && error.config.url.includes('/auth/')) {
        return Promise.reject(error);
      }

      // Redirect to login or clear auth state
      // We can't use hooks here directly, but we can access the store
      // useAuthStore.getState().logout(); // Avoid circular dependency
      window.location.href = '/login';
    }
    // Dispatch global error event for UI notification
    if (error.response) {
      error.response.data = await readBlobErrorBody(error.response.data);
    }
    const errorMessage = getApiErrorMessage(error);
    window.dispatchEvent(new CustomEvent('api-error', { 
        detail: { 
            message: errorMessage,
            status: error.response?.status,
            url: error.config?.url
        } 
    }));

    return Promise.reject(error);
  }
);

// Get all chats
export const getChats = () => api.get('/chat');

// Get specific chat
export const getChat = (chatId) => api.get(`/chat/${chatId}`);

// Get chat messages
export const getChatMessages = (chatId) => api.get(`/chat/${chatId}/messages`);

// Export network
export const exportNetwork = (chatId) =>
  api.get(`/chat/${chatId}/export`, { responseType: 'blob' });

// Get node details
export const getNodeDetails = (networkId, nodeId) => 
  api.get(`/networks/${networkId}/nodes/${nodeId}`);

// Create chat
export const createChat = (name, provider, model) =>
  api.post('/chat', { name, provider, model });

// Update chat (e.g. rename, or pin its LLM provider/model)
export const updateChat = (chatId, data) => api.patch(`/chat/${chatId}`, data);

// List available LLM providers/models a chat can be pinned to
export const getLlmProviders = () => api.get('/chat/providers');

// List and load the bundled sample networks
export const getSampleNetworks = () => api.get('/chat/samples');

export const loadSampleNetwork = (chatId, sampleId) =>
  api.post(`/chat/${chatId}/samples/${sampleId}`);

// Persisted interactions: an ask_user question and a parameter tuning panel
export const getInputRequest = (chatId, requestId) =>
  api.get(`/chat/${chatId}/inputs/${requestId}`);

export const getParameterTuning = (chatId, tuningId) =>
  api.get(`/chat/${chatId}/tunings/${tuningId}`);

export const applyParameterTuning = (chatId, tuningId, values) =>
  api.post(`/chat/${chatId}/tunings/${tuningId}/apply`, { values });

// Token usage and estimated cost of every LLM task in a chat
export const getChatUsage = (chatId) => api.get(`/chat/${chatId}/usage`);

// Current user's settings, usage report and password
export const getUserSettings = () => api.get('/users/me/settings');

export const updateUserSettings = (data) => api.patch('/users/me/settings', data);

export const getUserUsage = ({ days, allTime, tz } = {}) =>
  api.get('/users/me/usage', {
    params: { days, all_time: allTime || undefined, tz },
  });

export const changePassword = (currentPassword, newPassword) =>
  api.post('/auth/change-password', {
    current_password: currentPassword,
    new_password: newPassword,
  });

// Process message
export const processMessage = (chatId, content, inputResponse = {}) =>
  api.post(`/chat/${chatId}/process`, {
    message: { content },
    ...inputResponse,
  });

export const uploadGraphML = async (chatId, file) => {
  const formData = new FormData();
  formData.append('file', file);

  return api.post(`/chat/${chatId}/upload`, formData, {
    headers: {
      'Content-Type': undefined
    }
  });
};

export default api;
