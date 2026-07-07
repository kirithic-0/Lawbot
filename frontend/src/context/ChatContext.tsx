import React, { createContext, useContext, useState, useEffect, useRef } from 'react';
import { apiService } from '../services/api';

export interface Citation {
  act: string;
  section: string;
  chapter: string;
  chapter_title: string;
  page: number;
  section_title: string;
  text: string;
}

export interface Message {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  citations?: Citation[];
  created_at: string;
}

export interface ChatThread {
  id: number;
  title: string;
  created_at: string;
}

interface ChatContextProps {
  isAuthenticated: boolean;
  authMode: 'login' | 'register';
  authError: string;
  threads: ChatThread[];
  currentThreadId: number | null;
  messages: Message[];
  inputMessage: string;
  loading: boolean;
  chatLoading: boolean;
  expandedMessages: Record<number, boolean>;
  sidebarOpen: boolean;
  userName: string;
  setAuthMode: (mode: 'login' | 'register') => void;
  setInputMessage: (msg: string) => void;
  setAuthError: (err: string) => void;
  toggleSidebar: () => void;
  toggleMessageCitations: (msgId: number) => void;
  expandMessageCitations: (msgId: number, citationIdx: number) => void;
  handleAuth: (email: string, password: string) => Promise<void>;
  handleLogout: () => void;
  handleNewThread: () => Promise<void>;
  handleDeleteThread: (chatId: number, e: React.MouseEvent) => Promise<void>;
  handleSendMessage: (e: React.FormEvent) => Promise<void>;
  selectThread: (chatId: number) => void;
  messagesEndRef: React.RefObject<HTMLDivElement | null>;
}

const ChatContext = createContext<ChatContextProps | undefined>(undefined);

export const ChatProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [authError, setAuthError] = useState('');
  
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [currentThreadId, setCurrentThreadId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [expandedMessages, setExpandedMessages] = useState<Record<number, boolean>>({});
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [userName, setUserName] = useState('Advocate');

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  // Scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  // Check login token on mount
  useEffect(() => {
    const token = localStorage.getItem('nyayabot_token');
    const user = localStorage.getItem('nyayabot_user');
    if (token) {
      setIsAuthenticated(true);
      if (user) setUserName(user);
      fetchThreads(token);
    }
  }, []);

  // Fetch threads helper
  const fetchThreads = async (token: string) => {
    try {
      const data = await apiService.getThreads(token);
      setThreads(data);
      if (data.length > 0 && currentThreadId === null) {
        setCurrentThreadId(data[0].id);
      }
    } catch (err) {
      console.error("Failed to fetch threads:", err);
    }
  };

  // Fetch messages helper
  const fetchMessages = async (chatId: number, token: string) => {
    setChatLoading(true);
    try {
      const data = await apiService.getMessages(chatId, token);
      setMessages(data);
      setExpandedMessages({});
    } catch (err) {
      console.error("Failed to fetch messages:", err);
    } finally {
      setChatLoading(false);
    }
  };

  // Load messages when current thread changes
  useEffect(() => {
    if (currentThreadId !== null) {
      const token = localStorage.getItem('nyayabot_token');
      if (token) {
        fetchMessages(currentThreadId, token);
      }
    } else {
      setMessages([]);
      setExpandedMessages({});
    }
  }, [currentThreadId]);

  // Handle Login or Registration
  const handleAuth = async (email: string, password: string) => {
    setAuthError('');
    try {
      let data;
      if (authMode === 'login') {
        data = await apiService.login(email, password);
      } else {
        data = await apiService.signup(email, password);
      }

      localStorage.setItem('nyayabot_token', data.access_token);
      const user = data.email.split('@')[0];
      localStorage.setItem('nyayabot_user', user);
      setUserName(user);
      setIsAuthenticated(true);
      fetchThreads(data.access_token);
    } catch (err: any) {
      setAuthError(err.message || "Failed to authenticate.");
    }
  };

  // Handle Logout
  const handleLogout = () => {
    localStorage.removeItem('nyayabot_token');
    localStorage.removeItem('nyayabot_user');
    setIsAuthenticated(false);
    setThreads([]);
    setCurrentThreadId(null);
    setMessages([]);
    setExpandedMessages({});
    setUserName('Advocate');
  };

  // Create a new thread
  const handleNewThread = async () => {
    const token = localStorage.getItem('nyayabot_token');
    if (!token) return;
    try {
      const newChat = await apiService.createThread(`Research Session #${threads.length + 1}`, token);
      setThreads([newChat, ...threads]);
      setCurrentThreadId(newChat.id);
    } catch (err) {
      console.error("Failed to create thread:", err);
    }
  };

  // Delete a thread
  const handleDeleteThread = async (chatId: number, e: React.MouseEvent) => {
    e.stopPropagation();
    const token = localStorage.getItem('nyayabot_token');
    if (!token) return;
    try {
      await apiService.deleteThread(chatId, token);
      const updatedThreads = threads.filter(t => t.id !== chatId);
      setThreads(updatedThreads);
      if (currentThreadId === chatId) {
        setCurrentThreadId(updatedThreads.length > 0 ? updatedThreads[0].id : null);
      }
    } catch (err) {
      console.error("Failed to delete thread:", err);
    }
  };

  // Send a message query
  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputMessage.trim() || currentThreadId === null) return;

    const token = localStorage.getItem('nyayabot_token');
    if (!token) return;

    const queryText = inputMessage;
    setInputMessage('');
    setLoading(true);

    // Optimistically add user message to interface
    const tempUserMsg: Message = {
      id: Date.now(),
      role: 'user',
      content: queryText,
      created_at: new Date().toISOString()
    };
    setMessages(prev => [...prev, tempUserMsg]);

    try {
      await apiService.sendQuery(currentThreadId, queryText, token);
      // Retrieve the updated messages history (which contains the assistant response)
      await fetchMessages(currentThreadId, token);
    } catch (err: any) {
      console.error("Query failed:", err);
      alert(err.message || "Failed to communicate with RAG Server.");
      // Rollback user message on request error
      setMessages(prev => prev.filter(m => m.id !== tempUserMsg.id));
    } finally {
      setLoading(false);
    }
  };

  const selectThread = (chatId: number) => {
    setCurrentThreadId(chatId);
  };

  const toggleSidebar = () => {
    setSidebarOpen(prev => !prev);
  };

  const toggleMessageCitations = (msgId: number) => {
    setExpandedMessages(prev => ({
      ...prev,
      [msgId]: !prev[msgId]
    }));
  };

  const expandMessageCitations = (msgId: number, citationIdx: number) => {
    setExpandedMessages(prev => ({
      ...prev,
      [msgId]: true
    }));
    
    setTimeout(() => {
      const el = document.getElementById(`msg-${msgId}-cit-${citationIdx}`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        el.classList.add('citation-highlight');
        setTimeout(() => el.classList.remove('citation-highlight'), 2000);
      }
    }, 100);
  };

  return (
    <ChatContext.Provider value={{
      isAuthenticated,
      authMode,
      authError,
      threads,
      currentThreadId,
      messages,
      inputMessage,
      loading,
      chatLoading,
      expandedMessages,
      sidebarOpen,
      userName,
      setAuthMode,
      setInputMessage,
      setAuthError,
      toggleSidebar,
      toggleMessageCitations,
      expandMessageCitations,
      handleAuth,
      handleLogout,
      handleNewThread,
      handleDeleteThread,
      handleSendMessage,
      selectThread,
      messagesEndRef
    }}>
      {children}
    </ChatContext.Provider>
  );
};

export const useChat = () => {
  const context = useContext(ChatContext);
  if (context === undefined) {
    throw new Error('useChat must be used within a ChatProvider');
  }
  return context;
};
