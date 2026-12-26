import { ChatLauncher } from './components/chat/ChatLauncher';
import { ChatWindow } from './components/chat/ChatWindow';
import { Hero } from './components/home/Hero';
import { ProductCards } from './components/home/ProductCards';
import { SupportSection } from './components/home/SupportSection';
import { Footer } from './components/layout/Footer';
import { Header } from './components/layout/Header';
import { ChatProvider } from './context/ChatContext';
import { useChat } from './hooks/useChat';

function FinBaseShell() {
  const { isOpen, openChat, toggleChat } = useChat();

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <Header onOpenSupport={openChat} />
      <main className="flex-1">
        <Hero onOpenSupport={openChat} />
        <ProductCards />
        <SupportSection onOpenSupport={openChat} />
      </main>
      <Footer onOpenSupport={openChat} />
      <ChatWindow />
      <ChatLauncher isOpen={isOpen} onClick={toggleChat} />
    </div>
  );
}

export function App() {
  return (
    <ChatProvider>
      <FinBaseShell />
    </ChatProvider>
  );
}

export default App;
