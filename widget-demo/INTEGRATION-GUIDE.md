# LynxAI Chatbot Widget - Integration Guide

## Quick Start

Add this single script tag before `</body>` on any webpage:

```html
<script
    src="http://YOUR_SERVER:5000/widget/lynxai-widget.js"
    data-api-url="http://YOUR_SERVER:5000"
    data-title="AI Assistant"
    data-primary-color="#0ea5e9"
    data-welcome-message="Hello! How can I help you?">
</script>
```

## How It Works

```
┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
│   Client's      │         │    LynxAI       │         │    Qdrant       │
│   Website       │ ──────► │    Backend      │ ──────► │    (Vectors)    │
│   (Widget)      │         │    (Flask)      │         │                 │
└─────────────────┘         └─────────────────┘         └─────────────────┘
        │                           │                           │
        │  1. Load widget.js        │                           │
        │  2. User asks question    │  3. Search vectors        │
        │  4. Display answer   ◄────│  5. Generate response     │
```

1. **Widget loads** - The script creates a floating chat button
2. **User clicks** - Opens the chat window
3. **User asks question** - Sends to `/query` endpoint on your backend
4. **Backend processes** - Uses RAG to find relevant documents
5. **Response displayed** - Answer shown with source references

## Configuration Options

| Attribute | Description | Default |
|-----------|-------------|---------|
| `data-api-url` | Backend server URL (required) | http://localhost:5000 |
| `data-position` | Widget position | bottom-right |
| `data-primary-color` | Theme color (hex) | #0ea5e9 |
| `data-title` | Chat header title | LynxAI Assistant |
| `data-placeholder` | Input placeholder | Ask me anything... |
| `data-welcome-message` | Initial greeting | Hello! How can I help you today? |

### Position Options
- `bottom-right` (default)
- `bottom-left`
- `top-right`
- `top-left`

## Testing Locally

1. Make sure your backend is running:
   ```
   cd CoreKnowledgeBase
   python scripts/app_modular.py
   ```

2. Open `widget-demo/index.html` in a browser

3. Click the chat button and ask a question

## Production Deployment

For client websites, replace `localhost` with your server IP/domain:

```html
<script
    src="http://192.168.0.169:5000/widget/lynxai-widget.js"
    data-api-url="http://192.168.0.169:5000"
    data-title="Customer Support"
    data-primary-color="#6366f1"
    data-welcome-message="مرحباً! كيف يمكنني مساعدتك؟">
</script>
```

## Styling Tips

The widget uses CSS isolation, so it won't conflict with your website styles. However, you can customize:

- **Primary color**: Changes button, header, and user message bubbles
- **Position**: Place in any corner of the screen
- **Messages**: Customize welcome and placeholder text

## Requirements

- Backend must be running and accessible
- CORS is already configured in the backend
- No additional dependencies needed on client website

## Arabic/RTL Support

The widget works with Arabic text. Example:

```html
<script
    src="http://YOUR_SERVER:5000/widget/lynxai-widget.js"
    data-api-url="http://YOUR_SERVER:5000"
    data-title="المساعد الذكي"
    data-placeholder="اكتب سؤالك هنا..."
    data-welcome-message="مرحباً! كيف يمكنني مساعدتك اليوم؟">
</script>
```

## Troubleshooting

**Widget not appearing?**
- Check browser console for errors
- Verify backend URL is correct and accessible
- Ensure CORS is enabled on backend

**Messages not sending?**
- Check backend is running on specified port
- Verify network connectivity to backend
- Check browser console for API errors

**Slow responses?**
- Large document databases take longer to search
- Check backend server resources
