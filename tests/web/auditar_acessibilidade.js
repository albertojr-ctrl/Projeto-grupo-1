// auditar_acessibilidade.js -----------------------------------------------
// Auditoria WCAG 2.2 do app com axe-core e Lighthouse, tela por tela
// (critério do épico "Acessibilidade e rigor visual" do backlog).
//
//   cd tests/web && npm install && npx playwright install chromium && node auditar_acessibilidade.js
//
// Serve uma cópia do app num servidor local, com as bibliotecas Vega do
// node_modules no lugar da CDN (as mesmas versões), para o mapa desenhar sem
// internet. Grava em docs/acessibilidade/: axe.json, lighthouse-<tela>.html e
// resumo.md.
const { chromium } = require("playwright");
const { AxeBuilder } = require("@axe-core/playwright");
const http = require("http"), fs = require("fs"), path = require("path");

const RAIZ = path.resolve(__dirname, "..", "..");
const SAIDA = path.join(RAIZ, "docs", "acessibilidade");
const TELAS = ["painel", "mapa", "distancia", "eficacia", "cadastro", "qualidade"];
const LIBS = {
  "/vega.min.js": "vega/build/vega.min.js",
  "/vega-lite.min.js": "vega-lite/build/vega-lite.min.js",
  "/vega-embed.min.js": "vega-embed/build/vega-embed.min.js",
};

let html = fs.readFileSync(path.join(RAIZ, "data", "processed", "miravec_app.html"), "utf8")
  .replace(/https:\/\/cdn\.jsdelivr\.net\/npm\/vega@[^"]+/, "/vega.min.js")
  .replace(/https:\/\/cdn\.jsdelivr\.net\/npm\/vega-lite@[^"]+/, "/vega-lite.min.js")
  .replace(/https:\/\/cdn\.jsdelivr\.net\/npm\/vega-embed@[^"]+/, "/vega-embed.min.js");
const servidor = http.createServer((req, res) => {
  const u = req.url.split("?")[0];
  if (LIBS[u]) { res.writeHead(200, { "content-type": "application/javascript" }); return res.end(fs.readFileSync(path.join(__dirname, "node_modules", LIBS[u]))); }
  if (u === "/" || u === "/index.html") { res.writeHead(200, { "content-type": "text/html; charset=utf-8" }); return res.end(html); }
  res.writeHead(404); res.end();
});

(async () => {
  fs.mkdirSync(SAIDA, { recursive: true });
  await new Promise((r) => servidor.listen(8765, r));
  const base = "http://localhost:8765/";

  // 1. axe-core, regras WCAG 2.0, 2.1 e 2.2 nos níveis A e AA
  const b = await chromium.launch();
  const axe = {};
  for (const tema of ["light", "dark"]) {
    const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: tema });
    const p = await ctx.newPage();
    for (const t of TELAS) {
      await p.goto(base + "#" + t); await p.waitForTimeout(t === "mapa" ? 2500 : 600);
      const r = await new AxeBuilder({ page: p }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
      axe[`${t} (${tema === "light" ? "claro" : "escuro"})`] = {
        violacoes: r.violations.map((v) => ({ regra: v.id, impacto: v.impact, descricao: v.help, ocorrencias: v.nodes.length,
          exemplos: v.nodes.slice(0, 3).map((n) => n.target.join(" ")) })),
        regras_aprovadas: r.passes.length };
    }
    await ctx.close();
  }
  await b.close();
  fs.writeFileSync(path.join(SAIDA, "axe.json"), JSON.stringify(axe, null, 2));

  // 2. Lighthouse, categoria acessibilidade, em cada tela
  const { default: lighthouse } = await import("lighthouse");
  const chromeLauncher = await import("chrome-launcher");
  const chrome = await chromeLauncher.launch({ chromePath: chromium.executablePath(), chromeFlags: ["--headless=new", "--no-sandbox"] });
  const lh = {};
  for (const t of TELAS) {
    const r = await lighthouse(base + "#" + t, { port: chrome.port, onlyCategories: ["accessibility"], output: "html", logLevel: "error" },
      { extends: "lighthouse:default", settings: { formFactor: "desktop", screenEmulation: { mobile: false, width: 1440, height: 900, deviceScaleFactor: 1, disabled: false } } });
    fs.writeFileSync(path.join(SAIDA, `lighthouse-${t}.html`), r.report);
    const falhas = Object.values(r.lhr.audits).filter((a) => a.score === 0 && a.scoreDisplayMode === "binary").map((a) => a.id);
    lh[t] = { nota: Math.round(100 * r.lhr.categories.accessibility.score), falhas };
  }
  await chrome.kill();
  servidor.close();

  // 3. Resumo
  const linhas = ["# Auditoria de acessibilidade do app MIRAVEC", "",
    `Gerado por \`tests/web/auditar_acessibilidade.js\` em ${new Date().toISOString().slice(0, 10)}.`, "",
    "## axe-core (WCAG 2.2, níveis A e AA)", "", "| Tela (tema) | Violações | Regras aprovadas |", "|---|---|---|"];
  for (const [k, v] of Object.entries(axe)) {
    linhas.push(`| ${k} | ${v.violacoes.length ? v.violacoes.map((x) => `${x.regra} (${x.impacto}, ${x.ocorrencias}×)`).join("; ") : "nenhuma"} | ${v.regras_aprovadas} |`);
  }
  linhas.push("", "## Lighthouse (acessibilidade, desktop)", "", "| Tela | Nota | Auditorias reprovadas |", "|---|---|---|");
  for (const [k, v] of Object.entries(lh)) linhas.push(`| ${k} | ${v.nota} | ${v.falhas.length ? v.falhas.join(", ") : "nenhuma"} |`);
  linhas.push("", "Relatórios completos: `axe.json` e `lighthouse-<tela>.html` nesta pasta. Ferramentas automáticas pegam",
    "cerca de um terço dos problemas de acessibilidade; a navegação por teclado e o teste com usuário estão em `../acessibilidade.md`.");
  fs.writeFileSync(path.join(SAIDA, "resumo.md"), linhas.join("\n") + "\n");
  console.log(linhas.join("\n"));
})();
