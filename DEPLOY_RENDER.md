# Publicação do Blue Chip no Render + Supabase

Passo a passo para colocar o site, o painel `/admin` e o torneio ao vivo no ar, com domínio próprio. Siga na ordem.

## 0. Antes de começar

Você vai precisar de contas em: **GitHub**, **Supabase**, **Render** e no registro do domínio (Registro.br, se for `.com.br`).

Custos a decidir:

- **Render Free** funciona, mas o serviço "dorme" após ~15 min sem visitas e leva cerca de 1 minuto para acordar. Para um site de clube com torneio ao vivo, o plano **Starter** é o recomendado.
- **Supabase Free** atende o volume do clube. Projetos gratuitos sem atividade por uma semana podem ser pausados; com o site recebendo visitas isso não costuma acontecer.

## 1. Colocar o código no GitHub

O Render publica a partir de um repositório. A pasta ainda não está no Git.

1. Crie um repositório **privado** no GitHub (ex.: `bluechip-site`).
2. A pasta já tem um `.gitignore` que deixa de fora, entre outros:
   ```
   .env
   .venv/
   __pycache__/
   data/
   uploads/
   ```
   Assim o `.env` (senhas) e o banco SQLite local não sobem.
3. Envie o código:
   ```bash
   git init
   git add .
   git commit -m "Site Blue Chip"
   git branch -M main
   git remote add origin https://github.com/SEU-USUARIO/bluechip-site.git
   git push -u origin main
   ```
4. Confira no GitHub que **não** aparece nenhum arquivo `.env`.

## 2. Preparar o Supabase

1. Em supabase.com, crie um projeto. Região sugerida: **South America (São Paulo)**. Guarde a senha do banco.
2. Abra **SQL Editor**, cole o conteúdo de `supabase/schema.sql` e clique em **Run**. Isso cria as tabelas e o bucket público `club-media` para as imagens.
3. Copie os dados que irão para o Render:
   - **DATABASE_URL:** botão **Connect** no topo do projeto → **Session pooler**. Copie a URI (porta 5432) e troque `[YOUR-PASSWORD]` pela senha do banco.
     Use o *Session pooler*, não a *Direct connection*: a conexão direta do Supabase é só IPv6 e o Render não alcança IPv6.
   - **SUPABASE_URL:** Project Settings → API → Project URL (`https://xxxx.supabase.co`).
   - **SUPABASE_SERVICE_ROLE_KEY:** Project Settings → API Keys → chave `service_role` (ou a *secret key*). Esta chave é secreta: só no Render, nunca no GitHub nem em mensagens.

## 3. Criar o serviço no Render

Atalho: em render.com, **New → Blueprint** e escolha o repositório. O `render.yaml` preenche tudo abaixo e só pede os valores secretos. Se preferir fazer à mão:

1. Em render.com: **New → Web Service** → conecte o GitHub e escolha o repositório.
2. Preencha:
   | Campo | Valor |
   |---|---|
   | Language | Python 3 |
   | Branch | `main` |
   | Region | a mais próxima disponível (ex.: Ohio/Virginia) |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn app:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"` |
   | Instance Type | Starter (recomendado) ou Free |
   | Health Check Path | `/api/health` |

   As opções `--proxy-headers --forwarded-allow-ips="*"` fazem o app enxergar que o acesso é HTTPS. Sem elas o cookie de login sai sem a marca *Secure*.
3. Em **Environment**, adicione as variáveis (modelo em `.env.example`):
   | Variável | Valor |
   |---|---|
   | `PYTHON_VERSION` | `3.12.8` |
   | `ADMIN_USERNAME` | usuário do painel |
   | `ADMIN_PASSWORD` | senha forte |
   | `SECRET_KEY` | gere com `python -c "import secrets; print(secrets.token_urlsafe(48))"` e nunca mude |
   | `COOKIE_SECURE` | `1` |
   | `DATABASE_URL` | URI do Session pooler (passo 2) |
   | `SUPABASE_URL` | `https://xxxx.supabase.co` |
   | `SUPABASE_SERVICE_ROLE_KEY` | chave service_role |
   | `SUPABASE_BUCKET` | `club-media` |
   | `WEBPOKER_API_KEY` | só se já tiver a chave da Webpoker; sem ela o torneio fica no modo manual |
4. Clique em **Create Web Service** e acompanhe a aba **Logs** até aparecer `Application startup complete`.

Observações importantes:

- O disco do Render é apagado a cada deploy. Por isso o banco **precisa** ser o Supabase e as imagens **precisam** ir para o Supabase Storage. Se `SUPABASE_URL` ou a chave faltarem, os uploads vão para `uploads/` e somem no próximo deploy.
- A senha do admin é regravada a partir de `ADMIN_PASSWORD` a cada inicialização. Para trocar a senha, altere a variável no Render e faça *Manual Deploy*.

## 4. Testar no endereço do Render

Na ordem:

1. `https://SEU-SERVICO.onrender.com/api/health` → deve mostrar `{"status":"ok"}`.
2. `https://SEU-SERVICO.onrender.com/` → landing page com os cards de exemplo.
3. `https://SEU-SERVICO.onrender.com/admin/login` → entre com o usuário e a senha.
4. No painel: edite um texto, envie uma imagem num card e confira na landing. A URL da imagem deve começar com `https://xxxx.supabase.co/storage/...`.
5. Em **Torneio ao vivo**, inicie uma estrutura de teste, veja o relógio no site e depois encerre.
6. No Supabase → Table Editor, confira que `content` e `cards` têm os dados.

## 5. Domínio próprio

Ex.: `bluechippoker.com.br`, com `www`.

1. No Render: serviço → **Settings → Custom Domains → Add**. Adicione `www.bluechippoker.com.br` e também `bluechippoker.com.br`. O Render mostra os registros DNS esperados.
2. No painel DNS do domínio (no Registro.br: *DNS → Editar zona*):
   | Tipo | Nome | Valor |
   |---|---|---|
   | CNAME | `www` | `SEU-SERVICO.onrender.com` |
   | A | `@` (raiz) | `216.24.57.1` |

   Confirme os valores na tela do Render, que é a fonte oficial. Apague outros registros A/AAAA antigos da raiz, se houver.
3. Volte ao Render e clique em **Verify**. A propagação leva de minutos a algumas horas. O certificado HTTPS é emitido automaticamente.
4. Teste `https://www.bluechippoker.com.br/api/health` e o login no domínio novo.

## 6. Depois de publicado

- Cada `git push` na `main` gera um novo deploy (Auto-Deploy *On Commit*).
- Troque os textos, horários, endereço e WhatsApp de exemplo pelo painel.
- Backups: o Supabase Free não tem restauração automática por data. Exporte o banco periodicamente (Database → Backups ou `pg_dump`).
- Se uma chave aparecer em print, commit ou mensagem, gere outra no Supabase/Webpoker e atualize no Render.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| Deploy falha com erro de conexão ao banco | `DATABASE_URL` da *Direct connection* (IPv6) ou senha errada. Use o *Session pooler*. |
| Login volta para a tela de login | `SECRET_KEY` mudou, ou faltou `--proxy-headers` no Start Command. |
| Imagens somem depois de um deploy | `SUPABASE_URL` ou `SUPABASE_SERVICE_ROLE_KEY` não configuradas. |
| "Supabase recusou o upload" | Bucket `club-media` não existe (rode o `schema.sql`) ou chave errada. |
| 404 com `x-render-routing: no-server` | URL do serviço errada ou serviço suspenso no Render. |
| Site demora ~1 min para abrir | Plano Free acordando; mude para Starter. |
