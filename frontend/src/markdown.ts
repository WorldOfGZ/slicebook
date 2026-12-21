import DOMPurify from 'dompurify';
import MarkdownIt from 'markdown-it';

// No HTML in notes, and only links that open a page or a message.
const markdown = new MarkdownIt({ html: false, linkify: true, breaks: true });
markdown.validateLink = (url) => /^(https?:|mailto:)/i.test(url);

markdown.core.ruler.push('slicebook', ({ tokens }) => {
  for (const token of tokens) {
    if (token.type.startsWith('heading_')) {
      // Under the title of the note, itself under the one of the project.
      token.tag = `h${Math.min(6, Number(token.tag.slice(1)) + 3)}`;
    }
    for (const child of token.children ?? []) {
      if (child.type === 'link_open') {
        child.attrSet('target', '_blank');
        child.attrSet('rel', 'noopener noreferrer');
      }
    }
  }
});

/** A picture from another site would tell it who reads the note: it stays a link. */
markdown.renderer.rules.image = (tokens, index) => {
  const { content, attrs } = tokens[index] ?? { content: '', attrs: null };
  const address = markdown.utils.escapeHtml(new Map(attrs).get('src')?.toString() ?? '');
  const text = markdown.utils.escapeHtml(content) || address;
  return `<a href="${address}" target="_blank" rel="noopener noreferrer">${text}</a>`;
};

/** The content of a note, ready to be added to the page. */
export function render(text: string): DocumentFragment {
  const clean = DOMPurify.sanitize(markdown.render(text), {
    RETURN_DOM_FRAGMENT: true,
    ADD_ATTR: ['target'],
    FORBID_TAGS: ['img', 'style', 'form', 'input'],
  });
  return clean ?? document.createDocumentFragment();
}
