# FinBase Frontend – Customer Support Web App

Modern React + TypeScript + Tailwind CSS landing page for **FinBase** featuring a floating AI customer-support assistant connected to the FastAPI RAG backend.

**Live Frontend:** https://finbase-customer-support-frontend-rk3h.onrender.com  
**Connected Backend:** https://financial-customer-support-rag-langgraph.onrender.com

> See also: [Root README](../README.md) · [Backend README](../backend/README.md)

---

## 1. Frontend Overview

The frontend presents a clean FinTech landing page with a fixed bottom-right floating chat assistant. Users can start conversations, ask follow-up questions, browse Markdown-formatted answers with tables, inspect validated source citations, and manage local chat history.

## 2. Technology Stack

- **React 19** (`react@^19.0.0`, `react-dom@^19.0.0`)
- **Vite 6** (`vite@^6.0.7`, `@vitejs/plugin-react@^4.3.4`)
- **TypeScript 5.7** (`strict: true`, no `any`, no `@ts-ignore`)
- **Tailwind CSS 4** (`tailwindcss@^4.0.0`, `@tailwindcss/vite@^4.0.0`)
- **Axios** (`axios@^1.7.9`)
- **React Markdown + `remark-gfm`** (`react-markdown@^9.0.1`, `remark-gfm@^4.0.0`)
- **Lucide React** (`lucide-react@^0.469.0`)

## 3. Frontend Architecture

```mermaid
flowchart TD
    APP[App.tsx] --> PROVIDER[ChatProvider / ChatContext]
    PROVIDER --> SHELL[FinBaseShell]

    SHELL --> HEADER[Header]
    SHELL --> HERO[Hero]
    SHELL --> PRODUCTS[ProductCards]
    SHELL --> SUPPORT[SupportSection]
    SHELL --> FOOTER[Footer]
    SHELL --> LAUNCHER[ChatLauncher]
    SHELL --> WINDOW[ChatWindow]

    WINDOW --> CHEADER[ChatHeader]
    WINDOW --> HISTORY[ChatHistory]
    WINDOW --> WELCOME[SuggestedQuestions]
    WINDOW --> MSG[ChatMessage]
    WINDOW --> STATUS[ProcessingStatus]
    WINDOW --> ERR[ErrorMessage]
    WINDOW --> INPUT[ChatInput]

    MSG --> SOURCES[SourceReferences]

    PROVIDER --> HOOK[useChat Hook]
    PROVIDER --> STORAGE[utils/storage.ts - localStorage]
    PROVIDER --> API[services/api.ts - Axios]
    API --> BACKEND[FastAPI Backend]
```

## 4. Project Structure

```text
frontend/
├── src/
│   ├── components/
│   │   ├── layout/ (Header.tsx, Footer.tsx)
│   │   ├── home/ (Hero.tsx, ProductCards.tsx, SupportSection.tsx)
│   │   └── chat/
│   │       ├── ChatLauncher.tsx
│   │       ├── ChatWindow.tsx
│   │       ├── ChatHeader.tsx
│   │       ├── ChatMessage.tsx
│   │       ├── ChatInput.tsx
│   │       ├── SourceReferences.tsx
│   │       ├── SuggestedQuestions.tsx
│   │       ├── ChatHistory.tsx
│   │       ├── ProcessingStatus.tsx
│   │       └── ErrorMessage.tsx
│   ├── context/ChatContext.tsx
│   ├── hooks/useChat.ts
│   ├── services/api.ts
│   ├── types/ (api.ts, chat.ts)
│   ├── utils/storage.ts
│   ├── App.tsx
│   ├── main.tsx
│   ├── index.css
│   └── vite-env.d.ts
├── .env.example
├── index.html
├── package.json
├── tsconfig.json
└── vite.config.ts
```

## 5. Homepage Components

- **`Header.tsx`:** FinBase branding, navigation links (Home, Products, About, Support), and visual-only Login button.
- **`Hero.tsx`:** Headline (*"Financial services, made simpler."*), primary/secondary CTAs, and overview card.
- **`ProductCards.tsx`:** Four illustrative cards (Fixed Deposits, Credit Cards, Personal Loans, KYC & Security) with icons and hover transitions.
- **`SupportSection.tsx`:** Callout banner with a button that opens the floating assistant.
- **`Footer.tsx`:** Branding, navigation links, and copyright.

## 6. Floating Chat Assistant

`ChatLauncher.tsx` renders a fixed bottom-right circular launcher with an online indicator dot and tooltip (*"Chat with FinBase Assistant"*). Clicking toggles `ChatWindow.tsx`.

## 7. Chat Window Architecture

- **Header (`ChatHeader.tsx`):** Brand icon, live backend health badge (`Online` / `Offline` / `Connecting...`), and actions for New Chat, Chat History, Clear Chat, and Minimize.
- **Scrollable Body:** Shows `SuggestedQuestions` when empty, or the list of `ChatMessage` items plus `ProcessingStatus` while awaiting a response. Auto-scrolls on new messages unless the user has scrolled up.
- **Input (`ChatInput.tsx`):** Auto-resizing multiline textarea (`Enter` sends, `Shift+Enter` newline), duplicate-submit prevention, and AI disclaimer footer.

## 8. Conversation Management

All thread actions are managed through `ChatContext.tsx` and persisted to `localStorage`.

## 9. New Chat

Calls `POST /api/threads` only when no valid empty thread exists. If the active conversation (or another non-expired saved conversation) has `0` messages, it opens/stays on that thread instead of creating duplicate blank conversations.

## 10. Clear Chat

Opens a confirmation dialog inside `ChatWindow.tsx`. Confirming calls `DELETE /api/threads/{thread_id}` (tolerating `404` if the backend restarted), removes only the active thread, and initializes a fresh thread. Other saved chats remain intact.

## 11. Chat History

`ChatHistory.tsx` displays saved non-empty conversations with title, relative timestamp, message count, optional `Expired` badge, and a per-conversation delete (trash) button. Empty `0 msg` threads are never persisted to `localStorage`.

## 12. Message Rendering

`ChatMessage.tsx` renders right-aligned navy user bubbles with timestamps and left-aligned white assistant bubbles with an AI icon and optional source references below.

## 13. Markdown Support

Assistant responses use `react-markdown` with `remark-gfm`, styled via `.markdown-body` in `src/index.css` to support headings, paragraphs, bold text, bullet/numbered lists, inline code, blockquotes, and horizontally scrollable tables.

## 14. Source References

`SourceReferences.tsx` displays collapsible verified citations returned by the backend using the actual `SourceCitation` schema (`document_title`, `section`, `section_id`, `source`). Missing metadata is never invented and empty source arrays are handled cleanly.

## 15. Streaming Implementation

The current FastAPI backend does **not** expose SSE or token streaming on `POST /api/chat`. Accordingly, `sendMessage()` performs a standard JSON request via Axios. The frontend intentionally does **not** simulate streaming with timers or character-by-character reveals.

## 16. Processing Status Indicators

While awaiting `POST /api/chat`, `ProcessingStatus.tsx` displays an honest generic status (`"Processing your question..."`) with a subtle animated dot pulse. It does not claim to show internal LangGraph node names because the backend does not emit them.

## 17. Backend API Integration

Centralized in `src/services/api.ts` using Axios (`timeout: 60000`) with typed functions:
- `healthCheck()` → `GET /health`
- `createThread()` → `POST /api/threads`
- `deleteThread(threadId)` → `DELETE /api/threads/{thread_id}`
- `sendMessage(threadId, message)` → `POST /api/chat`

Errors are normalized into typed `ApiError` objects (handling timeouts, offline network errors, `404` expired threads, `422` validation errors, and `503` service unavailability).

## 18. State Management

Uses React Context (`ChatContext.tsx`) and the `useChat()` hook (`hooks/useChat.ts`). No Redux or external state libraries. An `activeThreadIdRef` prevents stale responses from polluting another thread if the user switches chats mid-request.

## 19. Local Storage and Conversation Persistence

`src/utils/storage.ts` stores non-empty conversations under `finbase_chat_threads_v1` and the active thread ID under `finbase_active_thread_id_v1`. Empty `0 msg` threads are filtered on both load and save.

## 20. Responsive Design

- **Desktop (`sm:`+):** Floating panel (`420px × 640px`, capped to `calc(100vh - 7rem)`) fixed in the bottom-right corner above the launcher.
- **Mobile:** Nearly full-screen modal (`inset-2`) with fixed header, scrollable message area, and accessible bottom input without horizontal overflow.

## 21. Environment Variables

Defined in `frontend/.env.example`:

| Variable | Description | Required |
|---|---|---|
| `VITE_API_BASE_URL` | Backend base URL (set on Render to `https://financial-customer-support-rag-langgraph.onrender.com`; leave unset in local dev to use Vite's proxy to `http://localhost:8000`) | Production only |

## 22. Installation

```bash
cd frontend
npm install
```

## 23. Running the Frontend

```bash
cp .env.example .env  # Optional in local dev (Vite proxies /api and /health)
npm run dev
```

Local dev server: `http://localhost:5173`.

## 24. Production Build

```bash
npm run build
```

Runs `tsc -b && vite build` and outputs the production bundle to `dist/`.

## 25. Limitations

- No token/SSE streaming (awaits backend streaming endpoint).
- Conversation history is browser-local (`localStorage`), not synced across devices or backed by a database.
- Because the backend uses `InMemorySaver`, restarting the backend invalidates previously saved `thread_id`s (surfaced with an **Expired** badge and **Start New Chat** button).
- No user authentication.
