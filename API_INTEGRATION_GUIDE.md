# NexusRAG API Integration Guide

This guide shows how to integrate the NexusRAG API into your JavaScript/TypeScript project.

## Overview

The NexusRAG system exposes a REST API that can be called from any JavaScript/TypeScript application. The API provides:
- **RAG Query** - Ask questions and get answers from your knowledge base
- **Streaming Query** - Real-time streaming responses (Server-Sent Events)
- **File Upload** - Upload documents to the knowledge base
- **Conversation Management** - Multi-turn conversations with context

## Base URL

```
http://localhost:5000  (default, change based on your deployment)
```

## Authentication

All endpoints (except `/health`) require JWT authentication.

### 1. Login to get access token

```javascript
const response = await fetch('http://localhost:5000/auth/login', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    email: 'your-email@example.com',
    password: 'your-password'
  })
});

const data = await response.json();
const accessToken = data.access_token;
const refreshToken = data.refresh_token;
```

### 2. Use token in requests

Include the token in the `Authorization` header:

```javascript
headers: {
  'Authorization': `Bearer ${accessToken}`,
  'Content-Type': 'application/json'
}
```

## API Endpoints

### 1. Query (Non-Streaming)

**Endpoint:** `POST /query`

**Request:**
```javascript
const response = await fetch('http://localhost:5000/query', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${accessToken}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    question: 'What are the required documents for issuing a professional license?',
    conversation_id: 'optional-conversation-uuid' // Optional, for multi-turn conversations
  })
});

const data = await response.json();
console.log(data.answer);      // The answer text
console.log(data.sources);     // Array of source documents
console.log(data.conversation_id); // Conversation ID (if new conversation was created)
```

**Response:**
```json
{
  "question": "What are the required documents?",
  "answer": "The required documents are...",
  "sources": [
    {
      "file": "document.pdf",
      "similarity": "0.856",
      "type": "pdf"
    }
  ],
  "conversation_id": "uuid-string",
  "rewritten_query": "optional rewritten query"
}
```

### 2. Query (Streaming - Server-Sent Events)

**Endpoint:** `POST /query-stream`

**Request:**
```javascript
const response = await fetch('http://localhost:5000/query-stream', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${accessToken}`,
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    question: 'What are the required documents?',
    conversation_id: 'optional-conversation-uuid'
  })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();
let buffer = '';

while (true) {
  const { done, value } = await reader.read();
  if (done) break;

  buffer += decoder.decode(value, { stream: true });
  const lines = buffer.split('\n');
  buffer = lines.pop() || '';

  for (const line of lines) {
    if (line.startsWith('data: ')) {
      const event = JSON.parse(line.slice(6));
      
      switch (event.status) {
        case 'searching':
          console.log('Searching documents...');
          break;
        case 'sources':
          console.log('Sources found:', event.sources);
          break;
        case 'streaming':
          // Append chunk to answer
          process.stdout.write(event.chunk);
          break;
        case 'complete':
          console.log('\nFull answer:', event.full_answer);
          break;
        case 'conversation_created':
          console.log('New conversation:', event.conversation_id);
          break;
        case 'error':
          console.error('Error:', event.error);
          break;
      }
    }
  }
}
```

### 3. Upload Files

**Endpoint:** `POST /upload`

**Request:**
```javascript
const formData = new FormData();
formData.append('files', file1);
formData.append('files', file2);

const response = await fetch('http://localhost:5000/upload', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${accessToken}`
    // Don't set Content-Type - browser will set it with boundary
  },
  body: formData
});

const data = await response.json();
console.log(data.total_chunks); // Number of chunks created
console.log(data.processed_files); // Array of processed files
```

### 4. Get Conversations

**Endpoint:** `GET /conversations`

**Request:**
```javascript
const response = await fetch('http://localhost:5000/conversations', {
  headers: {
    'Authorization': `Bearer ${accessToken}`
  }
});

const conversations = await response.json();
```

### 5. Get Conversation Messages

**Endpoint:** `GET /conversations/:id/messages`

**Request:**
```javascript
const conversationId = 'uuid-string';
const response = await fetch(`http://localhost:5000/conversations/${conversationId}/messages`, {
  headers: {
    'Authorization': `Bearer ${accessToken}`
  }
});

const messages = await response.json();
```

## Complete JavaScript SDK Example

Here's a complete, reusable SDK class:

```javascript
class NexusRAGClient {
  constructor(baseURL = 'http://localhost:5000') {
    this.baseURL = baseURL;
    this.accessToken = null;
    this.refreshToken = null;
  }

  // Login and store tokens
  async login(email, password) {
    const response = await fetch(`${this.baseURL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });

    if (!response.ok) {
      throw new Error('Login failed');
    }

    const data = await response.json();
    this.accessToken = data.access_token;
    this.refreshToken = data.refresh_token;
    return data;
  }

  // Get headers with auth
  getHeaders() {
    return {
      'Authorization': `Bearer ${this.accessToken}`,
      'Content-Type': 'application/json'
    };
  }

  // Query (non-streaming)
  async query(question, conversationId = null) {
    const response = await fetch(`${this.baseURL}/query`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({
        question,
        conversation_id: conversationId
      })
    });

    if (!response.ok) {
      throw new Error(`Query failed: ${response.statusText}`);
    }

    return await response.json();
  }

  // Query (streaming)
  async queryStream(question, conversationId, callbacks) {
    const response = await fetch(`${this.baseURL}/query-stream`, {
      method: 'POST',
      headers: this.getHeaders(),
      body: JSON.stringify({
        question,
        conversation_id: conversationId
      })
    });

    if (!response.ok) {
      throw new Error(`Stream query failed: ${response.statusText}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (line.trim() === '' || line.startsWith(':')) continue;

        if (line.startsWith('data: ')) {
          try {
            const event = JSON.parse(line.slice(6));
            this.handleStreamEvent(event, callbacks);
          } catch (e) {
            console.error('Parse error:', e);
          }
        }
      }
    }
  }

  handleStreamEvent(event, callbacks) {
    switch (event.status) {
      case 'searching':
        callbacks.onSearching?.(event.message);
        break;
      case 'sources':
        callbacks.onSources?.(event.sources);
        break;
      case 'streaming':
        callbacks.onChunk?.(event.chunk);
        break;
      case 'complete':
        callbacks.onComplete?.(event.full_answer);
        break;
      case 'conversation_created':
        callbacks.onConversationCreated?.(event.conversation_id);
        break;
      case 'error':
        callbacks.onError?.(event.error);
        break;
    }
  }

  // Upload files
  async uploadFiles(files) {
    const formData = new FormData();
    files.forEach(file => formData.append('files', file));

    const response = await fetch(`${this.baseURL}/upload`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${this.accessToken}`
      },
      body: formData
    });

    if (!response.ok) {
      throw new Error(`Upload failed: ${response.statusText}`);
    }

    return await response.json();
  }

  // Get conversations
  async getConversations() {
    const response = await fetch(`${this.baseURL}/conversations`, {
      headers: this.getHeaders()
    });

    if (!response.ok) {
      throw new Error(`Failed to get conversations: ${response.statusText}`);
    }

    return await response.json();
  }

  // Get conversation messages
  async getConversationMessages(conversationId) {
    const response = await fetch(`${this.baseURL}/conversations/${conversationId}/messages`, {
      headers: this.getHeaders()
    });

    if (!response.ok) {
      throw new Error(`Failed to get messages: ${response.statusText}`);
    }

    return await response.json();
  }
}

// Usage Example
async function example() {
  const client = new NexusRAGClient('http://localhost:5000');
  
  // Login
  await client.login('your-email@example.com', 'your-password');
  
  // Query
  const result = await client.query('What are the required documents?');
  console.log('Answer:', result.answer);
  
  // Streaming query
  await client.queryStream(
    'What are the fees?',
    null, // No conversation ID (creates new)
    {
      onSearching: (msg) => console.log('Status:', msg),
      onSources: (sources) => console.log('Sources:', sources),
      onChunk: (chunk) => process.stdout.write(chunk),
      onComplete: (answer) => console.log('\nComplete:', answer),
      onConversationCreated: (id) => console.log('Conversation ID:', id)
    }
  );
}

export default NexusRAGClient;
```

## TypeScript Types

If using TypeScript, here are the type definitions:

```typescript
interface QueryResponse {
  question: string;
  answer: string;
  sources: Source[];
  conversation_id?: string;
  rewritten_query?: string;
}

interface Source {
  file: string;
  similarity: string;
  type: string;
}

interface StreamingEvent {
  status: 'searching' | 'sources' | 'streaming' | 'complete' | 'conversation_created' | 'error';
  message?: string;
  sources?: Source[];
  chunk?: string;
  full_answer?: string;
  conversation_id?: string;
  error?: string;
}

interface StreamingCallbacks {
  onSearching?: (message: string) => void;
  onSources?: (sources: Source[]) => void;
  onChunk?: (chunk: string) => void;
  onComplete?: (fullAnswer: string) => void;
  onConversationCreated?: (conversationId: string) => void;
  onError?: (error: string) => void;
}
```

## React Example

```jsx
import React, { useState } from 'react';
import NexusRAGClient from './nexus-rag-client';

function ChatComponent() {
  const [client] = useState(() => new NexusRAGClient());
  const [answer, setAnswer] = useState('');
  const [loading, setLoading] = useState(false);
  const [conversationId, setConversationId] = useState(null);

  const handleQuery = async (question) => {
    setLoading(true);
    setAnswer('');

    try {
      await client.queryStream(question, conversationId, {
        onChunk: (chunk) => {
          setAnswer(prev => prev + chunk);
        },
        onComplete: (fullAnswer) => {
          setAnswer(fullAnswer);
          setLoading(false);
        },
        onConversationCreated: (id) => {
          setConversationId(id);
        },
        onError: (error) => {
          console.error('Error:', error);
          setLoading(false);
        }
      });
    } catch (error) {
      console.error('Query failed:', error);
      setLoading(false);
    }
  };

  return (
    <div>
      <input 
        type="text" 
        onKeyPress={(e) => {
          if (e.key === 'Enter') {
            handleQuery(e.target.value);
            e.target.value = '';
          }
        }}
      />
      {loading && <div>Loading...</div>}
      <div>{answer}</div>
    </div>
  );
}
```

## Node.js Example

```javascript
const NexusRAGClient = require('./nexus-rag-client');

async function main() {
  const client = new NexusRAGClient('http://localhost:5000');
  
  // Login
  await client.login('admin@example.com', 'password');
  
  // Query
  const result = await client.query('What is the process?');
  console.log(result.answer);
}

main();
```

## Error Handling

All endpoints return standard HTTP status codes:
- `200` - Success
- `400` - Bad Request (missing/invalid parameters)
- `401` - Unauthorized (invalid/missing token)
- `403` - Forbidden (insufficient permissions)
- `429` - Too Many Requests (rate limit exceeded)
- `500` - Internal Server Error

```javascript
try {
  const result = await client.query('question');
} catch (error) {
  if (error.message.includes('401')) {
    // Token expired, re-login
    await client.login(email, password);
  } else {
    console.error('Query error:', error);
  }
}
```

## Rate Limits

Default rate limits:
- **50 requests per minute** per user
- **500 requests per hour** per user

Rate limit headers are included in responses:
```
X-RateLimit-Limit: 50
X-RateLimit-Remaining: 49
X-RateLimit-Reset: 1234567890
```

## CORS Configuration

If calling from a browser, ensure CORS is enabled on the backend. The Flask app should include:

```python
from flask_cors import CORS
CORS(app, origins=["http://localhost:3000", "https://yourdomain.com"])
```

## Environment Variables

Set these in your project:

```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:5000
# or
REACT_APP_API_BASE_URL=http://localhost:5000
```

## Next Steps

1. **Install dependencies** (if using the SDK):
   ```bash
   npm install  # No external dependencies needed, uses native fetch
   ```

2. **Copy the SDK** to your project:
   ```bash
   cp nexus-rag-client.js your-project/src/
   ```

3. **Initialize and use**:
   ```javascript
   import NexusRAGClient from './nexus-rag-client';
   const client = new NexusRAGClient('http://your-api-url');
   ```

## Support

For issues or questions:
- Check the API logs: `CoreKnowledgeBase/query_logs.txt`
- Verify authentication tokens are valid
- Ensure the backend is running on the correct port
- Check CORS settings if calling from browser

