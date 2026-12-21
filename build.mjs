#!/usr/bin/env node
// Renders osc508.md to dist/, the content of the gh-pages branch. No dependencies.
// To publish, commit, run ./publish.sh, then git push origin main gh-pages.
// It stops if a link or a § reference points to a section that doesn't exist.
// The stylesheet and icons come from the website, osc508/osc508.github.io, and
// the header is a copy of the website's, so change both together.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const at = (p) => new URL(p, import.meta.url);
const source = readFileSync(at("osc508.md"), "utf8");

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
// Same anchors as GitHub, so links inside the Markdown work in both places.
const slug = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, "").replace(/\s/g, "-");

const lines = source.split("\n");
const headings = [];
let fenced = false;
for (const line of lines) {
  if (line.startsWith("```")) fenced = !fenced;
  const h = !fenced && /^(#{1,6}) (.+)$/.exec(line);
  if (h) headings.push({ level: h[1].length, text: h[2].trim(), id: slug(h[2].trim()) });
}
const ids = new Set(headings.map((h) => h.id));
if (ids.size !== headings.length) throw new Error("Two headings share an anchor");
const sections = new Map(headings.flatMap((h) => {
  const n = /^(\d+(?:\.\d+)?)\.? /.exec(h.text);
  return n ? [[n[1], h.id]] : [];
}));

// Older changelog entries cite the numbering of their own revision, so their
// § references are left as plain text rather than linked and checked.
let linkRefs = true;
let revisions = 0;

function inline(text) {
  const kept = [];
  const keep = (html) => `\u0000${kept.push(html) - 1}\u0000`;
  let s = text.replace(/`([^`]+)`/g, (_, c) => keep(`<code>${esc(c)}</code>`));
  s = esc(s);
  s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
    if (href.startsWith("#") && !ids.has(href.slice(1))) throw new Error(`Broken link: ${href}`);
    if (!/^(#|https:\/\/)/.test(href)) throw new Error(`Unexpected link: ${href}`);
    return `${keep(`<a href="${href}">`)}${label}${keep("</a>")}`;
  });
  s = s.replace(/§(\d+(?:\.\d+)?)/g, (ref, n) => {
    if (!linkRefs) return ref;
    if (!sections.has(n)) throw new Error(`Reference to a missing section: ${ref}`);
    return keep(`<a href="#${sections.get(n)}">${ref}</a>`);
  });
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])/g, "<em>$1</em>");
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => kept[i]);
}

const cellsOf = (row) => row.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
const isItem = (l) => /^([-*]|\d+\.) /.test(l);
const startsBlock = (l) => !l.trim() || /^(#{1,6} |```|\||>|---$)/.test(l) || isItem(l);

const out = [];
let section = "";
let alt = "";
for (let i = 0; i < lines.length; ) {
  const line = lines[i];
  if (!line.trim() || line === "---") { i++; continue; }

  // Describes the diagram that follows it. GitHub doesn't show it.
  const described = /^<!-- alt: (.+) -->$/.exec(line);
  if (described) { alt = described[1]; i++; continue; }

  const h = /^(#{1,6}) (.+)$/.exec(line);
  if (h) {
    const [level, text] = [h[1].length, h[2].trim()];
    const id = slug(text);
    section = text;
    linkRefs = true;
    const heading = `<h${level} id="${id}">${inline(text)}</h${level}>`;
    out.push(level === 1 ? heading : `<div class="head h${level}">${heading}<a class="self" href="#${id}" aria-label="Link to ${esc(text.replace(/[`*]/g, ""))}">#</a></div>`);
    i++;
  } else if (line.startsWith("```")) {
    const end = lines.indexOf("```", i + 1);
    if (end < 0) throw new Error(`Unclosed code block at line ${i + 1}`);
    const code = lines.slice(i + 1, end).join("\n");
    const art = /[─│├└◀▶]/.test(code);
    if (art !== Boolean(alt)) throw new Error(`A diagram needs an alt comment before it, and only a diagram: line ${i + 1}`);
    // Code wraps. Diagrams can't, so they scroll.
    out.push(art
      ? `<div class="scroll wide" tabindex="0" role="region" aria-label="Diagram: ${esc(section)}"><pre class="art" role="img" aria-label="${esc(alt)}"><code>${esc(code)}</code></pre></div>`
      : `<pre${code.startsWith("{") ? ' class="json"' : ""}><code>${esc(code)}</code></pre>`);
    alt = "";
    i = end + 1;
  } else if (line.startsWith("|")) {
    const rows = [];
    while (lines[i]?.startsWith("|")) rows.push(cellsOf(lines[i++]));
    const [head, , ...body] = rows;
    const bad = body.find((r) => r.length !== head.length);
    if (bad) throw new Error(`Table row has the wrong number of cells: ${bad.join(" | ")}`);
    const th = head.map((c) => `<th scope="col">${c ? inline(c) : '<span class="vh">Details</span>'}</th>`).join("");
    // The first column names each row, except in the byte reference, where it only gives a direction.
    const key = head[0] === "Direction" ? 1 : 0;
    const trs = body.map((r) => `<tr>${r.map((c, n) => n === key ? `<th scope="row">${inline(c)}</th>` : `<td>${inline(c)}</td>`).join("")}</tr>`).join("\n");
    out.push(`<div class="scroll wide" tabindex="0" role="region" aria-label="Table: ${esc(section)}"><table><thead><tr>${th}</tr></thead><tbody>\n${trs}\n</tbody></table></div>`);
  } else if (line.startsWith(">")) {
    const quoted = [];
    while (lines[i]?.startsWith(">")) quoted.push(lines[i++].replace(/^> ?/, ""));
    const paras = quoted.join("\n").split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
    // A last paragraph that is only a link names the source.
    const source = paras.length > 1 && /^\[[^\]]+\]\([^)\s]+\)$/.test(paras.at(-1)) ? paras.pop() : "";
    const quote = `<blockquote>${paras.map((p) => `<p>${inline(p)}</p>`).join("")}</blockquote>`;
    out.push(source ? `<figure class="quote">${quote}<figcaption>${inline(source)}</figcaption></figure>` : quote);
  } else if (isItem(line)) {
    const tag = /^\d/.test(line) ? "ol" : "ul";
    const items = [];
    while (lines[i] !== undefined && isItem(lines[i]) && /^\d/.test(lines[i]) === (tag === "ol")) {
      let text = lines[i++].replace(/^([-*]|\d+\.) /, "");
      while (lines[i] !== undefined && !startsBlock(lines[i])) text += " " + lines[i++].trim();
      items.push(`<li>${inline(text)}</li>`);
    }
    out.push(`<${tag}>\n${items.join("\n")}\n</${tag}>`);
  } else {
    if (section.startsWith("Appendix C") && /^\*\*\d/.test(line) && ++revisions > 1) linkRefs = false;
    let text = lines[i++];
    while (lines[i] !== undefined && !startsBlock(lines[i])) text += "\n" + lines[i++];
    out.push(`<p>${inline(text)}</p>`);
  }
}

const toc = headings.filter((h) => h.level === 2)
  .map((h) => `<li><a href="#${h.id}">${inline(h.text)}</a></li>`).join("\n");

const title = `${headings[0].text} (draft)`;

const page = `<!doctype html>
<!-- Generated from osc508.md by build.mjs. Edit that file instead. -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="description" content="The draft specification of OSC 508, a protocol for terminal programs to send a semantic tree of their interface to the terminal.">
<meta property="og:title" content="${esc(title)}">
<meta property="og:type" content="article">
<meta property="og:url" content="https://osc508.github.io/spec/">
<link rel="icon" href="/assets/tab-icon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="/assets/tab-icon.svg" sizes="any" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/touch-icon.png">
<link rel="stylesheet" href="/assets/site.css?v=4">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="wrap bar">
  <a class="brand" href="/"><img src="/assets/logo.svg" alt="" width="33" height="27">OSC 508</a>
  <nav aria-label="Site"><ul>
    <li><a href="/spec/" aria-current="page">Spec</a></li>
    <li><a href="https://github.com/osc508">GitHub</a></li>
  </ul></nav>
</header>
<div class="wrap spec">
<nav class="toc" aria-label="Contents"><details open><summary>Contents</summary><ul>
${toc}
</ul></details></nav>
<main id="main" class="doc">
${out.join("\n")}
</main>
</div>
<footer><div class="wrap"><p><a href="/spec/osc508.md">This document as Markdown</a></p></div></footer>
<script type="module" src="/spec/spec.js"></script>
</body>
</html>
`;

mkdirSync(at("dist/"), { recursive: true });
writeFileSync(at("dist/index.html"), page);
writeFileSync(at("dist/.nojekyll"), "");
for (const file of ["osc508.md", "spec.js"]) copyFileSync(at(file), at(`dist/${file}`));
console.log(`Wrote dist/ (${headings.length} headings)`);
