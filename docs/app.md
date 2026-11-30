# O app com login (`app/`)

O produto que a GEVACZ usa. Cada pessoa entra com e-mail e senha e vê só as tarefas do seu
perfil, no seu recorte do território. Feito em Python com Streamlit: a página roda no
servidor, então o navegador de um agente nunca recebe dados de outro distrito.

```bash
pip install -r requirements.txt
python app/criar_usuarios.py --demo        # ou --gestor email "Nome"
streamlit run app/miravec_app.py           # rodar da raiz do projeto
```

No Windows, `abrir_app.bat` faz os três passos.

---

## 1. Arquivos

| Arquivo | Responsabilidade |
|---|---|
| `app/miravec_app.py` | Telas: login, troca de senha, menu por perfil e as páginas |
| `app/auth.py` | Senhas, login, bloqueio, perfis e quais páginas cada perfil vê |
| `app/dados.py` | Lê o resultado do pipeline e aplica o recorte do perfil |
| `app/armazenamento.py` | Banco do app: Neon (com `.env.local`) ou SQLite local |
| `app/criar_usuarios.py` | Cria o primeiro gestor ou as contas de demonstração |
| `.streamlit/config.toml` | Tema (paleta do projeto) e barra de ferramentas mínima |
| `tests/app/test_auth.py` | 12 testes: hash, login, bloqueio, troca de senha, perfis, recorte (inclusive do mapa e do contexto) |

## 2. Perfis

| Perfil (`perfil`) | Recorte | Páginas (`PAGINAS_POR_PERFIL`) |
|---|---|---|
| Gestor da GEVACZ (`gestor`) | Recife inteiro | Visão geral, Mapa, Onde instalar, Contexto, Conferir na origem, Usuários, Minha conta |
| Gerente de distrito (`gerente_ds`) | O seu DS (`ds`) | Visão geral, Mapa, Onde instalar, Contexto, Conferir na origem, Minha conta |
| Agente de campo (`agente`) | Os seus bairros (`bairros`) | Minha área, Mapa, Conferir na origem, Minha conta |

O menu é montado com `st.navigation` só com as páginas do perfil: uma página que não é do
perfil não existe para aquela sessão. A página de usuários ainda confere o perfil de novo
(`auth.pode_ver`).

## 3. Páginas

| Página | O que mostra | De onde vem |
|---|---|---|
| **Visão geral** | IDO do último mês completo contra o mesmo mês do ano anterior; pontos quentes sem EDL; pendências abertas; armadilhas sem leitura no último ciclo | `leituras`, `prioridade_bairros`, `pendencias_leituras` + `miravec_conferencias` |
| **Mapa** | Armadilhas coloridas pela faixa do IDO (quartis dos últimos 90 dias), EDLs ativas, contorno nos pontos quentes sem EDL; ou o mapa de calor em células de 500 m. Contorno dos bairros por baixo | `pontos_mapa`, `grade_calor`, `mapa/bairros.geojson` |
| **Onde instalar** | Bairros com pontos quentes sem EDL, em ordem; baixa em CSV | `prioridade_bairros` |
| **Contexto** | IDO por semana no recorte, ao lado dos casos de dengue e da chuva do Recife; chuva prevista; correlação por defasagem; bairros com população (armadilhas e EDLs por 10 mil hab.). Aparece vazia até as fontes externas serem baixadas | `leituras`, `contexto_semana`, `contexto_defasagem`, `contexto_bairro`, `clima_dia`, `fontes_externas` |
| **Minha área** | Cada armadilha dos bairros do agente: último ciclo, situação, ovos, faixa do IDO, se é ponto quente sem EDL, link do mapa; baixa em CSV | `leituras`, `pontos_mapa` |
| **Conferir na origem** | Pendências do recorte, com a resposta registrada; formulário para responder | `pendencias_leituras`, `miravec_conferencias` |
| **Usuários** | Lista; criar conta com senha provisória; redefinir senha; desativar e reativar | `miravec_usuarios` |
| **Minha conta** | Dados do usuário e troca de senha | `miravec_usuarios` |

O app **não recalcula índice nenhum**: tudo vem de `data/processed/miravec.sqlite`, gravado
pelo pipeline (`python -m pipeline`); no máximo soma o que já vem pronto (o IDO do mês e o da
semana no recorte do usuário). Se o pipeline não rodou, a página avisa.

O mapa usa `pydeck` (vem com o Streamlit). O fundo de ruas é o do Carto e precisa de
internet; sem ele, o contorno dos bairros continua orientando.

## 4. Autenticação

| Regra | Onde |
|---|---|
| Senha guardada só como hash bcrypt (custo 12) | `auth.hash_senha` |
| Mesma mensagem e mesmo tempo para e-mail inexistente e senha errada (compara com um hash falso) | `auth.entrar` |
| 5 falhas desde o último sucesso, em 15 minutos, bloqueiam o e-mail | `auth.bloqueado` |
| Senha criada pelo gestor é provisória; troca obrigatória no primeiro acesso | `trocar_senha` na tabela; `tela_trocar_senha` |
| Senha nova: 8+ caracteres, letras e números, diferente da atual | `auth.validar_senha_nova` |
| Perfil e "ativo" relidos do banco a cada interação: desativar vale na hora | `auth.recarregar` |
| Sessão encerrada após 30 minutos sem uso | `INATIVIDADE_S` |
| Todo login (sucesso, falha, bloqueio) fica registrado | `miravec_acessos` |

**Limitações conhecidas:** recarregar a página pede o login de novo (a sessão do Streamlit
vive na conexão); não há "esqueci a senha" por e-mail (o gestor redefine); não há login com a
conta da Prefeitura. O plano para resolver está em `docs/roadmap.md`.

## 5. Tabelas do app

Criadas por `Armazenamento.criar_tabelas()` na primeira execução. Mesmo SQL no Postgres e no
SQLite (só o marcador de parâmetro muda, `?` → `%s`).

| Tabela | Chave | Colunas |
|---|---|---|
| `miravec_usuarios` | `email` | nome, perfil, ds, bairros (separados por `;`), senha_hash, trocar_senha, ativo, criado_em, criado_por, ultimo_login |
| `miravec_acessos` | — | email, quando (UTC, com microssegundos), evento (`sucesso`, `falha`, `bloqueado`) |
| `miravec_conferencias` | `chave` (ano\|ciclo\|armadilha\|motivo) | status, nota, email, quando; a resposta que vale é a mais recente |

Horários em UTC, texto ISO 8601 com microssegundos (a ordem das tentativas no mesmo segundo
importa para o bloqueio).

## 6. Recorte de dados

Uma função só decide o que cada um vê: `dados.recortar(df, usuario)`. Gestor: tudo. Gerente:
`ds == usuario.ds`. Agente: `bairro ∈ usuario.bairros`. Agente sem bairro: nada. Toda função
de `dados.py` passa por ela antes de devolver.

## 7. Como estender

**Página nova:**

1. Escreva `def pagina_x():` em `miravec_app.py`, lendo dados só por funções de `dados.py`
   que recebam o usuário e chamem `recortar`.
2. Registre em `PAGINAS` (`"x": (pagina_x, "Título", "ícone")`).
3. Inclua `"x"` em `auth.PAGINAS_POR_PERFIL` para os perfis que podem vê-la.
4. Teste em `tests/app/` (perfil que vê, perfil que não vê, recorte).

**Perfil novo** (por exemplo, laboratório): acrescente em `auth.PERFIS`, no `CHECK` de
`ESQUEMA` em `armazenamento.py` (exige migrar a tabela no Neon), em `PAGINAS_POR_PERFIL`, e
defina o recorte em `dados.recortar`.

## 8. Onde os usuários ficam

- Com `DATABASE_URL` (do `.env.local`): no Neon. Vale para qualquer computador e para o app
  hospedado.
- Sem: `data/app/miravec_app.sqlite`. Fora do git e dos zips.

A barra lateral do app mostra qual dos dois está em uso.
