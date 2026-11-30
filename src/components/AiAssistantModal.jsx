import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Sparkles,
  MessageSquare,
  X,
  Send,
  Loader2,
  Bot,
  User,
  ShieldCheck,
  Zap,
  Volume2,
  VolumeX,
  Download,
  RotateCcw,
  CheckCircle2,
  ArrowRight,
  Flame,
  AlertTriangle,
  Mic,
  MicOff,
} from 'lucide-react';
import confetti from 'canvas-confetti';
import { useAuth } from '../context/AuthContext';
import { useComplaints } from '../context/ComplaintsContext';
import { chatWithAI, initializeAiEngine, isEngineReady, getEngineInfo } from '../utils/localAiEngine';
import StatusBadge from './StatusBadge';
import UrgencyBadge from './UrgencyBadge';

export default function AiAssistantModal() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([
    {
      id: 'init_1',
      role: 'assistant',
      text: 'Hello! I am your FixMyCampus AI Assistant. I can help you report maintenance problems, track tickets, explain the 48-hour SLA escalation rules, or answer campus facilities queries. How can I assist you today?',
      time: 'Just now',
      draftTicket: null,
    },
  ]);
  const [inputQuery, setInputQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [submittedTickets, setSubmittedTickets] = useState({});

  const { currentUser } = useAuth();
  const { addComplaint } = useComplaints();
  const navigate = useNavigate();
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  // Speech-to-Text Voice Dictation
  const handleVoiceInput = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      alert('Voice dictation is supported in modern Chrome, Edge, and Safari browsers.');
      return;
    }
    if (isListening) {
      setIsListening(false);
      return;
    }
    try {
      const recognition = new SpeechRec();
      recognition.lang = 'en-US';
      recognition.interimResults = false;
      recognition.onstart = () => setIsListening(true);
      recognition.onend = () => setIsListening(false);
      recognition.onerror = () => setIsListening(false);
      recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        setInputQuery((prev) => (prev ? `${prev} ${transcript}` : transcript));
      };
      recognition.start();
    } catch (e) {
      setIsListening(false);
    }
  };

  // Quick Action Chips
  const QUICK_PROMPTS = [
    { label: '⚡ Fan / Light Broken', query: 'The ceiling fan in Room 204 is sparking and making a loud buzzing sound.' },
    { label: '💧 Water Leak in Hostel', query: 'Water is continuously leaking from the bathroom tap in Boys Hostel Block B.' },
    { label: '📶 Campus Wi-Fi Down', query: 'The Wi-Fi portal is not opening and internet is down in the Computer Lab.' },
    { label: '⏳ Explain 48h SLA', query: 'How does the 48-hour SLA escalation policy work?' },
    { label: '🚨 Emergency Numbers', query: 'What are the campus emergency contact numbers?' },
  ];

  // Auto-scroll to latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  // Global Keyboard shortcut Alt+A to toggle AI Assistant, Escape to close
  useEffect(() => {
    const handleKeyDown = (e) => {
      if (e.altKey && (e.key === 'a' || e.key === 'A')) {
        e.preventDefault();
        setIsOpen((prev) => !prev);
      } else if (e.key === 'Escape' && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen]);

  // Focus input when modal opens
  useEffect(() => {
    if (isOpen) {
      if (!isEngineReady()) {
        initializeAiEngine();
      }
      setTimeout(() => inputRef.current?.focus(), 150);
    }
  }, [isOpen]);

  // Text-To-Speech helper
  const speakText = (text) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const cleanText = text.replace(/[*_#•]/g, ' ');
    const utterance = new SpeechSynthesisUtterance(cleanText);
    utterance.rate = 1.05;
    utterance.pitch = 1.0;
    window.speechSynthesis.speak(utterance);
  };

  const handleSendMessage = async (textToSend) => {
    const query = (textToSend || inputQuery).trim();
    if (!query || loading) return;

    setInputQuery('');
    const userMsgId = `usr_${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: 'user', text: query, time: 'Just now' },
    ]);

    setLoading(true);

    try {
      const response = await chatWithAI(query);
      const aiReply = typeof response === 'string' ? response : response.reply;
      const draftTicket = typeof response === 'object' ? response.draftTicket : null;

      const aiMsgId = `ai_${Date.now()}`;
      setMessages((prev) => [
        ...prev,
        {
          id: aiMsgId,
          role: 'assistant',
          text: aiReply,
          time: 'Just now',
          draftTicket: draftTicket,
        },
      ]);

      if (ttsEnabled) {
        speakText(aiReply);
      }
    } catch (err) {
      console.warn('AI Chat Error:', err);
      setMessages((prev) => [
        ...prev,
        {
          id: `ai_err_${Date.now()}`,
          role: 'assistant',
          text: 'I am here to help. You can report problems anytime using the "Report Issue" form or track tickets in real-time under "Track Complaints".',
          time: 'Just now',
          draftTicket: null,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  // Submit draft ticket directly from chat
  const handleDirectSubmit = (msgId, draft) => {
    try {
      const newTicket = addComplaint({
        title: draft.title || 'Campus Maintenance Issue',
        description: draft.description || 'Reported via Campus AI Chatbot',
        category: draft.category || 'Other',
        urgency: draft.urgency || 'Medium',
        location: 'Classroom / Lecture Hall',
        roomBlock: 'Campus Grounds / Main Complex',
        assignedDepartment: draft.suggestedDepartment || 'Maintenance Head',
        reporterName: currentUser?.name || 'Student Reporter',
        reporterEmail: currentUser?.email || 'student@campus.edu',
        photos: [],
      });

      confetti({
        particleCount: 80,
        spread: 60,
        origin: { y: 0.7 },
      });

      setSubmittedTickets((prev) => ({
        ...prev,
        [msgId]: newTicket.complaintId || 'FMC-2026-TICKET',
      }));
    } catch (e) {
      console.error('Failed direct ticket submission:', e);
    }
  };

  // Apply draft ticket to Report Page form
  const handleApplyToForm = (draft) => {
    setIsOpen(false);
    navigate('/report', { state: { autoDraft: draft } });
  };

  // Export conversation transcript
  const handleExportChat = () => {
    const textLines = messages.map((m) => `[${m.role.toUpperCase()}] (${m.time}):\n${m.text}\n`).join('\n---\n');
    const blob = new Blob([textLines], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `fixmycampus_ai_chat_${new Date().toISOString().slice(0, 10)}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Clear chat history
  const handleClearChat = () => {
    setMessages([
      {
        id: 'init_reset',
        role: 'assistant',
        text: 'Chat history reset. How can I assist you with campus maintenance?',
        time: 'Just now',
        draftTicket: null,
      },
    ]);
  };

  const engineInfo = getEngineInfo();

  return (
    <>
      {/* Floating Action Button */}
      <button
        onClick={() => setIsOpen(true)}
        className="fixed bottom-20 md:bottom-6 right-6 z-40 group px-4 py-3 rounded-full bg-gradient-to-r from-emerald-600 via-teal-600 to-indigo-600 hover:from-emerald-700 hover:to-indigo-700 text-white shadow-xl shadow-emerald-600/30 hover:shadow-2xl hover:scale-105 active:scale-95 transition-all flex items-center gap-2 font-bold text-xs"
        aria-label="Open AI Campus Assistant (Alt + A)"
        title="Open Campus AI Assistant (Alt + A)"
      >
        <span className="relative flex h-3 w-3">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-3 w-3 bg-amber-400"></span>
        </span>
        <Sparkles className="w-4 h-4 text-amber-300 animate-pulse" />
        <span>Ask Campus AI</span>
        <span className="hidden lg:inline text-[10px] bg-black/20 px-1.5 py-0.5 rounded text-emerald-100 font-mono">
          Alt+A
        </span>
      </button>

      {/* Main AI Chat Modal */}
      {isOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="ai-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-3 md:p-6 bg-slate-950/70 backdrop-blur-sm animate-in fade-in duration-150"
        >
          <div
            className="w-full max-w-2xl h-[92vh] max-h-[720px] bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden text-slate-800 dark:text-slate-100"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Header */}
            <div className="px-5 py-4 bg-gradient-to-r from-emerald-700 via-teal-700 to-slate-900 text-white flex items-center justify-between shadow-md">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-white/10 backdrop-blur-md flex items-center justify-center border border-white/20">
                  <Bot className="w-6 h-6 text-amber-300" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h2 id="ai-modal-title" className="font-bold text-base tracking-tight">
                      Campus AI Assistant
                    </h2>
                    <span className="text-[10px] bg-emerald-400/20 text-emerald-200 border border-emerald-400/30 px-2 py-0.5 rounded-full font-medium">
                      v2.1 Hybrid LLM
                    </span>
                  </div>
                  <p className="text-xs text-emerald-100/80 flex items-center gap-1.5 mt-0.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block animate-pulse"></span>
                    Ready • Instant Auto-Triage & 48h SLA Guide
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-1">
                {/* Text To Speech Toggle */}
                <button
                  type="button"
                  onClick={() => {
                    setTtsEnabled(!ttsEnabled);
                    if (ttsEnabled && 'speechSynthesis' in window) window.speechSynthesis.cancel();
                  }}
                  className={`p-2 rounded-lg text-emerald-100 hover:text-white hover:bg-white/10 transition-colors ${
                    ttsEnabled ? 'bg-white/20 text-white' : ''
                  }`}
                  title={ttsEnabled ? 'Voice Reader: On' : 'Voice Reader: Off'}
                  aria-label="Toggle Voice Reader"
                >
                  {ttsEnabled ? <Volume2 className="w-4 h-4 text-amber-300" /> : <VolumeX className="w-4 h-4" />}
                </button>

                {/* Export Chat */}
                <button
                  type="button"
                  onClick={handleExportChat}
                  className="p-2 rounded-lg text-emerald-100 hover:text-white hover:bg-white/10 transition-colors"
                  title="Download Chat Transcript"
                  aria-label="Download Chat Transcript"
                >
                  <Download className="w-4 h-4" />
                </button>

                {/* Reset Chat */}
                <button
                  type="button"
                  onClick={handleClearChat}
                  className="p-2 rounded-lg text-emerald-100 hover:text-white hover:bg-white/10 transition-colors"
                  title="Clear Chat History"
                  aria-label="Clear Chat History"
                >
                  <RotateCcw className="w-4 h-4" />
                </button>

                {/* Close Modal */}
                <button
                  type="button"
                  onClick={() => setIsOpen(false)}
                  className="p-2 rounded-lg text-emerald-100 hover:text-white hover:bg-white/10 transition-colors ml-1"
                  aria-label="Close Assistant"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            {/* Quick Action Prompt Chips */}
            <div className="px-4 py-2.5 bg-slate-100 dark:bg-slate-800/60 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2 overflow-x-auto scrollbar-none text-xs">
              <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 whitespace-nowrap flex items-center gap-1">
                <Zap className="w-3 h-3 text-amber-500" /> Quick Ask:
              </span>
              {QUICK_PROMPTS.map((prompt, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => handleSendMessage(prompt.query)}
                  className="px-2.5 py-1 rounded-full bg-white dark:bg-slate-700 border border-slate-300 dark:border-slate-600 hover:border-emerald-500 dark:hover:border-emerald-400 text-slate-700 dark:text-slate-200 whitespace-nowrap transition-all hover:scale-105 active:scale-95 shadow-sm"
                >
                  {prompt.label}
                </button>
              ))}
            </div>

            {/* Messages Area */}
            <div
              className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4"
              role="log"
              aria-live="polite"
              aria-atomic="false"
            >
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {msg.role === 'assistant' && (
                    <div className="w-8 h-8 rounded-lg bg-emerald-600/10 text-emerald-600 dark:text-emerald-400 dark:bg-emerald-950/50 border border-emerald-500/20 flex-shrink-0 flex items-center justify-center mt-0.5">
                      <Bot className="w-4 h-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                      msg.role === 'user'
                        ? 'bg-emerald-600 text-white rounded-br-xs'
                        : 'bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-100 border border-slate-200 dark:border-slate-700/60 rounded-bl-xs'
                    }`}
                  >
                    <div className="whitespace-pre-wrap">{msg.text}</div>

                    {/* Interactive Draft Complaint Card (When AI extracts a ticket from conversation) */}
                    {msg.draftTicket && (
                      <div className="mt-3 p-3.5 bg-white dark:bg-slate-900 border border-emerald-500/30 rounded-xl shadow-md text-slate-800 dark:text-slate-100">
                        <div className="flex items-center justify-between pb-2 mb-2 border-b border-slate-200 dark:border-slate-800">
                          <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                            <Sparkles className="w-3.5 h-3.5" /> AI Drafted Ticket
                          </span>
                          <UrgencyBadge urgency={msg.draftTicket.urgency || 'Medium'} />
                        </div>

                        <h4 className="font-semibold text-xs text-slate-900 dark:text-white line-clamp-1">
                          {msg.draftTicket.title}
                        </h4>

                        <div className="flex items-center gap-2 mt-2 text-[11px] text-slate-600 dark:text-slate-400">
                          <span className="bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">
                            {msg.draftTicket.category}
                          </span>
                          <span>→</span>
                          <span className="font-medium text-emerald-600 dark:text-emerald-400">
                            {msg.draftTicket.suggestedDepartment}
                          </span>
                        </div>

                        {/* Submission status or buttons */}
                        <div className="mt-3 pt-2 border-t border-slate-200 dark:border-slate-800 flex items-center gap-2">
                          {submittedTickets[msg.id] ? (
                            <div className="w-full flex items-center gap-2 text-xs font-semibold text-emerald-600 dark:text-emerald-400 py-1">
                              <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                              <span>Ticket Created: {submittedTickets[msg.id]}</span>
                              <button
                                type="button"
                                onClick={() => {
                                  setIsOpen(false);
                                  navigate(`/track/${submittedTickets[msg.id]}`);
                                }}
                                className="ml-auto text-[11px] underline hover:text-emerald-700"
                              >
                                View Tracking →
                              </button>
                            </div>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => handleDirectSubmit(msg.id, msg.draftTicket)}
                                className="flex-1 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg font-bold text-xs shadow-sm flex items-center justify-center gap-1.5 transition-all"
                              >
                                <Zap className="w-3.5 h-3.5 text-amber-300" />
                                <span>Quick Submit</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => handleApplyToForm(msg.draftTicket)}
                                className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-600 flex items-center gap-1 transition-all"
                              >
                                <span>Edit in Form</span>
                                <ArrowRight className="w-3 h-3" />
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    )}

                    <div className="flex items-center justify-between mt-2 pt-1 text-[10px] opacity-60">
                      <span>{msg.time}</span>
                      {msg.role === 'assistant' && (
                        <button
                          type="button"
                          onClick={() => speakText(msg.text)}
                          className="hover:opacity-100 p-0.5 rounded transition-opacity"
                          title="Read message aloud"
                          aria-label="Read message aloud"
                        >
                          <Volume2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  </div>

                  {msg.role === 'user' && (
                    <div className="w-8 h-8 rounded-lg bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200 flex-shrink-0 flex items-center justify-center mt-0.5 font-bold text-xs">
                      <User className="w-4 h-4" />
                    </div>
                  )}
                </div>
              ))}

              {loading && (
                <div className="flex gap-3 justify-start">
                  <div className="w-8 h-8 rounded-lg bg-emerald-600/10 text-emerald-600 dark:text-emerald-400 flex-shrink-0 flex items-center justify-center">
                    <Bot className="w-4 h-4" />
                  </div>
                  <div className="bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700/60 rounded-2xl rounded-bl-xs px-4 py-3 text-sm flex items-center gap-2 text-slate-500">
                    <Loader2 className="w-4 h-4 animate-spin text-emerald-500" />
                    <span>Analyzing campus rules & triage database...</span>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Input Form */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              className="p-3 md:p-4 bg-slate-50 dark:bg-slate-900/90 border-t border-slate-200 dark:border-slate-800 flex items-center gap-2"
            >
              <button
                type="button"
                onClick={handleVoiceInput}
                className={`p-3 rounded-xl border transition-all ${
                  isListening
                    ? 'bg-rose-500 text-white border-rose-600 animate-pulse'
                    : 'bg-white dark:bg-slate-800 text-slate-500 hover:text-emerald-600 border-slate-300 dark:border-slate-700'
                }`}
                title={isListening ? 'Listening... Speak now' : 'Voice Input (Click to speak)'}
                aria-label="Voice input"
              >
                {isListening ? <MicOff className="w-5 h-5 text-white" /> : <Mic className="w-5 h-5" />}
              </button>
              <input
                ref={inputRef}
                type="text"
                value={inputQuery}
                onChange={(e) => setInputQuery(e.target.value)}
                placeholder="Ask anything or report an issue (e.g. 'Water cooler leaking in Block A 2nd floor')..."
                className="flex-1 px-4 py-3 bg-white dark:bg-slate-800 border border-slate-300 dark:border-slate-700 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 dark:text-white placeholder:text-slate-400"
                disabled={loading}
              />
              <button
                type="submit"
                disabled={!inputQuery.trim() || loading}
                className="p-3 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-xl shadow-md transition-all active:scale-95 flex items-center justify-center"
                aria-label="Send Message"
              >
                {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
