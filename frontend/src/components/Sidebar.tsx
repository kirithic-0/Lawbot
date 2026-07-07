import React from 'react';
import { Scale, Plus, MessageSquare, Trash2, User, LogOut } from 'lucide-react';
import { useChat } from '../context/ChatContext';

export const Sidebar: React.FC = () => {
  const {
    threads,
    currentThreadId,
    sidebarOpen,
    userName,
    selectThread,
    handleNewThread,
    handleDeleteThread,
    handleLogout
  } = useChat();

  if (!sidebarOpen) return null;

  return (
    <div className="sidebar">
      {/* Header / Wordmark */}
      <div className="sidebar-header">
        <Scale size={20} strokeWidth={1.5} />
        <span className="sidebar-logo">
          NyayaBot
          <span className="sidebar-logo-badge">RAG</span>
        </span>
      </div>

      {/* New Thread Button */}
      <div className="sidebar-new-btn-wrap">
        <button onClick={handleNewThread} className="btn btn-secondary" style={{ width: '100%' }}>
          <Plus size={14} strokeWidth={2} />
          New Research
        </button>
      </div>

      {/* Thread List */}
      <div className="sidebar-content">
        <p className="sidebar-section-label">Conversations</p>

        {threads.length === 0 ? (
          <div className="sidebar-empty">No threads yet</div>
        ) : (
          threads.map(thread => (
            <div
              key={thread.id}
              onClick={() => selectThread(thread.id)}
              className={`thread-item${currentThreadId === thread.id ? ' active' : ''}`}
            >
              <div className="thread-item-inner">
                <MessageSquare size={14} strokeWidth={1.5} style={{ flexShrink: 0 }} />
                <span className="thread-item-title">{thread.title}</span>
              </div>
              <button
                onClick={(e) => handleDeleteThread(thread.id, e)}
                className="thread-delete-btn"
                aria-label="Delete thread"
              >
                <Trash2 size={12} strokeWidth={1.5} />
              </button>
            </div>
          ))
        )}
      </div>

      {/* Footer / User Info */}
      <div className="sidebar-footer">
        <div className="user-info">
          <div className="user-avatar">
            <User size={16} strokeWidth={1.5} />
          </div>
          <div style={{ overflow: 'hidden' }}>
            <div className="user-name">{userName}</div>
            <div className="user-role">Legal Professional</div>
          </div>
        </div>
        <button onClick={handleLogout} className="btn btn-ghost" style={{ width: '100%', justifyContent: 'flex-start', gap: '8px' }}>
          <LogOut size={14} strokeWidth={1.5} />
          Log Out
        </button>
      </div>
    </div>
  );
};
