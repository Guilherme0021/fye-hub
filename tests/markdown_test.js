const test = require('node:test');
const assert = require('node:assert/strict');
const window = {};
require('node:vm').runInNewContext(require('node:fs').readFileSync(
  require.resolve('../hub/web/markdown.js'), 'utf8'), {window});
const md = window.markdownSafe;

test('blocos e formatação', () => {
  assert.equal(md('# **Olá**\r\n---\n- a\n- b\n1. c'),
    '<h1><strong>Olá</strong></h1><hr><ul><li>a</li><li>b</li></ul><ol><li>c</li></ol>');
  assert.equal(md('|a|b|\n|---|:---:|\n|1|2|'),
    '<table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>');
  assert.equal(md('```html\n<b>**x**\n```'), '<pre><code>&lt;b&gt;**x**</code></pre>');
  assert.match(md('[site](https://example.org/a?b=1&c=2)'), /&amp;c=2".*noopener noreferrer/);
});
test('arquivos nas duas rotas', () => {
  for (const root of ['/fyehub/api/studio/a-b/files/', '/fyehub/api/delivery/42/']) {
    for (const [ext, tag] of [['png','img'],['mp4','video'],['mp3','audio'],['pdf','a']])
      assert.ok(md('![x]('+root+'sub/a%20b.'+ext+')').includes('<'+tag+' '));
    assert.match(md('[x]('+root+'a.zip)'), / download>/);
  }
});
test('HTML, atributos e esquemas inseguros', () => {
  for (const url of ['javascript:alert(1)', 'data:text/html,x','//example.org','https://a/" onclick="x'])
    assert.doesNotMatch(md('[x]('+url+')'), /href=/);
  assert.doesNotMatch(md('# <script>\n**<svg>**\n- <img>\n|a|\n|---|\n|<iframe>|'), /<(script|svg|img|iframe)/);
  assert.match(md('![" onerror="x](/fyehub/api/delivery/a/a.png)'), /alt="&quot; onerror=&quot;x"/);
  assert.doesNotMatch(md('![x](https://example.org/a.png)'), /src=|href=/);
});
test('isolamento de caminhos', () => {
  for (const part of ['../','%2e%2e/','%252e%252e/','a%2f','a\\','/','x?','x#','x%00'])
    assert.doesNotMatch(md('![x](/fyehub/api/delivery/a/'+part+'x.png)'), /src=|href=/);
  for (const path of ['studio/a/x.png','delivery/../x.png','delivery/a/','other/a/x.png'])
    assert.doesNotMatch(md('[x](/fyehub/api/'+path+')'), /href=/);
});
