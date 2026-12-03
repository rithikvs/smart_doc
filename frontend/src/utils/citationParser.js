const CITATION_REGEX = /(\(Page\s+(\d+)(?:\/\d+)?\)|\[Page\s+(\d+)(?:\/\d+)?\]|\((\d+)\/\d+\))/gi;

export function preprocessCitations(markdownText) {
  if (!markdownText || typeof markdownText !== 'string') return '';

  const segments = markdownText.split(/(```[\s\S]*?```)/g);
  return segments
    .map((segment, index) => {
      if (index % 2 === 1) {
        return segment;
      }
      return segment.replace(CITATION_REGEX, (fullMatch, _g1, p1, p2, p3) => {
        const pageNum = parseInt(p1 || p2 || p3, 10);
        if (!pageNum || Number.isNaN(pageNum)) return fullMatch;
        return `[Page ${pageNum}](#smartdoc-cite-${pageNum})`;
      });
    })
    .join('');
}

export function extractCitationPageFromHref(href) {
  if (!href || typeof href !== 'string') return null;
  const match = href.match(/^#smartdoc-cite-(\d+)$/);
  return match ? parseInt(match[1], 10) : null;
}
