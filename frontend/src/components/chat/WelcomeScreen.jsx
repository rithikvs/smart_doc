import React, { useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { FileText, Lightbulb, Sparkles, FileSearch, ArrowUpRight, Plus, Upload } from 'lucide-react';
import { AIOrb } from './AIOrb';

const SUGGESTIONS = [
  {
    id: 'summarize',
    title: 'Summarize a document',
    description: 'Get a structured overview of key sections and conclusions.',
    prompt: 'Provide a concise executive summary of the key points in this document with page citations.',
    icon: FileText,
  },
  {
    id: 'explain',
    title: 'Explain complex information',
    description: 'Break down dense technical concepts into clear language.',
    prompt: 'Explain the core technical concepts in this document in simple, clear terms with page citations.',
    icon: Lightbulb,
  },
  {
    id: 'insights',
    title: 'Find key insights',
    description: 'Surface action items, figures, and critical takeaways.',
    prompt: 'List the top 5 most important insights and takeaways from this document with page citations.',
    icon: Sparkles,
  },
  {
    id: 'page',
    title: 'Ask about a specific page',
    description: 'Inspect and query details directly from page 1 or beyond.',
    prompt: 'What is covered on page 1 of this document?',
    icon: FileSearch,
  },
];

export function WelcomeScreen({
  orbState = 'idle',
  activeDocument,
  onSelectSuggestion,
  onNewChat,
  onUploadClick,
}) {
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = 0;
    }
  }, []);

  return (
    <div ref={scrollRef} className="chat-scroll-area welcome-scroll-container">
      <motion.div
        className="welcome-view"
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
      >
        <motion.div
          className="welcome-orb-stage"
          initial={{ opacity: 0, scale: 0.88 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        >
          <span className="welcome-orb-halo" aria-hidden="true" />
          <AIOrb state={orbState} size="lg" />
        </motion.div>

        <h1 className="welcome-title">Your documents. Now intelligent.</h1>
        <p className="welcome-subtitle">
          Upload PDFs, DOCX, TXT, CSV, or images (JPG, PNG, WEBP) to store privately in Appwrite and analyze with Gemini.
        </p>

        <div className="welcome-quick-actions">
          <motion.button
            type="button"
            className="btn btn-primary welcome-action-btn welcome-upload-cta"
            whileTap={{ scale: 0.97 }}
            onClick={onUploadClick}
            title="Upload PDF or Image"
          >
            <Upload size={16} />
            <span>Upload File</span>
          </motion.button>
          <motion.button
            type="button"
            className="btn btn-secondary welcome-action-btn welcome-newchat-cta"
            whileTap={{ scale: 0.97 }}
            onClick={onNewChat}
          >
            <Plus size={16} />
            <span>New Chat</span>
          </motion.button>
        </div>

        <div className="suggestion-grid">
          {SUGGESTIONS.map((item, idx) => {
            const Icon = item.icon;
            return (
              <motion.button
                key={item.id}
                type="button"
                className="suggestion-card"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.08 + idx * 0.05, duration: 0.3 }}
                onClick={() => onSelectSuggestion?.(item.prompt)}
              >
                <div className="suggestion-card-top">
                  <span className="suggestion-card-icon">
                    <Icon size={15} />
                  </span>
                  <ArrowUpRight size={15} className="suggestion-card-arrow" />
                </div>
                <div className="suggestion-card-title">{item.title}</div>
                <div className="suggestion-card-desc">
                  {activeDocument ? item.description : item.description}
                </div>
              </motion.button>
            );
          })}
        </div>
      </motion.div>
    </div>
  );
}
