import DOMPurify from 'dompurify';

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function formatInline(raw: string): string {
  // 1. Escape HTML first so user/LLM angle brackets are safe
  let out = escapeHtml(raw);

  // 2. Tokenize legal citations [Pasal ... - Hal. X] BEFORE injecting any HTML tags
  //    so Tailwind arbitrary classes like text-[#1C1B18] are NEVER matched by /\[...\]/
  const citationPlaceholders: string[] = [];
  out = out.replace(/\[([^\]]+)\]/g, (_match, inner: string) => {
    const idx = citationPlaceholders.length;
    citationPlaceholders.push(
      `<span class="inline-block rounded bg-[#E6F4F1] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[#094842]">[${inner}]</span>`,
    );
    return `@@CITE_${idx}@@`;
  });

  // 3. Inline code (`code`)
  out = out.replace(
    /`([^`]+)`/g,
    '<code class="rounded bg-[#F2F1EC] px-1.5 py-0.5 font-mono text-xs text-[#1C1B18]">$1</code>',
  );

  // 4. Bold (**text**)
  out = out.replace(
    /\*\*(.+?)\*\*/g,
    '<strong class="font-semibold text-[#1C1B18]">$1</strong>',
  );

  // 5. Italic (*text*)
  out = out.replace(
    /(^|[^*])\*([^*\n]+)\*(?!\*)/g,
    '$1<em class="italic text-[#45433D]">$2</em>',
  );

  // 6. Restore citation pills
  out = out.replace(/@@CITE_(\d+)@@/g, (_m, idxStr: string) => {
    return citationPlaceholders[Number(idxStr)] ?? '';
  });

  return out;
}

/**
 * Converts LLM Markdown responses into clean editorial HTML (headings, bullet/numbered lists,
 * blockquotes, horizontal rules, bold/italic, citation badges) and sanitizes strictly via DOMPurify.
 */
export function renderSanitizedLegalMarkdown(rawText: string): string {
  const lines = rawText.replace(/\r\n/g, '\n').split('\n');
  const htmlParts: string[] = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      htmlParts.push('</ul>');
      inUl = false;
    }
    if (inOl) {
      htmlParts.push('</ol>');
      inOl = false;
    }
  };

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      closeLists();
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      closeLists();
      htmlParts.push('<hr class="my-3 border-t border-[#E5E3DC]" />');
      continue;
    }

    // Headings (##, ###, ####)
    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch && headingMatch[1] && headingMatch[2]) {
      closeLists();
      const level = headingMatch[1].length;
      const content = formatInline(headingMatch[2]);
      if (level <= 2) {
        htmlParts.push(
          `<h3 class="mt-4 mb-1.5 font-semibold text-base text-[#1C1B18]">${content}</h3>`,
        );
      } else {
        htmlParts.push(
          `<h4 class="mt-3.5 mb-1 font-semibold text-sm text-[#0F6B63]">${content}</h4>`,
        );
      }
      continue;
    }

    // Blockquote (> ...)
    const quoteMatch = trimmed.match(/^>\s?(.*)$/);
    if (quoteMatch && quoteMatch[1] !== undefined) {
      closeLists();
      htmlParts.push(
        `<blockquote class="my-2 border-l-3 border-[#0F6B63] bg-[#F2F1EC] px-3 py-2 text-xs leading-relaxed text-[#1C1B18]">${formatInline(quoteMatch[1])}</blockquote>`,
      );
      continue;
    }

    // Unordered list (* item or - item)
    const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
    if (ulMatch && ulMatch[1]) {
      if (inOl) {
        htmlParts.push('</ol>');
        inOl = false;
      }
      if (!inUl) {
        htmlParts.push('<ul class="my-1.5 list-disc space-y-1 pl-5">');
        inUl = true;
      }
      htmlParts.push(`<li>${formatInline(ulMatch[1])}</li>`);
      continue;
    }

    // Ordered list (1. item, 2. item — preserves explicit start number across interrupted paragraphs)
    const olMatch = trimmed.match(/^(\d+)\.\s+(.+)$/);
    if (olMatch && olMatch[1] && olMatch[2]) {
      if (inUl) {
        htmlParts.push('</ul>');
        inUl = false;
      }
      if (!inOl) {
        const startNum = Number(olMatch[1]);
        htmlParts.push(`<ol start="${startNum}" class="my-1.5 list-decimal space-y-1 pl-5">`);
        inOl = true;
      }
      htmlParts.push(`<li>${formatInline(olMatch[2])}</li>`);
      continue;
    }

    // Standard paragraph
    closeLists();
    htmlParts.push(`<p class="my-1.5 leading-relaxed">${formatInline(trimmed)}</p>`);
  }

  closeLists();

  return DOMPurify.sanitize(htmlParts.join(''), {
    ALLOWED_TAGS: [
      'h3',
      'h4',
      'p',
      'ul',
      'ol',
      'li',
      'blockquote',
      'hr',
      'strong',
      'em',
      'code',
      'span',
      'br',
    ],
    ALLOWED_ATTR: ['class', 'start'],
  });
}
