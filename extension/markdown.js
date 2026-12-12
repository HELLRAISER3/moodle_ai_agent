// A small, safe Markdown subset: parsing produces plain data and the UI turns it
// into DOM text nodes, so model output can never inject HTML.

const INLINE = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|(?<![\w*])\*[^*\s][^*\n]*\*(?![\w*]))/g;

export function parseInline(text) {
  const out = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    const token = match[0];
    if (match.index > last) out.push({ t: "text", v: text.slice(last, match.index) });
    if (token.startsWith("**")) out.push({ t: "b", v: token.slice(2, -2) });
    else if (token.startsWith("`")) out.push({ t: "code", v: token.slice(1, -1) });
    else if (token.startsWith("[")) {
      const split = token.indexOf("](");
      out.push({ t: "a", v: token.slice(1, split), href: token.slice(split + 2, -1) });
    } else out.push({ t: "i", v: token.slice(1, -1) });
    last = match.index + token.length;
  }
  if (last < text.length) out.push({ t: "text", v: text.slice(last) });
  return out;
}

const HEADING = /^(#{1,4})\s+(.*)$/;
const LIST_ITEM = /^(\s*)([-*•]|\d+[.)])\s+(.*)$/;

export function parseBlocks(source) {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (/^```/.test(line)) {
      const code = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
      i++; // closing fence (or end of text for an unfinished block)
      blocks.push({ t: "code", v: code.join("\n") });
    } else if (!line.trim()) {
      i++;
    } else if (HEADING.test(line)) {
      const [, hashes, text] = line.match(HEADING);
      blocks.push({ t: "h", level: hashes.length, inline: parseInline(text) });
      i++;
    } else if (LIST_ITEM.test(line)) {
      const items = [];
      const ordered = /\d/.test(line.match(LIST_ITEM)[2]);
      while (i < lines.length && LIST_ITEM.test(lines[i])) {
        const [, indent, marker, text] = lines[i].match(LIST_ITEM);
        items.push({ depth: Math.min(Math.floor(indent.length / 2), 3), ordered: /\d/.test(marker), inline: parseInline(text) });
        i++;
      }
      blocks.push({ t: "list", ordered, items });
    } else {
      const text = [];
      while (
        i < lines.length && lines[i].trim() &&
        !/^```/.test(lines[i]) && !HEADING.test(lines[i]) && !LIST_ITEM.test(lines[i])
      ) text.push(lines[i++]);
      blocks.push({ t: "p", inline: parseInline(text.join("\n")) });
    }
  }
  return blocks;
}
