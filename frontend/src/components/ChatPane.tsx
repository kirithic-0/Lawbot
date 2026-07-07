import React from 'react';
import { Menu, Send } from 'lucide-react';
import { useChat, type Message } from '../context/ChatContext';
import { CitationStack } from './CitationStack';

export const ChatPane: React.FC = () => {
  const {
    threads,
    currentThreadId,
    messages,
    inputMessage,
    loading,
    chatLoading,
    toggleSidebar,
    setInputMessage,
    handleSendMessage,
    expandMessageCitations,
    messagesEndRef
  } = useChat();

  const currentThread = threads.find(t => t.id === currentThreadId);
  const title = currentThread ? currentThread.title : 'Select or Create Thread';

  const renderMessageText = (msg: Message) => {
    if (!msg.citations || msg.citations.length === 0) {
      return <p style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</p>;
    }

    const text = msg.content;
    const parts: (string | React.ReactNode)[] = [];
    let lastIndex = 0;

    // Match tags like [Source 1], [Source 2], etc.
    const regex = /\[Source\s+(\d+)\]/g;
    let match;
    let keyIdx = 0;

    while ((match = regex.exec(text)) !== null) {
      const fullMatch = match[0];
      const indexStr = match[1];
      const sourceIdx = parseInt(indexStr, 10) - 1; // 0-indexed

      const matchIndex = match.index;
      if (matchIndex > lastIndex) {
        parts.push(text.substring(lastIndex, matchIndex));
      }

      if (msg.citations[sourceIdx]) {
        parts.push(
          <span
            key={`cit-${keyIdx++}`}
            className="citation-tag"
            onClick={() => expandMessageCitations(msg.id, sourceIdx)}
          >
            {`Src ${indexStr}`}
          </span>
        );
      } else {
        parts.push(fullMatch);
      }

      lastIndex = regex.lastIndex;
    }

    if (lastIndex < text.length) {
      parts.push(text.substring(lastIndex));
    }

    return <p style={{ whiteSpace: 'pre-wrap' }}>{parts.length > 0 ? parts : text}</p>;
  };

  return (
    <div className="main-content">
      {/* Top Header */}
      <header className="header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', overflow: 'hidden' }}>
          <button
            onClick={toggleSidebar}
            className="btn-icon"
            aria-label="Toggle sidebar"
          >
            <Menu size={16} strokeWidth={1.5} />
          </button>
          <div className="header-title">{title}</div>
        </div>
        <div className="header-actions">
          <div className="rag-status">
            <span className="rag-status-dot" />
            3-Stage RAG Active
          </div>
        </div>
      </header>

      {/* Messages Viewport */}
      <div className="chat-container">
        <div className="chat-pane">
          {chatLoading ? (
            <div style={{ display: 'flex', flexGrow: 1, alignItems: 'center', justifyContent: 'center' }}>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', letterSpacing: '0.08em', textTransform: 'uppercase', color: 'var(--muted-foreground)' }}>
                Loading conversation...
              </span>
            </div>
          ) : (
            <div className="chat-messages">
              {messages.length === 0 ? (
                <div className="chat-empty-state">
                  <hr className="chat-empty-rule" />
                  <h2 className="chat-empty-heading">
                    Begin Legal<br />Inquiry
                  </h2>
                  <p className="chat-empty-body">
                    Ask any question regarding Indian educational laws — UGC Act, RTE Act, AICTE Act. NyayaBot retrieves authoritative citations from Chroma DB and SQLite.
                  </p>
                </div>
              ) : (
                messages.map(msg => (
                  <div key={msg.id} className={`message-row ${msg.role === 'user' ? 'user' : 'bot'}`}>
                    <div className="message-bubble">
                      {renderMessageText(msg)}

                      {msg.role === 'assistant' && (
                        <CitationStack message={msg} />
                      )}

                      <div className="message-meta">
                        <span>
                          {msg.role === 'assistant' ? 'NyayaBot' : 'You'}
                        </span>
                      </div>
                    </div>
                  </div>
                ))
              )}

              {/* Typing indicator */}
              {loading && (
                <div className="message-row bot animate-fade">
                  <div className="message-bubble">
                    <div className="typing-indicator">
                      <span className="typing-dot" />
                      <span className="typing-dot" />
                      <span className="typing-dot" />
                    </div>
                    <div className="typing-label">Searching indices</div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          )}

          {/* Chat Input */}
          <div className="chat-input-area">
            <form onSubmit={handleSendMessage}>
              <div className="input-container">
                <input
                  type="text"
                  className="chat-input"
                  placeholder={
                    currentThreadId === null
                      ? 'Select or create a research thread first...'
                      : 'Ask an educational law question...'
                  }
                  value={inputMessage}
                  onChange={(e) => setInputMessage(e.target.value)}
                  disabled={currentThreadId === null || loading}
                />
                <button
                  type="submit"
                  className="send-btn"
                  disabled={!inputMessage.trim() || currentThreadId === null || loading}
                  aria-label="Send message"
                >
                  <Send size={16} strokeWidth={1.5} />
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
