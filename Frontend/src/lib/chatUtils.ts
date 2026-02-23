/** Query that triggers synopsis - should not be displayed in history/preview */
export const SYNOPSIS_QUERY = 'give me the synopsis';

export function isSynopsisQuery(query: string): boolean {
  return query?.trim().toLowerCase() === SYNOPSIS_QUERY.toLowerCase();
}

export interface ParsedContent {
  mainContent: string;
  sources: string[];
  followUpQuestions: string[];
}

// Parse content to extract main content, sources, and follow-up questions
export function parseMessageContent(content: string): ParsedContent {
  // Handle various HTML line break formats and preserve them for rehype-raw
  // Only convert <br> to newlines in specific contexts where they should be line breaks
  const normalized = content
    .replace(/<br\s*\/?>\s*•/gi, '\n•') // Convert <br> before bullet points to newlines
    .replace(/<br\s*\/?>\s*\d+\./gi, '\n$1') // Convert <br> before numbered lists to newlines
    .replace(/•\s*<br\s*\/?>/gi, '•\n') // Convert <br> after bullet points to newlines
    .replace(/\|\s*<br\s*\/?>/gi, '| ') // Keep <br> in table cells as HTML
    .replace(/<br\s*\/?>\s*\|/gi, ' |'); // Keep <br> in table cells as HTML
  
  const lines = normalized.split('\n');  
  const result: ParsedContent = {
    mainContent: '',
    sources: [],
    followUpQuestions: [],
  };

  let currentSection: 'main' | 'sources' | 'followup' = 'main';
  const mainContentLines: string[] = [];

  for (const line of lines) {
    const trimmedLine = line.trim();

    // Check for Sources section
    if (trimmedLine.toLowerCase().match(/^[\*\-\#]*\s*sources?\s*:?\s*$|sources?\s*:/i)) {
      currentSection = 'sources';
      continue;
    }

    // Check for Follow-up questions section
    if (
      trimmedLine
        .toLowerCase()
        .match(
          /^[\*\-\#]*\s*(\*\*)?(possible\s+)?follow[\s\-]*up\s+questions?\s*:?\*?\*?\s*$|(possible\s+)?follow[\s\-]*up\s+questions?\s*:/i
        )
    ) {
      currentSection = 'followup';
      continue;
    }

    // Process content based on current section
    if (currentSection === 'main') {
      mainContentLines.push(line);
    } else if (currentSection === 'sources' && trimmedLine) {
      // Skip empty lines and section headers
      if (trimmedLine.toLowerCase().match(/^[\*\-\#]*\s*sources?\s*:?\s*$/i)) {
        continue;
      }

      // Handle comma-separated sources on one line (like "file1.pdf (page 1), file2.pdf (page 2)")
      if (trimmedLine.includes(',')) {
        const sources = trimmedLine.split(',').map((source) => source.trim());
        sources.forEach((source) => {
          const cleanSource = source
            .replace(/^[-*•+]\s*/, '') // Remove bullet points
            .replace(/^\d+\.\s*/, '') // Remove numbered list markers
            .replace(/^[\[\]()]\s*/, '') // Remove brackets
            .replace(/^\s*[\*\-\#]+\s*/, '') // Remove markdown headers
            .trim();
          if (cleanSource && cleanSource.length > 2) {
            result.sources.push(cleanSource);
          }
        });
      } else {
        // Handle single source per line
        const cleanSource = trimmedLine
          .replace(/^[-*•+]\s*/, '') // Remove bullet points
          .replace(/^\d+\.\s*/, '') // Remove numbered list markers
          .replace(/^[\[\]()]\s*/, '') // Remove brackets
          .replace(/^\s*[\*\-\#]+\s*/, '') // Remove markdown headers
          .trim();
        if (cleanSource && cleanSource.length > 2) {
          result.sources.push(cleanSource);
        }
      }
    } else if (currentSection === 'followup' && trimmedLine) {
      // Skip section headers
      if (
        trimmedLine
          .toLowerCase()
          .match(/^[\*\-\#]*\s*(\*\*)?(possible\s+)?follow[\s\-]*up\s+questions?\s*:?\*?\*?\s*$/i)
      ) {
        continue;
      }

      // Extract follow-up questions (remove list markers and question numbers)
      const cleanQuestion = trimmedLine
        .replace(/^[-*•+]\s*/, '') // Remove bullet points
        .replace(/^\d+\.\s*/, '') // Remove numbered list markers
        .replace(/^\s*[\*\-\#]+\s*/, '') // Remove markdown headers
        .replace(/^\*\*/, '') // Remove markdown bold start
        .replace(/\*\*$/, '') // Remove markdown bold end
        .replace(/^\**/, '') // Remove remaining asterisks
        .replace(/\?+$/, '') // Remove trailing question marks
        .trim();
      if (cleanQuestion && cleanQuestion.length > 3) {
        result.followUpQuestions.push(cleanQuestion + '?');
      }
    }
  }

  result.mainContent = mainContentLines.join('\n').trim();

  return result;
}

// Utility to fix markdown indentation for sub-lists
export function fixMarkdownIndentation(markdown: string): string {
  return markdown
    .replace(/(\d+\. .*\n)([*-] )/g, (match, p1, p2) => {
      return p1 + '    ' + p2;
    })
    .replace(/(\n)([*-] )/g, (match, p1, p2) => {
      return p1 + (p1.match(/\d+\./) ? '    ' : '') + p2;
    });
}

// Utility to sanitize and prepare HTML content for ReactMarkdown with rehype-raw
export function sanitizeHtmlContent(content: string): string {
  // Ensure HTML tags are properly formatted
  return content
    .replace(/<br\s*\/?>/gi, '<br />') // Normalize br tags
    .replace(/<([^>]+)>/g, (match) => {
      // Ensure all HTML tags are properly closed and formatted
      return match.toLowerCase();
    });
}

// Utility to strip markdown syntax for plain text preview
export function stripMarkdown(markdown: string): string {
  return markdown
    // Remove headers
    .replace(/^#{1,6}\s+/gm, '')
    // Remove bold/italic
    .replace(/(\*\*|__)(.*?)\1/g, '$2')
    .replace(/(\*|_)(.*?)\1/g, '$2')
    // Remove links but keep text
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    // Remove images
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1')
    // Remove code blocks
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`([^`]+)`/g, '$1')
    // Remove blockquotes
    .replace(/^\s*>\s+/gm, '')
    // Remove horizontal rules
    .replace(/^(-{3,}|\*{3,}|_{3,})$/gm, '')
    // Remove list markers
    .replace(/^\s*[-*+]\s+/gm, '')
    .replace(/^\s*\d+\.\s+/gm, '')
    // Remove HTML tags
    .replace(/<[^>]+>/g, '')
    // Remove extra whitespace
    .replace(/\n{2,}/g, ' ')
    .replace(/\s{2,}/g, ' ')
    .trim();
}
