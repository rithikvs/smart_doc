import React, { useState } from 'react';
import { FileText } from 'lucide-react';

export function CitationPill({ pageNumber, onClick }) {
  const [highlighted, setHighlighted] = useState(false);

  const handleClick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setHighlighted(true);
    setTimeout(() => setHighlighted(false), 1200);
    onClick?.(pageNumber);
  };

  return (
    <button
      type="button"
      className={`citation-pill ${highlighted ? 'highlighted' : ''}`}
      onClick={handleClick}
      title={`Open page ${pageNumber} in Document Viewer`}
      aria-label={`Jump to cited page ${pageNumber}`}
    >
      <FileText size={11} />
      <span>Page {pageNumber}</span>
    </button>
  );
}
