import React, { useState, useMemo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Copy, Check } from 'lucide-react';
import { preprocessCitations, extractCitationPageFromHref } from '../../utils/citationParser';
import { CitationPill } from './CitationPill';

function CodeBlock({ className, children }) {
  const [copied, setCopied] = useState(false);
  const language = className ? className.replace('language-', '') : 'text';
  const codeText = String(children).replace(/\n$/, '');

  const handleCopy = () => {
    navigator.clipboard.writeText(codeText);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="code-block-wrap">
      <div className="code-block-header">
        <span>{language}</span>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ padding: '2px 6px', fontSize: 11, color: '#9699A6' }}
          onClick={handleCopy}
          aria-label="Copy code snippet"
        >
          {copied ? <Check size={12} color="#34D399" /> : <Copy size={12} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="code-block-pre">
        <code>{codeText}</code>
      </pre>
    </div>
  );
}

export function MarkdownRenderer({ content, onCitationClick }) {
  const processedMarkdown = useMemo(() => preprocessCitations(content), [content]);

  const components = useMemo(
    () => ({
      a({ href, children, ...props }) {
        const citedPage = extractCitationPageFromHref(href);
        if (citedPage !== null) {
          return <CitationPill pageNumber={citedPage} onClick={onCitationClick} />;
        }
        return (
          <a href={href} target="_blank" rel="noopener noreferrer" {...props}>
            {children}
          </a>
        );
      },
      code({ inline, className, children, ...props }) {
        const text = String(children);
        const isBlock = !inline && (className || text.includes('\n'));
        if (isBlock) {
          return <CodeBlock className={className}>{children}</CodeBlock>;
        }
        return (
          <code className="inline-code" {...props}>
            {children}
          </code>
        );
      },
      pre({ children }) {
        return <>{children}</>;
      },
    }),
    [onCitationClick]
  );

  return (
    <div className="markdown-content">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {processedMarkdown}
      </ReactMarkdown>
    </div>
  );
}
