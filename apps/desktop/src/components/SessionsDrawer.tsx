import React, { useState } from "react";
import { 
  MessageSquare, 
  Plus, 
  Search, 
  Pin, 
  Trash2, 
  Edit3, 
  MoreVertical, 
  Clock,
  Sparkles
} from "lucide-react";
import { ChatSession } from "../types";

interface SessionsDrawerProps {
  sessions: ChatSession[];
  activeSessionId: string;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string) => void;
  onTogglePinSession: (id: string) => void;
}

export function SessionsDrawer({
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onTogglePinSession,
}: SessionsDrawerProps) {
  const [search, setSearch] = useState("");

  const filtered = sessions.filter(s => 
    s.title.toLowerCase().includes(search.toLowerCase()) ||
    s.lastMessage.toLowerCase().includes(search.toLowerCase())
  );

  const pinnedSessions = filtered.filter(s => s.pinned);
  const recentSessions = filtered.filter(s => !s.pinned);

  return (
    <aside className="desktop-sessions-drawer">
      {/* Header & New Chat */}
      <div className="sessions-drawer-header">
        <span className="drawer-title">Sessions</span>
        <button 
          className="new-session-action-btn"
          onClick={onNewSession}
          title="Start New Chat (Ctrl+N)"
        >
          <Plus size={14} />
          <span>New Chat</span>
        </button>
      </div>

      {/* Search Input */}
      <div className="sessions-search-box">
        <Search size={13} className="text-dim" />
        <input
          type="text"
          className="sessions-search-input"
          placeholder="Search conversations..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      {/* Sessions List */}
      <div className="sessions-scroll-list">
        {/* Pinned Section */}
        {pinnedSessions.length > 0 && (
          <div className="sessions-group">
            <div className="group-label">
              <Pin size={11} />
              <span>PINNED</span>
            </div>
            {pinnedSessions.map(s => (
              <div 
                key={s.id}
                className={`session-item-row ${s.id === activeSessionId ? "active" : ""}`}
                onClick={() => onSelectSession(s.id)}
              >
                <MessageSquare size={13} className="session-icon" />
                <div className="session-info">
                  <div className="session-title-text">{s.title}</div>
                  <div className="session-meta-sub">{s.model} • {s.messageCount} msgs</div>
                </div>
                <button 
                  className="session-pin-btn active"
                  onClick={(e) => {
                    e.stopPropagation();
                    onTogglePinSession(s.id);
                  }}
                  title="Unpin Session"
                >
                  <Pin size={11} />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Recent Section */}
        <div className="sessions-group">
          <div className="group-label">
            <Clock size={11} />
            <span>RECENT SESSIONS</span>
          </div>
          {recentSessions.map(s => (
            <div 
              key={s.id}
              className={`session-item-row ${s.id === activeSessionId ? "active" : ""}`}
              onClick={() => onSelectSession(s.id)}
            >
              <MessageSquare size={13} className="session-icon" />
              <div className="session-info">
                <div className="session-title-text">{s.title}</div>
                <div className="session-meta-sub">{s.model} • {s.createdAt}</div>
              </div>
              <div className="session-row-actions">
                <button 
                  className="session-pin-btn"
                  onClick={(e) => {
                    e.stopPropagation();
                    onTogglePinSession(s.id);
                  }}
                  title="Pin Session"
                >
                  <Pin size={11} />
                </button>
                <button 
                  className="session-del-btn"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteSession(s.id);
                  }}
                  title="Delete Session"
                >
                  <Trash2 size={11} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </aside>
  );
}
