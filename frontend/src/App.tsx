import { ChatProvider, useChat } from './context/ChatContext';
import { AuthCard } from './components/AuthCard';

import { Sidebar } from './components/Sidebar';
import { ChatPane } from './components/ChatPane';
import './App.css';

function AppContent() {
  const { isAuthenticated } = useChat();

  if (!isAuthenticated) {
    return <AuthCard />;
  }

  return (
    <div className="dashboard-container">
      <Sidebar />
      <ChatPane />
    </div>
  );
}

function App() {
  return (
    <ChatProvider>
      <AppContent />
    </ChatProvider>
  );
}

export default App;
