/**
 * LynxAI Chatbot Widget
 * Embeddable chatbot widget for external websites
 *
 * Usage:
 * <script src="https://YOUR_SERVER/static/widget/lynxai-widget.js"
 *         data-api-url="https://YOUR_SERVER:5000"
 *         data-position="bottom-right"
 *         data-primary-color="#0ea5e9"
 *         data-title="LynxAI Assistant">
 * </script>
 */

(function() {
  'use strict';

  // Get configuration from script tag
  const scriptTag = document.currentScript;
  const config = {
    apiUrl: scriptTag?.getAttribute('data-api-url') || 'http://localhost:5000',
    position: scriptTag?.getAttribute('data-position') || 'bottom-right',
    primaryColor: scriptTag?.getAttribute('data-primary-color') || '#0ea5e9',
    title: scriptTag?.getAttribute('data-title') || 'LynxAI Assistant',
    placeholder: scriptTag?.getAttribute('data-placeholder') || 'Ask me anything...',
    welcomeMessage: scriptTag?.getAttribute('data-welcome-message') || 'Hello! How can I help you today?'
  };

  // CSS Styles
  const styles = `
    #lynxai-widget-container {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
      position: fixed;
      z-index: 999999;
      ${config.position.includes('bottom') ? 'bottom: 20px;' : 'top: 20px;'}
      ${config.position.includes('right') ? 'right: 20px;' : 'left: 20px;'}
    }

    #lynxai-widget-button {
      width: 60px;
      height: 60px;
      border-radius: 50%;
      background: ${config.primaryColor};
      border: none;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.15);
      transition: transform 0.3s ease, box-shadow 0.3s ease;
    }

    #lynxai-widget-button:hover {
      transform: scale(1.1);
      box-shadow: 0 6px 25px rgba(0, 0, 0, 0.2);
    }

    #lynxai-widget-button svg {
      width: 28px;
      height: 28px;
      fill: white;
    }

    #lynxai-chat-window {
      display: none;
      position: absolute;
      ${config.position.includes('bottom') ? 'bottom: 70px;' : 'top: 70px;'}
      ${config.position.includes('right') ? 'right: 0;' : 'left: 0;'}
      width: 380px;
      height: 520px;
      background: white;
      border-radius: 16px;
      box-shadow: 0 10px 40px rgba(0, 0, 0, 0.15);
      overflow: hidden;
      flex-direction: column;
    }

    #lynxai-chat-window.open {
      display: flex;
      animation: lynxai-slide-up 0.3s ease;
    }

    @keyframes lynxai-slide-up {
      from {
        opacity: 0;
        transform: translateY(20px);
      }
      to {
        opacity: 1;
        transform: translateY(0);
      }
    }

    #lynxai-chat-header {
      background: ${config.primaryColor};
      color: white;
      padding: 16px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    #lynxai-chat-header h3 {
      margin: 0;
      font-size: 16px;
      font-weight: 600;
    }

    #lynxai-close-btn {
      background: none;
      border: none;
      color: white;
      cursor: pointer;
      padding: 4px;
      display: flex;
      align-items: center;
      justify-content: center;
      opacity: 0.8;
      transition: opacity 0.2s;
    }

    #lynxai-close-btn:hover {
      opacity: 1;
    }

    #lynxai-messages {
      flex: 1;
      overflow-y: auto;
      padding: 16px;
      background: #f8fafc;
    }

    .lynxai-message {
      margin-bottom: 12px;
      display: flex;
      flex-direction: column;
    }

    .lynxai-message.user {
      align-items: flex-end;
    }

    .lynxai-message.assistant {
      align-items: flex-start;
    }

    .lynxai-message-bubble {
      max-width: 85%;
      padding: 12px 16px;
      border-radius: 16px;
      font-size: 14px;
      line-height: 1.5;
      word-wrap: break-word;
    }

    .lynxai-message.user .lynxai-message-bubble {
      background: ${config.primaryColor};
      color: white;
      border-bottom-right-radius: 4px;
    }

    .lynxai-message.assistant .lynxai-message-bubble {
      background: white;
      color: #1e293b;
      border-bottom-left-radius: 4px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
    }

    .lynxai-typing-indicator {
      display: flex;
      gap: 4px;
      padding: 12px 16px;
    }

    .lynxai-typing-indicator span {
      width: 8px;
      height: 8px;
      background: #94a3b8;
      border-radius: 50%;
      animation: lynxai-bounce 1.4s infinite ease-in-out both;
    }

    .lynxai-typing-indicator span:nth-child(1) { animation-delay: -0.32s; }
    .lynxai-typing-indicator span:nth-child(2) { animation-delay: -0.16s; }
    .lynxai-typing-indicator span:nth-child(3) { animation-delay: 0; }

    @keyframes lynxai-bounce {
      0%, 80%, 100% { transform: scale(0); }
      40% { transform: scale(1); }
    }

    #lynxai-input-area {
      padding: 12px 16px;
      background: white;
      border-top: 1px solid #e2e8f0;
      display: flex;
      gap: 8px;
    }

    #lynxai-input {
      flex: 1;
      padding: 10px 14px;
      border: 1px solid #e2e8f0;
      border-radius: 24px;
      font-size: 14px;
      outline: none;
      transition: border-color 0.2s;
    }

    #lynxai-input:focus {
      border-color: ${config.primaryColor};
    }

    #lynxai-send-btn {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: ${config.primaryColor};
      border: none;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: opacity 0.2s;
    }

    #lynxai-send-btn:hover {
      opacity: 0.9;
    }

    #lynxai-send-btn:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    #lynxai-send-btn svg {
      width: 18px;
      height: 18px;
      fill: white;
    }

    .lynxai-sources {
      margin-top: 8px;
      padding-top: 8px;
      border-top: 1px solid #e2e8f0;
      font-size: 12px;
      color: #64748b;
    }

    .lynxai-sources-title {
      font-weight: 600;
      margin-bottom: 4px;
    }

    .lynxai-source-item {
      padding: 2px 0;
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .lynxai-source-item::before {
      content: "•";
      color: ${config.primaryColor};
    }

    @media (max-width: 440px) {
      #lynxai-chat-window {
        width: calc(100vw - 40px);
        height: 70vh;
        ${config.position.includes('right') ? 'right: -10px;' : 'left: -10px;'}
      }
    }
  `;

  // Inject styles
  const styleSheet = document.createElement('style');
  styleSheet.textContent = styles;
  document.head.appendChild(styleSheet);

  // Create widget HTML
  const widgetHTML = `
    <div id="lynxai-widget-container">
      <button id="lynxai-widget-button" aria-label="Open chat">
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm0 14H6l-2 2V4h16v12z"/>
        </svg>
      </button>
      <div id="lynxai-chat-window">
        <div id="lynxai-chat-header">
          <h3>${config.title}</h3>
          <button id="lynxai-close-btn" aria-label="Close chat">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="18" y1="6" x2="6" y2="18"></line>
              <line x1="6" y1="6" x2="18" y2="18"></line>
            </svg>
          </button>
        </div>
        <div id="lynxai-messages"></div>
        <div id="lynxai-input-area">
          <input type="text" id="lynxai-input" placeholder="${config.placeholder}" />
          <button id="lynxai-send-btn" aria-label="Send message">
            <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
              <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
            </svg>
          </button>
        </div>
      </div>
    </div>
  `;

  // Wait for DOM to be ready
  function init() {
    // Insert widget into page
    const container = document.createElement('div');
    container.innerHTML = widgetHTML;
    document.body.appendChild(container.firstElementChild);

    // Get elements
    const widgetButton = document.getElementById('lynxai-widget-button');
    const chatWindow = document.getElementById('lynxai-chat-window');
    const closeBtn = document.getElementById('lynxai-close-btn');
    const messagesContainer = document.getElementById('lynxai-messages');
    const input = document.getElementById('lynxai-input');
    const sendBtn = document.getElementById('lynxai-send-btn');

    let isLoading = false;

    // Add welcome message
    addMessage('assistant', config.welcomeMessage);

    // Toggle chat window
    widgetButton.addEventListener('click', () => {
      chatWindow.classList.toggle('open');
      if (chatWindow.classList.contains('open')) {
        input.focus();
      }
    });

    closeBtn.addEventListener('click', () => {
      chatWindow.classList.remove('open');
    });

    // Send message
    async function sendMessage() {
      const message = input.value.trim();
      if (!message || isLoading) return;

      // Add user message
      addMessage('user', message);
      input.value = '';
      isLoading = true;
      sendBtn.disabled = true;

      // Show typing indicator
      const typingIndicator = showTypingIndicator();

      try {
        // Send query to public widget endpoint (no auth required)
        const response = await fetch(`${config.apiUrl}/widget/query`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question: message
          })
        });

        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(errorData.error || 'Failed to get response');
        }

        const data = await response.json();

        // Remove typing indicator
        typingIndicator.remove();

        // Add assistant response with sources
        addMessage('assistant', data.answer, data.sources);

      } catch (error) {
        console.error('LynxAI Widget Error:', error);
        typingIndicator.remove();
        addMessage('assistant', error.message || 'Sorry, I encountered an error. Please try again.');
      } finally {
        isLoading = false;
        sendBtn.disabled = false;
      }
    }

    // Add message to chat
    function addMessage(role, content, sources = null) {
      const messageDiv = document.createElement('div');
      messageDiv.className = `lynxai-message ${role}`;

      let sourcesHTML = '';
      if (sources && sources.length > 0) {
        const topSources = sources.slice(0, 3);
        sourcesHTML = `
          <div class="lynxai-sources">
            <div class="lynxai-sources-title">Sources:</div>
            ${topSources.map(s => `<div class="lynxai-source-item">${s.file || s.source || s.file_name || 'Document'}</div>`).join('')}
          </div>
        `;
      }

      messageDiv.innerHTML = `
        <div class="lynxai-message-bubble">
          ${escapeHtml(content)}
          ${sourcesHTML}
        </div>
      `;

      messagesContainer.appendChild(messageDiv);
      messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    // Show typing indicator
    function showTypingIndicator() {
      const indicator = document.createElement('div');
      indicator.className = 'lynxai-message assistant';
      indicator.innerHTML = `
        <div class="lynxai-message-bubble">
          <div class="lynxai-typing-indicator">
            <span></span><span></span><span></span>
          </div>
        </div>
      `;
      messagesContainer.appendChild(indicator);
      messagesContainer.scrollTop = messagesContainer.scrollHeight;
      return indicator;
    }

    // Escape HTML
    function escapeHtml(text) {
      const div = document.createElement('div');
      div.textContent = text;
      return div.innerHTML;
    }

    // Event listeners
    sendBtn.addEventListener('click', sendMessage);
    input.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') {
        sendMessage();
      }
    });
  }

  // Initialize when DOM is ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
