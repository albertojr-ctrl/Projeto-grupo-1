// validar_vegalite.js -----------------------------------------------------
// Valida a especificação do mapa contra o schema oficial do Vega-Lite 5
// (critério do épico "Página web" do backlog).
//
//   cd tests/web && npm install && node validar_vegalite.js
//
// Abre o app gerado, pega a especificação que ele montou (window.__specMapa)
// e valida com o ajv. Grava o resultado em tests/web/validacao_vegalite.txt.
const { chromium } = require("playwright");
const Ajv = require("ajv");
const fs = require("fs"), path = require("path");

const RAIZ = path.resolve(__dirname, "..", "..");
const APP = path.join(RAIZ, "data", "processed", "miravec_app.html");
const NM = path.join(__dirname, "node_modules");
const LOCAL = {
  "vega@5.30.0/build/vega.min.js": "vega/build/vega.min.js",
  "vega-lite@5.21.0/build/vega-lite.min.js": "vega-lite/build/vega-lite.min.js",
  "vega-embed@6.26.0/build/vega-embed.min.js": "vega-embed/build/vega-embed.min.js",
};

(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  // As mesmas versões da CDN, servidas do node_modules: o teste roda sem internet.
  await p.route("https://cdn.jsdelivr.net/npm/**", (r) => {
    const k = Object.keys(LOCAL).find((k) => r.request().url().endsWith(k));
    return k ? r.fulfill({ body: fs.readFileSync(path.join(NM, LOCAL[k])), contentType: "application/javascript" }) : r.abort();
  });
  await p.goto("file://" + APP + "#mapa");
  await p.waitForFunction(() => window.__specMapa, null, { timeout: 15000 });
  const variantes = {};
  variantes["padrão"] = await p.evaluate(() => window.__specMapa);
  await p.click("#c-pri"); await p.waitForTimeout(300);
  variantes["só pontos quentes"] = await p.evaluate(() => window.__specMapa);
  await p.selectOption("#ds", "6"); await p.waitForTimeout(300);
  variantes["DS VI"] = await p.evaluate(() => window.__specMapa);
  await b.close();

  const schema = require("vega-lite/build/vega-lite-schema.json");
  const ajv = new Ajv({ allErrors: true, strict: false, allowUnionTypes: true });
  ajv.addFormat("color-hex", true); ajv.addFormat("uri", true); ajv.addFormat("uri-reference", true);
  const validar = ajv.compile(schema);
  const linhas = [`Validação contra o schema do Vega-Lite ${require("vega-lite/package.json").version}`, `Data: ${new Date().toISOString().slice(0, 10)}`, ""];
  let ok = true;
  for (const [nome, spec] of Object.entries(variantes)) {
    const valido = validar(spec);
    ok = ok && valido;
    linhas.push(`${nome}: ${valido ? "VÁLIDA" : "INVÁLIDA"} (${spec.layer.length} camadas)`);
    if (!valido) linhas.push(...validar.errors.slice(0, 10).map((e) => `  ${e.instancePath} ${e.message}`));
  }
  fs.writeFileSync(path.join(__dirname, "validacao_vegalite.txt"), linhas.join("\n") + "\n");
  console.log(linhas.join("\n"));
  process.exit(ok ? 0 : 1);
})();
