(() => {
  'use strict';

  const entities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const escape = text => text.replace(/[&<>"']/g, c => entities[c]);

  function localFile(path) {
    const prefix = /^\/fyehub\/api\/(?:studio\/[\w-]+\/files|delivery\/[\w-]+)\//.exec(path);
    if (!prefix) return false;
    // Only encoded spaces are accepted. No encoded delimiters or second decoding.
    return path.slice(prefix[0].length).split('/').every(part =>
      /^(?:[\p{L}\p{M}\p{N}_.~-]|%20)+$/u.test(part) &&
      !/^\.*$/.test(part.replace(/%20/g, '')));
  }

  function link(raw, media, label, url) {
    const name = escape(label);
    const src = escape(url);
    if (localFile(url)) {
      if (media) {
        if (/\.(png|jpe?g|gif|webp|avif|bmp)$/i.test(url))
          return `<img src="${src}" alt="${name}" loading="lazy">`;
        if (/\.(mp4|webm|mov|m4v|ogv)$/i.test(url))
          return `<video controls preload="none" src="${src}">${name}</video>`;
        if (/\.(mp3|wav|ogg|m4a|flac|aac|opus)$/i.test(url))
          return `<audio controls preload="none" src="${src}">${name}</audio>`;
      }
      return `<a href="${src}" download>${name}</a>`;
    }
    if (!media && /^https?:\/\/[^/\s?#]/i.test(url) && !/[\s\x00-\x1f\x7f<>"'\\]/.test(url))
      return `<a href="${src}" target="_blank" rel="noopener noreferrer">${name}</a>`;
    return escape(raw);
  }

  function inline(text) {
    // Tokenize the original text once. Never parse generated HTML as Markdown.
    const tokens = /(!?)\[([^\[\]]*)\]\(([^()]*)\)|\*\*([^*]+)\*\*|`([^`]+)`/g;
    let html = '', start = 0;
    for (const match of text.matchAll(tokens)) {
      const [raw, media, label, url, bold, code] = match;
      html += escape(text.slice(start, match.index));
      if (bold !== undefined) html += '<strong>' + escape(bold) + '</strong>';
      else if (code !== undefined) html += '<code>' + escape(code) + '</code>';
      else html += link(raw, media, label, url);
      start = match.index + raw.length;
    }
    return html + escape(text.slice(start));
  }

  const cells = line => line.trim().replace(/^\||\|$/g, '').split('|').map(s => s.trim());
  const row = (values, tag) => '<tr>' + values.map(value =>
    `<${tag}>${inline(value)}</${tag}>`).join('') + '</tr>';
  const item = /^\s*([-+*]|\d+\.)\s+(.+)$/;
  const listType = marker => marker.endsWith('.') ? 'ol' : 'ul';
  const rule = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;

  window.markdownSafe = function markdownSafe(text) {
    const lines = String(text ?? '').split(/\r\n?|\n/);
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i++];
      if (!line.trim()) continue;
      const heading = /^(#{1,6})\s+(.+)$/.exec(line);
      const first = item.exec(line);
      if (/^\s*```/.test(line)) {
        const start = i;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) i++;
        out.push('<pre><code>' + escape(lines.slice(start, i).join('\n')) + '</code></pre>');
        i++;
      } else if (heading) {
        const level = heading[1].length;
        out.push(`<h${level}>${inline(heading[2])}</h${level}>`);
      } else if (rule.test(line)) {
        out.push('<hr>');
      } else if (line.includes('|') && lines[i]?.includes('|') &&
                 cells(lines[i]).every(s => /^:?-{3,}:?$/.test(s)) &&
                 cells(line).length === cells(lines[i]).length) {
        i++;
        out.push('<table><thead>', row(cells(line), 'th'), '</thead><tbody>');
        while (i < lines.length && lines[i].includes('|'))
          out.push(row(cells(lines[i++]), 'td'));
        out.push('</tbody></table>');
      } else if (first) {
        const tag = listType(first[1]);
        out.push('<' + tag + '>');
        let entry = first;
        while (entry && listType(entry[1]) === tag) {
          out.push('<li>' + inline(entry[2]) + '</li>');
          entry = i < lines.length && item.exec(lines[i]);
          if (!entry || listType(entry[1]) !== tag) break;
          i++;
        }
        out.push('</' + tag + '>');
      } else {
        out.push('<p>' + inline(line) + '</p>');
      }
    }
    return out.join('');
  };
})();
