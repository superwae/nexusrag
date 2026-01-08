/**
 * NexusRAG JavaScript Client SDK
 * 
 * A simple, dependency-free client for interacting with the NexusRAG API
 * Works in browsers and Node.js (18+)
 * 
 * Usage:
 *   const client = new NexusRAGClient('http://localhost:5000');
 *   await client.login('email@example.com', 'password');
 *   const result = await client.query('Your question here');
 */

class NexusRAGClient {
  /**
   * Create a new NexusRAG client
   * @param {string} baseURL - Base URL of the API (default: http://localhost:5000)
   */
  constructor(baseURL = 'http://localhost:5000') {
    this.baseURL = baseURL.replace(/\/$/, ''); // Remove trailing slash
    this.accessToken = null;
    this.refreshToken = null;
  }

  /**
   * Login and store authentication tokens
   * @param {string} email - User email
   * @param {string} password - User password
   * @returns {Promise<Object>} Login response with tokens
   */
  async login(email, password) {
    const response = await fetch(`${this.baseURL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Login failed' }));
      throw new Error(error.error || error.message || 'Login failed');
    }

    const data = await response.json();
    this.accessToken = data.access_token;
    this.refreshToken = data.refresh_token;
    return data;
  }

  /**
   * Get headers with authentication token
   * @returns {Object} Headers object
   */
  getHeaders() {
    const headers = {
      'Content-Type': 'application/json'
    };

    if (this.accessToken) {
      headers['Authorization'] = `Bearer ${this.accessToken}`;
    }

    return headers;
  }

  /**
   * Query the RAG system (non-streaming)
   * @param {string} question - The question to ask
   * @param {string|null} conversationId - Optional conversation ID for context
   * @returns {Promise<Object>} Query response with answer and sources
   */
  async query(question, conversationId = null) {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const body = { question };
    if (conversationId) {
      body.conversation_id = conversationId;
    }

    const response = await fetch(`${this.baseURL}/query`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify(body)
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Query failed' }));
      throw new Error(error.error || error.message || `Query failed: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Query the RAG system with streaming response (Server-Sent Events)
   * @param {string} question - The question to ask
   * @param {string|null} conversationId - Optional conversation ID for context
   * @param {Object} callbacks - Callback functions for stream events
   * @param {Function} callbacks.onSearching - Called when searching starts
   * @param {Function} callbacks.onSources - Called when sources are found
   * @param {Function} callbacks.onChunk - Called for each text chunk
   * @param {Function} callbacks.onComplete - Called when streaming completes
   * @param {Function} callbacks.onConversationCreated - Called when new conversation is created
   * @param {Function} callbacks.onError - Called on error
   * @returns {Promise<void>}
   */
  async queryStream(question, conversationId, callbacks = {}) {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const body = { question };
    if (conversationId) {
      body.conversation_id = conversationId;
    }

    const response = await fetch(`${this.baseURL}/query-stream`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify(body)
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Stream query failed' }));
      throw new Error(error.error || error.message || `Stream query failed: ${response.statusText}`);
    }

    // Check if response is SSE
    const contentType = response.headers.get('content-type');
    if (!contentType || !contentType.includes('text/event-stream')) {
      throw new Error('Expected Server-Sent Events stream but got: ' + contentType);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || ''; // Keep incomplete line in buffer

        for (const line of lines) {
          if (line.trim() === '' || line.startsWith(':')) {
            continue; // Skip empty lines and comments
          }

          if (line.startsWith('data: ')) {
            try {
              const event = JSON.parse(line.slice(6)); // Remove 'data: ' prefix
              this.handleStreamEvent(event, callbacks);
            } catch (parseError) {
              console.error('Failed to parse SSE data:', line, parseError);
              callbacks.onError?.(`Parse error: ${parseError.message}`);
            }
          }
        }
      }
    } finally {
      reader.releaseLock();
    }
  }

  /**
   * Handle streaming events
   * @private
   */
  handleStreamEvent(event, callbacks) {
    switch (event.status) {
      case 'searching':
        callbacks.onSearching?.(event.message);
        break;
      case 'sources':
        callbacks.onSources?.(event.sources);
        break;
      case 'generating':
        callbacks.onGenerating?.(event.message);
        break;
      case 'streaming':
        callbacks.onChunk?.(event.chunk);
        break;
      case 'complete':
        callbacks.onComplete?.(event.full_answer, event.isHtml, event.isTemplate, event.templateName);
        break;
      case 'conversation_created':
        callbacks.onConversationCreated?.(event.conversation_id);
        break;
      case 'conversation_reused':
        callbacks.onConversationReused?.(event.conversation_id);
        break;
      case 'error':
        callbacks.onError?.(event.error);
        break;
      default:
        console.warn('Unknown stream event:', event);
    }
  }

  /**
   * Upload files to the knowledge base
   * @param {File[]|FileList} files - Array of files to upload
   * @returns {Promise<Object>} Upload response with chunk counts
   */
  async uploadFiles(files) {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const formData = new FormData();
    const fileArray = Array.isArray(files) ? files : Array.from(files);
    
    fileArray.forEach(file => {
      formData.append('files', file);
    });

    const response = await fetch(`${this.baseURL}/upload`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${this.accessToken}`
        // Don't set Content-Type - browser will set it with boundary
      },
      body: formData
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Upload failed' }));
      throw new Error(error.error || error.message || `Upload failed: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Get all conversations for the current user
   * @returns {Promise<Array>} Array of conversations
   */
  async getConversations() {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const response = await fetch(`${this.baseURL}/conversations`, {
      headers: this.getHeaders()
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Failed to get conversations' }));
      throw new Error(error.error || error.message || `Failed to get conversations: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Get messages for a specific conversation
   * @param {string} conversationId - Conversation UUID
   * @returns {Promise<Array>} Array of messages
   */
  async getConversationMessages(conversationId) {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const response = await fetch(`${this.baseURL}/conversations/${conversationId}/messages`, {
      headers: this.getHeaders()
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Failed to get messages' }));
      throw new Error(error.error || error.message || `Failed to get messages: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Delete a conversation
   * @param {string} conversationId - Conversation UUID
   * @returns {Promise<Object>} Deletion response
   */
  async deleteConversation(conversationId) {
    if (!this.accessToken) {
      throw new Error('Not authenticated. Call login() first.');
    }

    const response = await fetch(`${this.baseURL}/conversations/${conversationId}`, {
      method: 'DELETE',
      headers: this.getHeaders()
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ error: 'Failed to delete conversation' }));
      throw new Error(error.error || error.message || `Failed to delete conversation: ${response.statusText}`);
    }

    return await response.json();
  }

  /**
   * Health check (no authentication required)
   * @returns {Promise<Object>} Health status
   */
  async healthCheck() {
    const response = await fetch(`${this.baseURL}/health`);
    return await response.json();
  }
}

// Export for different module systems
if (typeof module !== 'undefined' && module.exports) {
  module.exports = NexusRAGClient;
}
if (typeof window !== 'undefined') {
  window.NexusRAGClient = NexusRAGClient;
}

