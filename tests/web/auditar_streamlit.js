// auditar_streamlit.js ----------------------------------------------------
// Auditoria WCAG 2.2 do app Streamlit com axe-core, tela por tela e perfil por
// perfil (critério "WCAG 2.2 auditado" do A2.4 e do épico de acessibilidade).
//
//   1. suba o app:   streamlit run streamlit_app.py      (ou docker compose up app)
//   2. rode:         cd tests/web && npm install && node auditar_streamlit.js
//      outro endereço: MIRAVEC_URL=https://...streamlit.app node auditar_streamlit.js
//
// Entra pelos três botões do modo visitante (gestor, gerente do DS VI, agente de
// Boa Viagem; a tela Usuários só existe para quem tem conta), abre cada tela do menu e roda o axe com as regras WCAG 2.0, 2.1 e
// 2.2 nos níveis A e AA. Grava em docs/acessibilidade/streamlit/: axe.json e
// resumo.md. Sai com código 1 se houver violação séria ou crítica.
const { chromium } = require("playwright");
const { AxeBuilder } = require("@axe-core/playwright");
const fs = require("fs"), path = require("path");

const URL_APP = process.env.MIRAVEC_URL || "http://localhost:8501/";
const SAIDA = path.resolve(__dirname, "..", "..", "docs", "acessibilidade", "streamlit");
const PERFIS = { Gestor: "gestor", Gerente: "gerente do DS VI", Agente: "agente de Boa Viagem" };
const REGRAS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const espera = (ms) => new Promise((r) => setTimeout(r, ms));
// o AxeBuilder exige página criada a partir de um contexto, não direto do navegador
const novaPagina = async (nav) => (await nav.newContext({ viewport: { width: 1440, height: 900 } })).newPage();

async function auditar(pagina, rotulo, resultados) {
  // espera o Streamlit terminar de rodar o script da tela
  await pagina.waitForFunction(() => !document.querySelector('[data-testid="stStatusWidget"]'), null, { timeout: 60000 })
    .catch(() => {});
  await espera(2500);
  const r = await new AxeBuilder({ page: pagina }).withTags(REGRAS).analyze();
  resultados.push({
    tela: rotulo,
    violacoes: r.violations.map((v) => ({
      regra: v.id, impacto: v.impact, descricao: v.help, ajuda: v.helpUrl,
      ocorrencias: v.nodes.length, exemplos: v.nodes.slice(0, 3).map((n) => n.target.join(" ")),
    })),
    aprovadas: r.passes.length,
  });
  const n = r.violations.reduce((s, v) => s + v.nodes.length, 0);
  console.log(`${n ? "VIOLA" : "ok   "} ${rotulo}${n ? ` (${r.violations.map((v) => v.id).join(", ")})` : ""}`);
}

(async () => {
  fs.mkdirSync(SAIDA, { recursive: true });
  const nav = await chromium.launch();
  const resultados = [];

  const login = await novaPagina(nav);
  await login.goto(URL_APP, { waitUntil: "networkidle", timeout: 90000 });
  await auditar(login, "Login", resultados);
  await login.close();

  for (const [botao, nome] of Object.entries(PERFIS)) {
    const pg = await novaPagina(nav);
    await pg.goto(URL_APP, { waitUntil: "networkidle", timeout: 90000 });
    await espera(4000);
    await pg.getByRole("button", { name: new RegExp("^" + botao) }).first().click();
    await espera(8000);
    // o texto do link traz o nome do ícone Material antes do rótulo ("dashboard\nVisão geral"):
    // clica pelo índice e usa só a última linha como nome da tela
    const links = pg.locator('[data-testid="stSidebarNavLink"]');
    const total = await links.count();
    for (let i = 0; i < total; i++) {
      const tela = (await links.nth(i).innerText()).split("\n").map((t) => t.trim()).filter(Boolean).pop();
      await links.nth(i).click();
      await espera(5000);
      await auditar(pg, `${tela} · ${nome}`, resultados);
    }
    await pg.close();
  }
  await nav.close();

  // resumo: cada regra violada, onde e quantas vezes
  const porRegra = {};
  for (const r of resultados) for (const v of r.violacoes) {
    const x = (porRegra[v.regra] ||= { ...v, telas: [], total: 0 });
    x.telas.push(r.tela); x.total += v.ocorrencias;
  }
  const serias = Object.values(porRegra).filter((v) => ["serious", "critical"].includes(v.impacto));
  const linhas = [
    "# Auditoria de acessibilidade do app Streamlit (axe-core)", "",
    `Gerado por \`tests/web/auditar_streamlit.js\` em ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC, ` +
    `contra ${URL_APP}. Regras WCAG 2.0, 2.1 e 2.2, níveis A e AA (${REGRAS.join(", ")}).`, "",
    `**${resultados.length} telas auditadas** (login + todas as telas do menu nas três perspectivas do modo visitante). ` +
    `**${Object.keys(porRegra).length} regra(s) violada(s)**, ${serias.length} de impacto sério ou crítico.`, "",
    "| Tela | Violações | Regras aprovadas |", "|---|---|---|",
    ...resultados.map((r) => `| ${r.tela} | ${r.violacoes.reduce((s, v) => s + v.ocorrencias, 0)} | ${r.aprovadas} |`), "",
  ];
  if (Object.keys(porRegra).length) {
    linhas.push("## Regras violadas", "", "| Regra | Impacto | O que é | Ocorrências | Exemplo |", "|---|---|---|---|---|");
    for (const v of Object.values(porRegra))
      linhas.push(`| [${v.regra}](${v.ajuda}) | ${v.impacto} | ${v.descricao} | ${v.total} em ${v.telas.length} tela(s) | \`${v.exemplos[0] || ""}\` |`);
    linhas.push("");
  }
  linhas.push("Ferramentas automáticas pegam só parte dos problemas: contraste das cores do mapa (desenhado em",
              "WebGL) e navegação por teclado são conferidos à parte, em `docs/acessibilidade.md`.");
  fs.writeFileSync(path.join(SAIDA, "axe.json"), JSON.stringify(resultados, null, 2));
  fs.writeFileSync(path.join(SAIDA, "resumo.md"), linhas.join("\n") + "\n");
  console.log(`\n${resultados.length} telas, ${Object.keys(porRegra).length} regra(s) violada(s), ${serias.length} séria(s) ou crítica(s).`);
  console.log(`Gravado em ${path.relative(process.cwd(), SAIDA)}/`);
  process.exit(serias.length ? 1 : 0);
})();
