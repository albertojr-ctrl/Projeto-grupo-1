# O app com login (`src/app/`)

O produto que a GEVACZ usa. Cada pessoa entra com e-mail e senha e vê só as tarefas do seu
perfil, no seu recorte do território. Feito em Python com Streamlit: a página roda no
servidor, então o navegador de um agente nunca recebe dados de outro distrito.

```bash
pip install -r requirements.txt
python src/app/criar_usuarios.py --demo        # ou --gestor email "Nome"
streamlit run streamlit_app.py                 # rodar da raiz do projeto
```

No Windows, `scripts/abrir_app.bat` faz os três passos.

---

## 1. Arquivos

| Arquivo | Responsabilidade |
|---|---|
| `src/app/miravec_app.py` | Telas: login, troca de senha, menu por perfil e as páginas |
| `src/app/auth.py` | Senhas, login, bloqueio, perfis, páginas por perfil e cota diária do Assistente IA |
| `src/app/dados.py` | Lê o resultado do pipeline e aplica o recorte do perfil |
| `src/app/armazenamento.py` | Banco do app: Neon (com `.env.local` ou `st.secrets`) ou SQLite local |
| `src/app/preparo.py` | Gera `data/processed/miravec.sqlite` a partir do Neon quando o app sobe sem ele |
| `src/app/criar_usuarios.py` | Cria o primeiro gestor ou as contas de demonstração |
| `.streamlit/config.toml` | Tema escuro (paleta WCAG 2.2 do projeto) e barra de ferramentas mínima |
| `tests/app/test_auth.py`, `test_preparo.py` | Testes de autenticação, perfis, recorte (inclusive auditoria), cota IA e preparo do Neon |

## 2. Perfis

| Perfil (`perfil`) | Recorte | Páginas (`PAGINAS_POR_PERFIL`) |
|---|---|---|
| Gestor da GEVACZ (`gestor`) | Recife inteiro | Visão geral, Mapa, Distância e ovos, Onde instalar, Eficácia das EDLs, Cadastro de EDLs, Contexto, Conferir na origem, Qualidade dos dados, Assistente IA, Usuários, Minha conta |
| Gerente de distrito (`gerente_ds`) | O seu DS (`ds`) | Visão geral, Mapa, Distância e ovos, Onde instalar, Eficácia das EDLs, Cadastro de EDLs, Contexto, Conferir na origem, Qualidade dos dados, Assistente IA, Minha conta |
| Agente de campo (`agente`) | Os seus bairros (`bairros`) | Minha área, Mapa, Cadastro de EDLs, Conferir na origem, Assistente IA, Minha conta |

O menu é montado com `st.navigation` só com as páginas do perfil: uma página que não é do
perfil não existe para aquela sessão. A página de usuários ainda confere o perfil de novo
(`auth.pode_ver`).

## 3. Páginas

| Página | O que mostra | De onde vem |
|---|---|---|
| **Visão geral** | IDO do último mês completo contra o mesmo mês do ano anterior; pontos quentes sem EDL; pendências abertas; armadilhas sem leitura no último ciclo; IDO e IPO por ciclo, de 2024 a 2026 | `leituras`, `prioridade_bairros`, `pendencias_leituras` + `miravec_conferencias`, `indices_ciclo_ds` |
| **Mapa** | Armadilhas coloridas pela faixa do IDO (quartis dos últimos 90 dias), EDLs ativas, contorno nos pontos quentes sem EDL; ou o mapa de calor em células de 500 m. Contorno dos bairros por baixo | `pontos_mapa`, `grade_calor`, `mapa/bairros.geojson` |
| **Distância e ovos** | IPO e IDO por faixa de distância até a EDL mais próxima | `cobertura`, `leituras` |
| **Onde instalar** | Bairros com pontos quentes sem EDL, em ordem; baixa em CSV | `prioridade_bairros` |
| **Eficácia das EDLs** | Efeito das EDLs no IDO (diferença em diferenças) com o intervalo de 95%; teste de falsificação por raio; teste placebo; o efeito de cada data de instalação. Sempre do Recife inteiro (ver seção 6) | `eficacia_resumo`, `eficacia_sensibilidade`, `eficacia_placebo`, `eficacia_coortes` |
| **Cadastro de EDLs** | Locais com estação instalada no recorte (sem logradouro); baixa em CSV | `pontos_edl` |
| **Contexto** | IDO por semana no recorte, ao lado dos casos de dengue e da chuva do Recife; chuva prevista; correlação por defasagem; bairros com população (armadilhas e EDLs por 10 mil hab.). Aparece vazia até as fontes externas serem baixadas | `leituras`, `contexto_semana`, `contexto_defasagem`, `contexto_bairro`, `clima_dia`, `fontes_externas` |
| **Minha área** | Cada armadilha dos bairros do agente: último ciclo, situação, ovos, faixa do IDO, se é ponto quente sem EDL, link do mapa; baixa em CSV | `leituras`, `pontos_mapa` |
| **Conferir na origem** | Pendências do recorte, com a resposta registrada; formulário para responder | `pendencias_leituras`, `miravec_conferencias` |
| **Qualidade dos dados** | As verificações da última execução do pipeline; quantos valores o tratamento alterou, por tipo, com exemplos (original, tratado e regra) só do recorte; o dicionário das tabelas, que baixa em CSV | `verificacoes`, `auditoria_*`, `catalogo` |
| **Assistente IA** | Pergunta em português que vira SQL (DeepSeek), só de leitura, sobre o recorte do usuário (com limite diário configurável por `MIRAVEC_IA_LIMITE_DIA`); o gestor pode consultar o Neon por `NEON_LEITURA`. Detalhes em `docs/mcp-agente.md` | `miravec.sqlite`, ou Neon com `NEON_LEITURA` |
| **Usuários** | Lista; criar conta com senha provisória; redefinir senha; desativar e reativar | `miravec_usuarios` |
| **Minha conta** | Dados do usuário e troca de senha | `miravec_usuarios` |

O app **não recalcula índice nenhum**: tudo vem de `data/processed/miravec.sqlite`, gravado
pelo pipeline (`python main.py`); no máximo soma o que já vem pronto (o IDO do mês, o da semana
e o de cada ciclo no recorte do usuário). Se o pipeline não rodou, a página avisa.

**App publicado (Streamlit Community Cloud):** o `miravec.sqlite` não vai para o GitHub (LGPD), então
o servidor começa sem ele. Com `DATABASE_URL` nos **Secrets**, a primeira visita dispara
`python main.py --fonte neon` em outro processo (`preparo.py`), uma vez só, mesmo com várias pessoas
entrando juntas. Enquanto roda, o topo da página mostra a etapa e as páginas de dados esperam; Usuários
e Minha conta funcionam. Se o pipeline falhar, o gestor vê o fim da saída e um botão **Tentar de novo**.
O passo a passo da publicação está em `docs/COMO-EXECUTAR.md`, Parte 4.

O mapa usa `pydeck` (vem com o Streamlit). O fundo de ruas é o do Carto e precisa de
internet; sem ele, o contorno dos bairros continua orientando.

## 4. Autenticação e limites

| Regra | Onde |
|---|---|
| Senha guardada só como hash bcrypt (custo 12) | `auth.hash_senha` |
| Mesma mensagem e mesmo tempo para e-mail inexistente e senha errada (compara com um hash falso) | `auth.entrar` |
| 5 falhas desde o último sucesso, em 15 minutos, bloqueiam o e-mail | `auth.bloqueado` |
| Senha criada pelo gestor é provisória; troca obrigatória no primeiro acesso | `trocar_senha` na tabela; `tela_trocar_senha` |
| Senha nova: 8+ caracteres, letras e números, diferente da atual | `auth.validar_senha_nova` |
| Perfil e "ativo" relidos do banco a cada interação: desativar vale na hora | `auth.recarregar` |
| Sessão encerrada após 30 minutos sem uso | `INATIVIDADE_S` |
| Modo visitante (`MIRAVEC_DEMO=1`, o padrão): entra por botão, sem conta; não lê nem grava o banco de usuários; `MIRAVEC_DEMO=0` desliga e encerra as sessões de visitante abertas | `auth.entrar_visitante`, `auth.demo_ligado`, `usuario_atual` |
| Visitante não vê a página Usuários, a saída do pipeline nem o Neon no Assistente | `auth.PAGINAS_SO_COM_CONTA`, `auth.paginas`, `_pode_usar_neon` |
| Visitante: respostas em "Conferir na origem" só na sessão; as da equipe aparecem sem e-mail e sem observação | `conferencias(u)`, `pagina_pendencias` |
| Visitante (LGPD): armadilhas e EDLs no centro de um quadrado de ~110 m; sem link do Google Maps nem coordenadas no cadastro; sem exemplos da auditoria de coordenadas e de EDL | `dados.aproximar`, `dados.armadilhas_da_area`, `dados.cadastro_edl`, `dados.auditoria_exemplos` |
| Visitante no Assistente IA: sempre a cópia em memória, sem colunas de coordenada e endereço nem tabelas `auditoria_*` | `BancoRecortadoSQLite`, `banco.coluna_pessoal` |
| Contas `@miravec.demo` criadas por `criar_usuarios.py --demo` não trocam senha nem são desativadas | `auth.eh_demo` |
| Cota diária de perguntas no Assistente IA: 20/dia por conta (`MIRAVEC_IA_LIMITE_DIA`) e 20/dia somando todos os visitantes (`MIRAVEC_IA_LIMITE_VISITANTE`; `0` desliga para visitantes) | `auth.limite_ia`, `auth.uso_ia_hoje`, `auth.registrar_uso_ia` |
| Todo login (sucesso, falha, bloqueio) e pergunta IA fica registrado | `miravec_acessos` |

**Limitações conhecidas:** recarregar a página pede o login de novo (a sessão do Streamlit
vive na conexão); não há "esqueci a senha" por e-mail (o gestor redefine); não há login com a
conta da Prefeitura. O plano para resolver está em `docs/roadmap.md`.

## 5. Tabelas do app

Criadas por `Armazenamento.criar_tabelas()` na primeira execução. Mesmo SQL no Postgres e no
SQLite (só o marcador de parâmetro muda, `?` → `%s`).

| Tabela | Chave | Colunas |
|---|---|---|
| `miravec_usuarios` | `email` | nome, perfil, ds, bairros (separados por `;`), senha_hash, trocar_senha, ativo, criado_em, criado_por, ultimo_login |
| `miravec_acessos` | — | email, quando (UTC, com microssegundos), evento (`sucesso`, `falha`, `bloqueado`, `ia_pergunta`; `sucesso-demo` só em registros antigos). As perguntas dos visitantes contam no e-mail `visitante@miravec.demo`, que não é conta |
| `miravec_conferencias` | `chave` (ano\|ciclo\|armadilha\|motivo) | status, nota, email, quando; a resposta que vale é a mais recente |

Horários em UTC, texto ISO 8601 com microssegundos (a ordem das tentativas no mesmo segundo
importa para o bloqueio).

## 6. Recorte de dados

Uma função só decide o que cada um vê: `dados.recortar(df, usuario)`. Gestor: tudo. Gerente:
`ds == usuario.ds`. Agente: `bairro ∈ usuario.bairros`. Agente sem bairro: nada. Toda função
de `dados.py` que devolve dado de armadilha, leitura, EDL ou bairro passa por ela antes de
devolver.

A auditoria da página Qualidade não tem coluna de bairro. Por isso `dados.auditoria_do_recorte`
recorta o cadastro de EDL pelo DS e as outras tabelas pelas armadilhas com leitura no recorte.
Uma armadilha sem nenhuma leitura fica de fora para quem não é gestor, porque não dá para
saber o distrito dela.

Ficam de fora do recorte, de propósito, só informações do Recife inteiro sem dado de
armadilha:

- a eficácia das EDLs: são poucas coortes, e recortar por distrito deixaria a comparação sem
  poder estatístico;
- as verificações do pipeline;
- o dicionário de dados.

## 7. Como estender

**Página nova:**

1. Escreva `def pagina_x():` em `src/app/miravec_app.py`, lendo dados só por funções de `dados.py`
   que recebam o usuário e chamem `recortar`.
2. Registre em `PAGINAS` (`"x": (pagina_x, "Título", "ícone")`).
3. Inclua `"x"` em `auth.PAGINAS_POR_PERFIL` para os perfis que podem vê-la.
4. Teste em `tests/app/` (perfil que vê, perfil que não vê, recorte).

**Perfil novo** (por exemplo, laboratório): acrescente em `auth.PERFIS`, no `CHECK` de
`ESQUEMA` em `armazenamento.py` (exige migrar a tabela no Neon), em `PAGINAS_POR_PERFIL`, e
defina o recorte em `dados.recortar`.

## 8. Onde os usuários ficam

- Com `DATABASE_URL` (do `.env.local` ou, no app publicado, dos Secrets do Streamlit): no
  Neon. Vale para qualquer computador e para o app hospedado.
- Sem: `data/app/miravec_app.sqlite`. Fora do git e dos zips.

A barra lateral do app mostra qual dos dois está em uso.
