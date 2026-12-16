# Red Hat Jobs Watcher 🔔

Automação em **Python + GitHub Actions** que consulta todos os dias o site de carreiras da Red Hat e envia um **e-mail de alerta** quando existem vagas de nível **júnior / associate / entrada** no país escolhido (padrão: **Brasil**). Se não houver vagas, nada é enviado.

Ela roda inteiramente na nuvem do GitHub, é **gratuita** e **não precisa de servidor nem do seu computador ligado**.

> Projeto pessoal e educacional, sem vínculo com a Red Hat. Ele usa apenas a API pública que a própria página de vagas já consome.

---

## Como funciona

```mermaid
flowchart LR
    A["GitHub Actions<br/>(agendado, todo dia)"] --> B["Consulta vagas da Red Hat<br/>(API pública do Workday)"]
    B --> C{"Título é júnior/associate<br/>e não é estágio/sênior?"}
    C -- "Não" --> D["Encerra sem enviar nada"]
    C -- "Sim" --> E{"Vaga é nova?<br/>(data/notified_jobs.json)"}
    E -- "Não" --> D
    E -- "Sim" --> F["Envia e-mail via Gmail SMTP"]
    F --> G["Atualiza o histórico no repositório"]
```

1. **Consulta:** [`src/redhat_jobs.py`](src/redhat_jobs.py) lista todas as vagas abertas do país configurado (com paginação).
2. **Filtro:** mantém títulos com `Associate`, `Junior/Júnior/Jr.`, `Entry-Level`, `Early Career`, `Graduate/New Grad`, `Trainee` e níveis `I` / `Level 1`. Ignora **estágio** (`Intern`, `Estágio`, `Aprendiz`...) e cargos seniores (`Senior`, `Principal`, `Associate Principal`, `Manager`, `Director`...).
3. **Histórico:** [`data/notified_jobs.json`](data/notified_jobs.json) guarda as vagas já avisadas para você não receber o mesmo e-mail todo dia.
4. **E-mail:** [`src/notifier.py`](src/notifier.py) envia uma mensagem (HTML + texto) com título, local, modelo de trabalho e link para candidatura.

## Por que GitHub Actions?

O GitHub Actions é o "servidor" que executa o script por você. O arquivo [`.github/workflows/check-redhat-jobs.yml`](.github/workflows/check-redhat-jobs.yml) define:

- **Agendamento (`cron`)**: executa todo dia às `13:00 UTC` (10h em Brasília). Basta alterar essa linha para mudar o horário.
- **Execução manual (`workflow_dispatch`)**: botão *Run workflow* para testar na hora.
- **Etapas**: instala Python, roda os testes, executa a busca e, se houver vagas novas, grava o histórico de volta no repositório.
- **Secrets**: e-mail e senha ficam guardados de forma criptografada, **nunca no código**.

Vantagens: custo zero (repositórios públicos têm minutos gratuitos; esta rotina leva menos de 1 minuto por dia), nada para manter e histórico de execuções visível na aba *Actions*.

---

## Use você também (passo a passo)

### 1. Faça um fork ou clone
- Clique em **Fork** no GitHub (mais simples), **ou**
- Baixe o código e envie para um repositório seu:
  ```bash
  git clone https://github.com/Victor-Kernel/automacao.git
  cd automacao
  ```

### 2. Crie uma Senha de App no Gmail
O Gmail não aceita sua senha normal para scripts. Você cria uma senha própria só para isso:
1. Ative a **Verificação em duas etapas** em <https://myaccount.google.com/security>.
2. Acesse <https://myaccount.google.com/apppasswords>, crie uma senha chamada `Red Hat Vagas` e copie o código de 16 caracteres.

### 3. Cadastre os Secrets no seu repositório
Em **Settings → Secrets and variables → Actions → Secrets → New repository secret**:

| Secret | Obrigatório | Valor |
| --- | --- | --- |
| `EMAIL_SENDER` | Sim | Seu Gmail (que enviará o alerta) |
| `EMAIL_APP_PASSWORD` | Sim | A Senha de App de 16 caracteres |
| `EMAIL_RECIPIENT` | Não | E-mail que receberá o alerta. Se vazio, usa o `EMAIL_SENDER` |

### 4. Ative e teste o workflow
1. Se você fez um **fork**, abra a aba **Actions** e clique em *I understand my workflows, go ahead and enable them*.
2. Escolha **Monitorar Vagas Red Hat Brasil** → **Run workflow**.
3. Pronto: se houver vagas compatíveis, o e-mail chega. Depois disso ele roda sozinho todo dia.

> **Atenção:** o GitHub pausa workflows agendados após 60 dias sem atividade no repositório. Se isso acontecer, é só reativar na aba *Actions*.

---

## Personalização

Variáveis opcionais em **Settings → Secrets and variables → Actions → Variables**:

| Variável | Padrão | Função |
| --- | --- | --- |
| `NOTIFY_ONLY_NEW` | `true` | `true` avisa só vagas novas; `false` avisa todo dia enquanto houver vagas abertas |
| `REDHAT_COUNTRY_ID` | Brasil | ID do país a monitorar |

**Outro país:** abra a [página de vagas da Red Hat](https://redhat.wd5.myworkdayjobs.com/jobs), filtre pelo país desejado e copie o valor do parâmetro `a=` da URL (ex.: `...?a=1a29bb13...`). Use esse valor em `REDHAT_COUNTRY_ID`.

**Outros cargos ou palavras-chave:** edite as listas `JUNIOR_INCLUDE_PATTERNS` (o que procurar) e `EXCLUDED_TITLE_PATTERN` (o que ignorar) em [`src/redhat_jobs.py`](src/redhat_jobs.py).

**Horário:** altere o `cron` em [`.github/workflows/check-redhat-jobs.yml`](.github/workflows/check-redhat-jobs.yml). O GitHub usa UTC (Brasília = UTC−3).

---

## Rodando localmente

Requer Python 3.10+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Consulta e mostra no terminal, sem enviar e-mail
python3 -m src.main --dry-run

# Testes unitários
python3 -m unittest discover -s tests -v
```

Para enviar e-mails localmente, copie `.env.example` para `.env` e preencha com seus dados (o `.env` é ignorado pelo Git).

Opções do comando: `--dry-run` (não envia e-mail nem altera o histórico) e `--ignore-history` (notifica todas as vagas abertas).

## Estrutura

```
.github/workflows/   Agendamento e execução no GitHub Actions
src/redhat_jobs.py   Consulta à API e filtro de vagas
src/notifier.py      Montagem e envio do e-mail
src/main.py          Fluxo principal e histórico
tests/               Testes unitários
data/                Histórico de vagas já avisadas
```

## Segurança e privacidade

- Nenhuma credencial ou e-mail pessoal está no código: tudo vem de **Secrets** ou de um `.env` local ignorado pelo Git.
- Secrets do GitHub não são expostos a forks nem a pull requests de terceiros.
- Use sempre uma **Senha de App**, nunca a senha principal da sua conta Google.

## Licença

[MIT](LICENSE): use, modifique e compartilhe à vontade.
