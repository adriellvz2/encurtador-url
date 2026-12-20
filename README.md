# 🔗 Encurtador de URL com Estatísticas

[![CI](https://github.com/adriellvz2/encurtador-url/actions/workflows/ci.yml/badge.svg)](https://github.com/adriellvz2/encurtador-url/actions/workflows/ci.yml)

Encurtador de links full-stack em **Python + FastAPI**: você cria um link
curto (código gerado ou alias personalizado), compartilha, e acompanha os
cliques por dia num gráfico. Com login, expiração de link, ativar/desativar
e proteção contra abuso.

Projeto de portfólio — o quarto da série, depois da
[API de agendamento](https://github.com/adriellvz2/agendamento-api), do
[controle financeiro](https://github.com/adriellvz2/controle-financeiro) e do
[sistema de pedidos](https://github.com/adriellvz2/sistema-pedidos).

## Funcionalidades

- **Conta com JWT** — cadastro, login e perfil (`/me`); senha com hash
  PBKDF2-HMAC-SHA256 da biblioteca padrão do Python.
- **Código curto base62** — 7 caracteres sorteados com `secrets`
  (62⁷ ≈ 3,5 trilhões de combinações), com nova tentativa em caso de
  colisão e unicidade garantida no banco.
- **Alias personalizado** — `meu-link` em vez do código sorteado, com
  validação de formato, duplicado → `409` e palavras reservadas
  (`docs`, `health`, `links`, `login`…) bloqueadas.
- **Validação do destino** — só `http://`/`https://` com host;
  `javascript:`, `data:`, `file:` e afins são rejeitados.
- **Expiração opcional** — o link para de funcionar depois de N dias.
- **Ativar/desativar e trocar o destino** sem mudar o código curto.
- **Estatísticas** — total de cliques, cliques de hoje, último clique e
  série por dia (7 ou 30 dias, com zeros nos dias sem clique), agregada
  no banco.
- **Rate limit** na criação de links (padrão: 30/minuto por usuário) → `429`.
- **Tela em português** servida pela própria API, sem build nem CDN:
  encurtar, copiar, listar, ativar/desativar, excluir e gráfico de barras
  dos cliques por dia.

## Decisões de projeto

- **Redirect `302`, não `301`.** O 301 é permanente e o navegador guarda o
  destino em cache: desativar, expirar ou trocar o destino do link não
  teria efeito para quem já clicou, e os cliques parariam de ser contados.
  Com 302, cada acesso passa pelo servidor — a estatística fica correta e
  o controle do link continua com o dono.
- **Privacidade dos cliques.** Cada clique guarda só o instante (UTC), o
  user-agent e o referrer, truncados. **O IP de quem clicou não é
  guardado** — não é necessário para as estatísticas.
- **Link desativado ou expirado → `410 Gone`**, diferente de código
  inexistente → `404`. Quem clica entende que o link existiu, mas acabou.
- **Rate limit em memória.** Janela deslizante simples por usuário,
  suficiente para um processo. Em produção com várias instâncias, o
  próximo passo é Redis ou o limite do gateway/proxy.
- **Isolamento entre contas.** Link de outro usuário responde `404` em
  leitura, edição, exclusão e estatísticas — não vaza nem a existência.

## Como rodar

### Local (SQLite, sem Docker)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- Tela: http://localhost:8000
- Documentação da API: http://localhost:8000/docs

### Com Docker (API + PostgreSQL)

```bash
docker compose up --build
```

As variáveis de ambiente estão documentadas em [`.env.example`](.env.example).

## Endpoints

| Método | Rota | Descrição | Auth |
| --- | --- | --- | --- |
| `GET` | `/` | Tela do encurtador | — |
| `GET` | `/health` | Saúde da aplicação | — |
| `POST` | `/auth/register` | Criar conta | — |
| `POST` | `/auth/login` | Login (retorna JWT) | — |
| `GET` | `/me` | Perfil do usuário logado | ✅ |
| `POST` | `/links` | Criar link curto | ✅ |
| `GET` | `/links` | Meus links (com total de cliques) | ✅ |
| `GET` | `/links/{id}` | Um link meu | ✅ |
| `PATCH` | `/links/{id}` | Ativar/desativar e/ou trocar destino | ✅ |
| `DELETE` | `/links/{id}` | Excluir link (e seus cliques) | ✅ |
| `GET` | `/links/{id}/stats?days=7` | Estatísticas (`days` = 7 ou 30) | ✅ |
| `GET` | `/{code}` | Redirect público `302` + registro do clique | — |

### Exemplo

```bash
# login
TOKEN=$(curl -s -X POST localhost:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"voce@example.com","password":"senha-segura-123"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# criar link com alias e expiração de 30 dias
curl -X POST localhost:8000/links \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com/pagina-bem-longa","custom_alias":"meu-link","expires_in_days":30}'

# acessar (302 para o destino) e ver as estatísticas
curl -i localhost:8000/meu-link
curl "localhost:8000/links/1/stats?days=7" -H "Authorization: Bearer $TOKEN"
```

## Estrutura

```
app/
  main.py          # FastAPI, frontend em / e redirect /{code} por último
  database.py      # SQLAlchemy (DATABASE_URL; SQLite local, Postgres no Docker)
  models.py        # User, Link, Click
  schemas.py       # Pydantic + validação de URL/alias
  security.py      # PBKDF2 + JWT
  ratelimit.py     # rate limit em memória da criação de links
  routers/
    auth.py        # cadastro, login, /me
    links.py       # CRUD, estatísticas e redirect público
  static/          # index.html, styles.css, app.js (vanilla, sem build)
tests/             # pytest: auth, links, estatísticas
```

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

A suíte cobre autenticação, geração de código, alias válido/duplicado/
reservado/inválido, URL inválida, redirect registrando clique, `404`/`410`,
expiração, desativar/reativar, isolamento entre usuários, estatísticas
(total/hoje/série com zeros), rate limit `429`, `/health` e a página
inicial. O CI do GitHub Actions roda os testes a cada push na `main`.

## Deploy (Vercel + Neon)

A demo roda de graça na [Vercel](https://vercel.com) (plano Hobby, sem
cartão) com o PostgreSQL gratuito do [Neon](https://neon.tech). A Vercel
detecta o FastAPI pelo `requirements.txt` e pelo `app` em `app/main.py`,
rodando a aplicação como função serverless Python — sem build command e
sem arquivo de configuração extra:

1. Crie um projeto no Neon (região `us-east-1`) e copie a connection
   string do banco.
2. Na Vercel, importe este repositório do GitHub (**Add New → Project**)
   e mantenha as configurações padrão detectadas.
3. Antes do deploy, configure as variáveis de ambiente no painel da
   Vercel (**Settings → Environment Variables**):
   - `DATABASE_URL` — a connection string do Neon;
   - `SECRET_KEY` — um valor longo e aleatório, usado para assinar os
     tokens JWT.
   Nenhum dos dois vai para o código.
4. Deploy feito: a cada push na `main`, a Vercel republica sozinha.

> ℹ️ Como a aplicação roda serverless e o banco do Neon hiberna quando
> fica ocioso, o primeiro acesso depois de um tempo parado pode demorar
> alguns segundos a mais — os seguintes são rápidos. O engine do
> SQLAlchemy usa `pool_pre_ping` para reconectar automaticamente.

### Alternativa: Render + Neon

O [`render.yaml`](render.yaml) deste repositório também configura o
deploy como web service gratuito da [Render](https://render.com) com o
mesmo banco do Neon: crie um **Blueprint** a partir do repositório e
cole a connection string na variável `DATABASE_URL` quando a Render
pedir (a `SECRET_KEY` é gerada automaticamente). No plano gratuito, o
serviço hiberna após ~15 minutos sem uso e o primeiro acesso pode
demorar cerca de 1 minuto.

## Roadmap

- Cache de redirect com Redis (código → destino) para links muito acessados
- QR code do link curto
- Domínios personalizados e senha para acessar o link
- Estatísticas por referrer e por dispositivo
- Migrations com Alembic
