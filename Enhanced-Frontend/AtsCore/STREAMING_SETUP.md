# Streaming API Setup Guide

## ✅ Changes Made

### 1. **API Configuration** (`src/config/api.ts`)

- Added `/query-stream` endpoint

### 2. **API Service** (`src/services/api.ts`)

- Implemented `queryStream()` function with SSE handling
- Properly processes all streaming events: searching, sources, generating, streaming, complete

### 3. **Message Component** (`src/components/chat/message.tsx`)

- ✅ **Markdown Rendering**: Now properly renders markdown formatting
  - Headers (`###`, `##`, `#`)
  - Bold (`**text**`)
  - Lists (`-`, `1.`)
  - Code blocks (` ``` `)
  - And more!
- Added streaming status indicators with animated spinners
- Blinking cursor while text is streaming

### 4. **All Pages Updated**

- `src/app/page.tsx` - Main chat page
- `src/app/conversations/[id]/page.tsx` - Existing conversations
- `src/app/conversations/new/page.tsx` - New conversations

All pages now use the **streaming API** (`/query-stream`) instead of the old `/query` endpoint.

---

## 🔍 How to Verify It's Working

### Check Network Requests

1. Open your browser's Developer Tools (F12)
2. Go to the **Network** tab
3. Send a message in the chat
4. Look for a request to: **`POST http://127.0.0.1:5000/query-stream`**
   - ✅ Correct: `/query-stream` (streaming)
   - ❌ Wrong: `/query` (old non-streaming)

### Visual Indicators

When you send a message, you should see:

1. 🔵 **"Searching documents..."** with blue spinner
2. 🟢 **"Found sources, preparing answer..."** with green spinner
3. 🟦 **"Generating answer..."** with blue spinner
4. 📝 **Text streaming word-by-word** (like ChatGPT!)
5. 💾 **Sources displayed** below the message
6. ✨ **Markdown properly formatted** (headers, bold, lists, etc.)

---

## 🎨 Markdown Rendering

Your responses will now be beautifully formatted:

**Before** (raw markdown):

```
### Report Structure
1. **Title Page**
- Include the report title
```

**After** (rendered):

### Report Structure

1. **Title Page**

- Include the report title

---

## 🚀 Testing Steps

1. **Clear Browser Cache**

   ```
   Ctrl + Shift + R (Windows/Linux)
   Cmd + Shift + R (Mac)
   ```

2. **Start Backend Server**

   ```bash
   cd backend
   python app.py
   ```

   Ensure it's running on `http://127.0.0.1:5000`

3. **Start Frontend**

   ```bash
   npm run dev
   ```

4. **Test in Browser**
   - Go to `http://localhost:3000`
   - Send a test message like "how can i write a report"
   - Watch the Network tab to confirm `/query-stream` is being called
   - Observe the streaming animation and markdown formatting

---

## 🐛 Troubleshooting

### Issue: Still seeing `/query` endpoint

**Solution**: Hard refresh your browser:

- Windows/Linux: `Ctrl + Shift + R`
- Mac: `Cmd + Shift + R`
- Or clear browser cache completely

### Issue: Markdown not rendering

**Solution**: Ensure `react-markdown` is installed:

```bash
npm install react-markdown remark-gfm
```

### Issue: No streaming animation

**Possible causes**:

1. Backend not returning SSE format
2. Backend using wrong endpoint
3. Browser caching old code

**Check backend response**:

- Should have `Content-Type: text/event-stream`
- Should send data in SSE format: `data: {json}\n\n`

---

## 📊 API Response Format

Your backend should send events in this order:

```
data: {"status": "searching", "message": "Searching documents..."}

data: {"status": "sources", "sources": [{"file": "doc.pdf", "similarity": "0.85", "type": "pdf"}]}

data: {"status": "generating", "message": "Generating answer..."}

data: {"status": "streaming", "chunk": "Great"}
data: {"status": "streaming", "chunk": " question!"}
data: {"status": "streaming", "chunk": " Writing"}

data: {"status": "complete", "full_answer": "Great question! Writing a report..."}
```

---

## 📝 Summary

- ✅ Streaming API fully implemented
- ✅ Markdown rendering working
- ✅ All pages updated
- ✅ Real-time text streaming like ChatGPT
- ✅ Visual status indicators
- ✅ Source display

**Next Steps**: Clear your browser cache and test! You should now see beautiful, streaming responses with proper markdown formatting. 🎉
