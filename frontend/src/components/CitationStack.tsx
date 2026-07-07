import React from 'react';
import { BookOpen, ChevronDown } from 'lucide-react';
import { useChat, type Message } from '../context/ChatContext';


interface CitationStackProps {
  message: Message;
}

export const CitationStack: React.FC<CitationStackProps> = ({ message }) => {
  const { expandedMessages, toggleMessageCitations } = useChat();

  if (!message.citations || message.citations.length === 0) return null;

  const isExpanded = !!expandedMessages[message.id];

  return (
    <>
      <div
        className="citations-toggle-header"
        onClick={() => toggleMessageCitations(message.id)}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === 'Enter' && toggleMessageCitations(message.id)}
      >
        <BookOpen size={12} strokeWidth={1.5} />
        <span>
          {isExpanded ? 'Hide Sources' : `View Sources (${message.citations.length})`}
        </span>
        <ChevronDown
          size={12}
          strokeWidth={1.5}
          style={{
            transform: isExpanded ? 'rotate(180deg)' : 'none',
            transition: 'transform 100ms linear'
          }}
        />
      </div>

      {isExpanded && (
        <div className="citation-stack">
          {message.citations.map((cit, citIdx) => (
            <div
              key={citIdx}
              id={`msg-${message.id}-cit-${citIdx}`}
              className="citation-stack-item"
            >
              {/* Layer 1: Act */}
              <div className="stack-layer" style={{ paddingBottom: '12px' }}>
                <div className="stack-indicator">🏛️</div>
                <div className="stack-layer-content">
                  <span className="citation-source">Act Title</span>
                  <span className="stack-act">{cit.act}</span>
                </div>
              </div>

              {/* Layer 2: Chapter */}
              <div className="stack-layer" style={{ paddingLeft: '16px', paddingBottom: '12px' }}>
                <div className="stack-indicator">📁</div>
                <div className="stack-layer-content">
                  <span className="citation-source">{cit.chapter}</span>
                  <span className="stack-chapter">{cit.chapter_title}</span>
                </div>
              </div>

              {/* Layer 3: Section */}
              <div className="stack-layer" style={{ paddingLeft: '32px', paddingBottom: '12px' }}>
                <div className="stack-indicator">📄</div>
                <div className="stack-layer-content">
                  <span className="citation-source">Section {cit.section} (Page {cit.page})</span>
                  <span className="stack-section">{cit.section_title || `Section ${cit.section}`}</span>
                </div>
              </div>

              {/* Layer 4: Statutory Text */}
              <div className="stack-layer" style={{ paddingLeft: '48px' }}>
                <div className="stack-indicator">💬</div>
                <div className="stack-layer-content">
                  <span className="citation-source">Statutory Context</span>
                  <div className="stack-text">&ldquo;{cit.text}&rdquo;</div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
};
