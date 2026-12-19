// 계산된 스타일 트리 추출. page.evaluate(script, { props, pseudoProps })로 실행한다.
// 결과 구조는 schema.py의 StyleTree와 같다.
({ props, pseudoProps, budgetMs }) => {
  // budgetMs를 넘기면 멈춘다 (요소가 아주 많은 페이지에서 수집 제한 시간을 지키려고, #113)
  const end = performance.now() + (budgetMs || 30000);
  const SKIP = new Set(["head", "script", "style", "noscript", "template", "meta", "link", "title", "base"]);
  // style은 인라인 스타일을 패치가 덮을 수 없어 속성값을 바꿔야 하는지 판단할 때 쓴다 (#25)
  const ATTR_KEEP = new Set(["id", "class", "role", "href", "src", "alt", "type", "style"]);
  const ATTR_MAX = { style: 4000 };
  const sx = window.scrollX;
  const sy = window.scrollY;
  const round = (v) => Math.round(v * 10) / 10;
  const clean = (s) => s.replace(/\s+/g, " ").trim();

  const idCount = new Map();
  for (const el of document.querySelectorAll("[id]")) idCount.set(el.id, (idCount.get(el.id) || 0) + 1);

  function cssPath(el) {
    if (el === document.documentElement) return "html";
    const parts = [];
    let cur = el;
    while (cur && cur !== document.documentElement) {
      if (cur.id && idCount.get(cur.id) === 1) {
        parts.unshift("#" + CSS.escape(cur.id));
        return parts.join(" > ");
      }
      const tag = cur.localName;
      let idx = 1;
      let same = false;
      for (let s = cur.previousElementSibling; s; s = s.previousElementSibling) if (s.localName === tag) idx++;
      if (idx > 1) same = true;
      else for (let s = cur.nextElementSibling; s; s = s.nextElementSibling) if (s.localName === tag) { same = true; break; }
      parts.unshift(same ? `${CSS.escape(tag)}:nth-of-type(${idx})` : CSS.escape(tag));
      cur = cur.parentElement;
    }
    parts.unshift("html");
    return parts.join(" > ");
  }

  function attrsOf(el) {
    const out = {};
    for (const a of el.attributes) {
      if (ATTR_KEEP.has(a.name) || a.name.startsWith("aria-") || a.name.startsWith("data-aos")) {
        const max = ATTR_MAX[a.name] || 500;
        out[a.name] = a.value.length > max ? a.value.slice(0, max) : a.value;
      }
    }
    return out;
  }

  function ownText(el) {
    let t = "";
    for (const c of el.childNodes) if (c.nodeType === Node.TEXT_NODE) t += c.textContent;
    return clean(t);
  }

  function pseudoOf(el) {
    const out = {};
    for (const which of ["before", "after"]) {
      const ps = getComputedStyle(el, "::" + which);
      const content = ps.getPropertyValue("content");
      if (!content || content === "none" || content === "normal") continue;
      const rec = {};
      for (const p of pseudoProps) rec[p] = ps.getPropertyValue(p);
      out[which] = rec;
    }
    return out;
  }

  const nodes = [];
  function walk(el, parent, depth) {
    if ((nodes.length & 127) === 0 && performance.now() > end) throw new Error("DETELL_TIMEOUT");
    if (SKIP.has(el.localName)) return;
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    const visible = cs.display !== "none" && cs.visibility !== "hidden" && r.width > 0 && r.height > 0;
    const styles = {};
    if (cs.display === "none") {
      styles.display = "none";
    } else {
      for (const p of props) styles[p] = cs.getPropertyValue(p);
    }
    const id = nodes.length;
    nodes.push({
      id,
      parent,
      depth,
      tag: el.localName,
      selector: cssPath(el),
      text: ownText(el),
      bbox: { x: round(r.left + sx), y: round(r.top + sy), w: round(r.width), h: round(r.height) },
      visible,
      attrs: attrsOf(el),
      styles,
      pseudo: cs.display === "none" ? {} : pseudoOf(el),
    });
    for (const child of el.children) walk(child, id, depth + 1);
  }
  walk(document.documentElement, null, 0);

  // :root·html에 선언된 CSS 변수 (shadcn/ui 기본 테마 판정 등)
  const rootCs = getComputedStyle(document.documentElement);
  const rootVars = {};
  const stylesheets = [];
  const ROOT_SEL = /(^|,)\s*(:root|html)\s*(,|$)/;
  function walkRules(rules) {
    for (const rule of rules) {
      if (rule.style && rule.selectorText && ROOT_SEL.test(rule.selectorText)) {
        for (const p of rule.style) if (p.startsWith("--")) rootVars[p] = rootCs.getPropertyValue(p).trim();
      } else if (rule.cssRules) {
        walkRules(rule.cssRules);
      }
    }
  }
  for (const sheet of document.styleSheets) {
    let rules = null;
    try {
      rules = sheet.cssRules;
    } catch (e) {
      rules = null;
    }
    stylesheets.push({ href: sheet.href, readable: rules !== null });
    if (rules) walkRules(rules);
  }

  const seen = new Set();
  const fonts = [];
  for (const f of document.fonts) {
    if (f.status !== "loaded") continue;
    const family = f.family.replace(/^["']|["']$/g, "");
    const key = `${family}|${f.weight}|${f.style}`;
    if (seen.has(key)) continue;
    seen.add(key);
    fonts.push({ family, weight: String(f.weight), style: f.style });
  }

  const de = document.documentElement;
  return {
    page: {
      title: document.title || "",
      lang: de.lang || "",
      doc_width: Math.max(de.scrollWidth, document.body ? document.body.scrollWidth : 0),
      doc_height: Math.max(de.scrollHeight, document.body ? document.body.scrollHeight : 0),
      root_vars: rootVars,
      fonts,
      stylesheets,
    },
    nodes,
  };
}
