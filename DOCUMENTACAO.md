# Blue Chip Poker Club

Documentação técnica e operacional do site público, painel administrativo e acompanhamento de torneios.

## Visão geral

O projeto é uma aplicação web em Python/FastAPI. A mesma aplicação entrega:

- a landing page pública em `/`;
- o painel administrativo em `/admin`;
- a tela de login em `/admin/login`;
- as APIs usadas pela landing page e pelo painel;
- os arquivos estáticos de CSS, JavaScript e imagens.

O conteúdo editável fica no banco. O painel administra textos, contatos, cards da agenda, cards do restaurante, cards do bar e o acompanhamento manual do torneio. Quando a integração Webpoker está configurada, o torneio aberto mais recente é escolhido automaticamente e os controles manuais ficam somente para leitura.

## Estrutura do projeto

```text
app.py                 Backend FastAPI, autenticação, banco e APIs
index.html             Landing page pública
admin.html             Painel autenticado
login.html             Formulário de login
css/                   Estilos da página pública e do painel
js/                    Comportamento da página pública e do painel
image/                 Logo, fundo e imagens versionadas
uploads/               Imagens locais enviadas pelo painel
data/bluechip.db       Banco SQLite local, criado em tempo de execução
supabase/schema.sql    Esquema inicial para Supabase/PostgreSQL
tests/                 Testes de autenticação e torneio
iniciar.bat            Inicialização no Windows
iniciar.sh             Inicialização no Linux/WSL
```

## Requisitos

- Python 3.10 ou superior.
- `pip` e ambiente virtual.
- PostgreSQL/Supabase somente quando a aplicação for executada com `DATABASE_URL` real.

Instalação:

```bash
python -m venv .venv
source .venv/bin/activate          # Linux/WSL
.venv\Scripts\activate             # Windows PowerShell
python -m pip install -r requirements.txt
```

No Windows, também é possível executar `iniciar.bat`. No Linux/WSL, execute `./iniciar.sh`.

O script escolhe uma porta livre entre 8000 e 8005. Use a URL exibida no terminal. Não abra `index.html` diretamente e não use Live Server: o login e o conteúdo dependem das rotas do FastAPI.

## Variáveis de ambiente

Copie `.env.example` para `.env` em desenvolvimento. O arquivo `.env` nunca deve ser commitado.

```env
ADMIN_USERNAME=admin
ADMIN_PASSWORD=defina-uma-senha-forte
SECRET_KEY=gere-uma-chave-longa-e-aleatoria
COOKIE_SECURE=1

DATABASE_URL=postgresql://...
SUPABASE_URL=https://seu-projeto.supabase.co
SUPABASE_SERVICE_ROLE_KEY=chave-privada-do-backend
SUPABASE_BUCKET=club-media

WEBPOKER_API_URL=https://bluechip.api.pokerweb.com.br/v1
WEBPOKER_API_KEY=chave-privada-da-webpoker
WEBPOKER_POLL_SECONDS=15
```

`ADMIN_USERNAME`, `ADMIN_PASSWORD` e `SECRET_KEY` devem ser definidos no Render. A `SECRET_KEY` precisa permanecer igual entre deploys; se ela mudar, todas as sessões atuais deixam de ser válidas.

`COOKIE_SECURE=1` é recomendado em produção com HTTPS. Em desenvolvimento HTTP, o backend detecta o esquema local e não marca o cookie como Secure.

`SUPABASE_SERVICE_ROLE_KEY` e `WEBPOKER_API_KEY` são segredos de backend. Eles nunca devem ser colocados em HTML, JavaScript público, GitHub Pages ou documentação com o valor real.

## Execução local

```bash
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

URLs principais:

- Site: `http://127.0.0.1:8000/`
- Login: `http://127.0.0.1:8000/admin/login`
- Painel: `http://127.0.0.1:8000/admin`
- Saúde da aplicação: `http://127.0.0.1:8000/api/health`

Se a porta estiver ocupada, use a porta informada pelo `iniciar.bat` ou `iniciar.sh`.

## Autenticação e sessão

O login aceita formulário em `POST /admin/login` e também mantém a API `POST /api/login`. A sessão é um cookie HTTP-only assinado com HMAC usando `SECRET_KEY`.

Fluxo normal:

1. O visitante abre `/admin`.
2. Sem sessão válida, o backend redireciona para `/admin/login`.
3. O formulário envia usuário e senha para `/admin/login`.
4. O backend cria o cookie `session` e redireciona para `/admin`.
5. O botão **Sair** envia `POST /admin/logout`, remove o cookie e retorna ao login.

Se o painel mostrar “Sua sessão expirou”, verifique primeiro `SECRET_KEY`, o domínio/HTTPS e o status do serviço. Em desenvolvimento, limpar o cookie `session` do domínio local resolve sessões antigas.

## Painel administrativo

Após entrar em `/admin`, as abas disponíveis são:

- **Textos e contato:** títulos, descrições, endereço, WhatsApp, e-mail e mapa.
- **Programação:** cards da agenda, ordem, visibilidade e imagens.
- **Restaurante:** cards de pratos/bebidas e link opcional para cada imagem.
- **Bar:** cards de drinks/bebidas e link opcional para cada imagem.
- **Torneio ao vivo:** estrutura automática, métricas, pausas, retomada e encerramento quando o modo manual estiver ativo.

As alterações são persistidas imediatamente e aparecem na landing page após a próxima consulta da API.

## Torneio ao vivo

### Modo Webpoker

Quando `WEBPOKER_API_KEY` está configurada, o backend consulta:

1. `GET /v1/torneios?status=open`;
2. seleciona o torneio com `opened_at` mais recente;
3. consulta blinds e nível ativo;
4. calcula o tempo restante e o próximo intervalo;
5. consulta jogadores com paginação;
6. entrega o snapshot para a landing page e o painel.

O painel informa que a sincronização é automática e desativa os controles manuais para não sobrescrever a fonte oficial. Se não houver torneio aberto, a landing page mostra o estado vazio.

O número de jogadores ativos é calculado excluindo jogadores com status `eliminated`. O stack médio permanece “Não informado” quando a API não fornece esse dado.

### Modo manual

Sem `WEBPOKER_API_KEY`, a equipe pode iniciar uma estrutura no painel. Os campos incluem duração do nível, blinds iniciais, modo de crescimento, ante, regra de intervalo, jogadores, entradas, stack médio e avisos.

Durante a estrutura, o sistema calcula níveis, blinds, ante, intervalo e relógio no servidor. É possível pausar, retomar ou encerrar. O site público consulta o snapshot automaticamente e ajusta a contagem regressiva no navegador.

## APIs principais

Rotas públicas:

| Método | Rota | Uso |
|---|---|---|
| `GET` | `/api/public` | Conteúdo e cards publicados |
| `GET` | `/api/tournament` | Snapshot público do torneio |
| `GET` | `/api/health` | Verificação de disponibilidade |
| `POST` | `/api/login` | Login via API |
| `POST` | `/api/logout` | Logout via API |

Rotas administrativas exigem o cookie `session`:

| Método | Rota | Uso |
|---|---|---|
| `GET` | `/api/admin/data` | Conteúdo e cards, incluindo inativos |
| `PUT` | `/api/admin/content` | Atualiza textos e contatos |
| `POST` | `/api/admin/cards` | Cria card |
| `PUT` | `/api/admin/cards/{id}` | Atualiza card |
| `DELETE` | `/api/admin/cards/{id}` | Remove card |
| `POST` | `/api/admin/upload` | Envia imagem |
| `GET` | `/api/admin/tournament` | Snapshot administrativo |
| `PUT` | `/api/admin/tournament/automation` | Inicia/reinicia estrutura |
| `POST` | `/api/admin/tournament/automation/action` | Pausa, retoma ou encerra |
| `PUT` | `/api/admin/tournament/automation/metrics` | Atualiza métricas da mesa |

## Banco e armazenamento

Sem `DATABASE_URL` real, o backend usa SQLite em `data/bluechip.db`. Uploads ficam em `uploads/`.

Com uma URL PostgreSQL válida, o backend usa PostgreSQL/Supabase. Execute `supabase/schema.sql` antes do primeiro deploy caso o banco ainda não tenha as tabelas. O código também cria e atualiza as estruturas básicas na inicialização.

No Supabase Storage, crie o bucket configurado em `SUPABASE_BUCKET` e mantenha a chave service role somente no backend.

## Deploy no Render

Crie um Web Service conectado ao repositório GitHub e configure:

```text
Build Command: pip install -r requirements.txt
Start Command: uvicorn app:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"
Health Check Path: /api/health
```

`--proxy-headers` faz o app reconhecer o HTTPS do Render, necessário para o cookie de login sair com a marca Secure. O arquivo `render.yaml` já traz essa configuração (New → Blueprint no Render). No Supabase, use a string de conexão **Session pooler** em `DATABASE_URL`: a conexão direta é só IPv6 e o Render não a alcança. Passo a passo completo, incluindo domínio próprio: [DEPLOY_RENDER.md](DEPLOY_RENDER.md).

Adicione as variáveis privadas do `.env` no painel do Render. Depois de cada push na `main`, o Render pode iniciar um novo deploy quando **Auto-Deploy** estiver como `On Commit`.

Após o deploy, teste nesta ordem:

```text
https://seu-servico.onrender.com/api/health
https://seu-servico.onrender.com/admin/login
```

O primeiro endereço deve retornar `{"status":"ok"}`. Se aparecer `404` com `x-render-routing: no-server`, o problema está no serviço/URL ativo do Render, antes de chegar à autenticação.

## GitHub Pages

GitHub Pages serve apenas arquivos estáticos. Ele não executa FastAPI, login, banco ou as rotas `/api`. Para o painel e a interação entre admin e landing funcionarem, ambos precisam acessar o backend publicado no Render ou em outro serviço Python.

## Testes

Execute:

```bash
python -m unittest discover -s tests -v
```

Os testes cobrem conteúdo público, login, logout, reentrada, sessão expirada, cards, estrutura automática, pausa, retomada, encerramento e seleção do torneio Webpoker mais recente.

## Operação e segurança

- Não versione `.env`, tokens, senhas ou chaves service role.
- Use uma `SECRET_KEY` longa e fixa em produção.
- Faça backup do PostgreSQL/Supabase e dos uploads importantes.
- Não dependa do SQLite local para produção com múltiplos processos.
- Monitore `/api/health` e os logs do Render após cada deploy.
- Revogue e gere outra chave imediatamente se uma credencial aparecer em commit, captura de tela ou mensagem.
