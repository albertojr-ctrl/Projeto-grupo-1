// validar_pbir.js -----------------------------------------------------------
// Valida cada JSON do relatorio Power BI (bi/MIRAVEC.Report) contra o schema
// oficial que ele declara em "$schema" (repositorio microsoft/json-schemas).
//
//   git clone --depth 1 https://github.com/microsoft/json-schemas ../../../json-schemas
//   node validar_pbir.js ../../../json-schemas/fabric
//
// Resultado em tests/web/validacao_pbir.txt.

const fs = require("fs");
const path = require("path");
const Ajv = require("ajv");

const pastaSchemas = process.argv[2];
if (!pastaSchemas) { console.error("uso: node validar_pbir.js <pasta json-schemas/fabric>"); process.exit(2); }
const raizRelatorio = path.resolve(__dirname, "..", "..", "bi", "MIRAVEC.Report");

function arquivos(dir, fim) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    return e.isDirectory() ? arquivos(p, fim) : p.endsWith(fim) ? [p] : [];
  });
}

const ajv = new Ajv({ strict: false, allErrors: true });
for (const f of arquivos(pastaSchemas, ".json")) {
  try {
    const s = JSON.parse(fs.readFileSync(f, "utf8"));
    // o $id dos arquivos "-embedded" nem sempre e declarado: usa o caminho no repositorio
    const id = s.$id || "https://developer.microsoft.com/json-schemas/fabric/" +
      path.relative(pastaSchemas, f).split(path.sep).join("/");
    if (!ajv.getSchema(id)) ajv.addSchema(s, id);
  } catch (e) { /* schemas que nao sao JSON valido ficam de fora */ }
}

const linhas = [];
let falhas = 0, total = 0;
for (const f of arquivos(raizRelatorio, ".json")) {
  const doc = JSON.parse(fs.readFileSync(f, "utf8"));
  const rel = path.relative(raizRelatorio, f);
  if (!doc.$schema) { linhas.push(`sem schema  ${rel}`); continue; }
  let validar;
  try { validar = ajv.getSchema(doc.$schema); } catch (e) { linhas.push(`schema nao compila  ${rel}  ${e.message}`); falhas++; continue; }
  if (!validar) { linhas.push(`schema ausente  ${rel}  ${doc.$schema}`); falhas++; continue; }
  total++;
  if (validar(doc)) linhas.push(`ok  ${rel}`);
  else {
    falhas++;
    linhas.push(`ERRO  ${rel}`);
    for (const e of validar.errors.slice(0, 8)) linhas.push(`      ${e.instancePath} ${e.message} ${JSON.stringify(e.params)}`);
  }
}
linhas.push("", `${total} arquivos com schema, ${falhas} com erro`);
fs.writeFileSync(path.join(__dirname, "validacao_pbir.txt"), linhas.join("\n") + "\n");
console.log(linhas.filter((l) => !l.startsWith("ok")).join("\n"));
process.exit(falhas ? 1 : 0);
