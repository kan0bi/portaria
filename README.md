# Portaria & Receção — Registo de Entradas e Saídas

Aplicação web para a intranet: controlo de **funcionários**, **viaturas da frota**, **viaturas pessoais dos técnicos** (com n.º de etiqueta) e **chaves das salas**. Inclui:
- **Contas de vigilante** com número e palavra-passe, e **turnos** abertos e fechados pelo vigilante.
- **Notas de passagem de turno**.
- **Administração**: contas, turnos, servidor de e-mail, envios por e-mail e frota.
- Painel em tempo real, histórico com filtros, impressão (A4 e talão térmico) e envio de relatórios por e-mail.

- **Backend:** Python 3.10+ · FastAPI · Uvicorn
- **Base de dados:** SQLite (um ficheiro, `data/portaria.db`; as tabelas são criadas automaticamente)
- **Frontend:** HTML + CSS + JavaScript simples, **sem CDN**, por isso funciona numa rede sem internet
- **Interface:** português de Portugal

---

## 1. Estrutura de pastas

```
portaria/
├── app/
│   ├── __init__.py          # versão
│   ├── auth.py              # sessões, perfis, bloqueio após tentativas falhadas
│   ├── config.py            # leitura do .env
│   ├── database.py          # SQLite: tabelas, migração, palavras-passe, cópias de segurança
│   ├── schemas.py           # validação dos pedidos (Pydantic)
│   ├── consultas.py         # filtros/pesquisa partilhados + formatação
│   ├── relatorios.py        # CSV (Excel PT), tabela HTML de e-mail, PDF
│   ├── email_service.py     # envio SMTP (Gmail, Office 365, servidor interno)
│   └── main.py              # rotas da API e páginas
├── static/
│   ├── index.html           # aplicação (entrada, turno, Painel, Histórico, Relatórios, Administração)
│   ├── imprimir.html        # página de impressão (A4 / talão 80 mm / 58 mm)
│   ├── css/app.css
│   ├── fonts/               # tipos de letra Barlow (locais, licença OFL)
│   ├── img/logo.png         # logótipo transparente (ecrã)
│   ├── img/logo-escuro.png  # logótipo para fundo branco (impressão)
│   └── js/
│       ├── app.js
│       └── imprimir.js
├── deploy/
│   ├── portaria.service             # serviço systemd (Linux)
│   └── instalar_servico_windows.bat # serviço Windows (NSSM)
├── data/                    # criada automaticamente: portaria.db + backups/
├── instalar-proxmox.sh     # instalador LXC para Proxmox (um só comando)
├── .env.example
├── requirements.txt
├── run.py                   # arranque (mostra os endereços de rede)
├── iniciar.bat              # arranque rápido em Windows
└── iniciar.sh               # arranque rápido em Linux
```

---

## 2. Instalação no Proxmox (recomendado, um só comando)

O instalador cria um contentor LXC Debian, instala a aplicação como serviço e deixa-a a correr num IP da rede local. No **shell do Proxmox** (como root):

```bash
bash -c "$(wget -qLO - https://github.com/kan0bi/portaria/raw/main/instalar-proxmox.sh)"
```

O instalador pergunta o seguinte (Enter aceita o valor sugerido):

| Pergunta | Sugestão |
|---|---|
| ID do contentor | o próximo livre |
| Nome | `portaria` |
| Armazenamento, disco, RAM, CPU | `local-lvm`, 4 GB, 512 MB, 1 núcleo |
| Bridge e VLAN | `vmbr0`, sem VLAN |
| IP | `dhcp` ou fixo, ex. `192.168.1.50/24` + gateway |
| Porta web | `80` (endereço fica `http://192.168.1.50`) |
| Nome da empresa e fuso horário | Grupo Nova Imagem, o fuso do Proxmox |

No fim, o instalador mostra o endereço, o acesso inicial (`admin` / `admin`, com mudança obrigatória da palavra-passe) e a palavra-passe de root do contentor.

**Sem GitHub, a partir do ZIP:** copie o `portaria.zip` para `/root` do Proxmox (ex.: com WinSCP) e execute:
```bash
cd /root && unzip -o -j portaria.zip portaria/instalar-proxmox.sh && ZIP=/root/portaria.zip bash instalar-proxmox.sh
```

**Repositório privado:** acrescente `GITHUB_TOKEN=ghp_...` antes de `bash -c`.

**Sem perguntas:** todas as respostas podem ser passadas como variáveis, ex.:
`CTID=130 REDE=192.168.1.50/24 GATEWAY=192.168.1.1 PORTA=80 SEM_PERGUNTAS=1 bash instalar-proxmox.sh`

**Atualizar** (mantém a base de dados e o `.env`, e faz uma cópia dos dados antes):
```bash
pct exec <ID> -- /usr/local/bin/portaria-atualizar                                    # do GitHub
pct push <ID> portaria.zip /tmp/portaria.zip && pct exec <ID> -- /usr/local/bin/portaria-atualizar /tmp/portaria.zip   # de um ZIP
```

## 2.1 Instalação em Windows (posto da receção ou servidor)

1. **Instalar o Python 3.10 ou superior** a partir de <https://www.python.org/downloads/>.
   No instalador, **marque “Add python.exe to PATH”**.
2. Copie a pasta `portaria` para, por exemplo, `C:\Portaria`.
3. Faça duplo clique em **`iniciar.bat`**.
   Na primeira vez cria o ambiente `.venv`, instala as dependências e cria o ficheiro `.env` a partir do `.env.example`.
4. Edite o **`.env`** (Bloco de Notas) e defina pelo menos `EMPRESA_NOME`. Pode deixar o e-mail para depois, em *Administração › Servidor de e-mail*.
5. Feche a janela e volte a abrir o `iniciar.bat`. Vai ver algo como:

   ```
   Neste computador:  http://localhost:8080
   Na rede local:     http://192.168.1.50:8080
   ```

6. Abra `http://localhost:8080` no browser e entre com **`admin` / `admin`**. A aplicação obriga a definir uma palavra-passe nova logo no primeiro acesso.
7. Em **Administração › Vigilantes e contas**, adicione os vigilantes. Para cada um indique o número, o nome e uma palavra-passe inicial, que o vigilante tem de mudar no primeiro acesso.

### Firewall do Windows
Na primeira execução o Windows pode perguntar se permite o acesso. Escolha **Redes privadas**. Para abrir a porta manualmente, numa **Linha de Comandos como Administrador**:

```bat
netsh advfirewall firewall add rule name="Portaria 8080" dir=in action=allow protocol=TCP localport=8080 profile=private,domain
```

### Correr como serviço (arranca sozinho com o Windows)
1. Descarregue o **NSSM** de <https://nssm.cc/download> e copie o `nssm.exe` (pasta `win64`) para `portaria\deploy\`.
2. Execute o `iniciar.bat` pelo menos uma vez (para criar o `.venv`) e feche-o.
3. Clique com o botão direito em `deploy\instalar_servico_windows.bat` e escolha **Executar como administrador**.
   O script instala o serviço “Portaria”, abre a porta na firewall e inicia o serviço.
4. Gerir o serviço: `services.msc`, ou `nssm restart Portaria` / `nssm stop Portaria` / `nssm remove Portaria confirm`.

---

## 3. Instalação manual em Linux (Ubuntu/Debian)

```bash
sudo apt update && sudo apt install -y python3 python3-venv
sudo useradd --system --create-home --home-dir /opt/portaria portaria   # utilizador dedicado
sudo cp -r portaria/* portaria/.env.example /opt/portaria/
sudo chown -R portaria:portaria /opt/portaria
cd /opt/portaria
sudo -u portaria python3 -m venv .venv
sudo -u portaria .venv/bin/pip install -r requirements.txt
sudo -u portaria cp .env.example .env
sudo -u portaria nano .env            # EMPRESA_NOME, SMTP…

# teste manual (Ctrl+C para parar)
sudo -u portaria .venv/bin/python run.py

# instalar como serviço
sudo cp deploy/portaria.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now portaria
sudo systemctl status portaria
journalctl -u portaria -f             # registos em tempo real
```

Se usar firewall: `sudo ufw allow 8080/tcp`.

---

## 4. Aceder a partir de outros computadores da rede

### Descobrir o IP do servidor
- O `run.py` mostra-o ao arrancar (“Na rede local: http://…”).
- **Windows:** `ipconfig` e procure “Endereço IPv4” no adaptador ativo (ex.: `192.168.1.50`).
- **Linux:** `hostname -I` ou `ip -4 addr`.

Nos outros PCs, tablets ou telemóveis da rede abra **`http://IP-DO-SERVIDOR:8080`**, por exemplo `http://192.168.1.50:8080`.

### Recomendações
- **IP fixo:** crie uma reserva DHCP no router (ou MikroTik) para o servidor, para que o endereço não mude.
- **Nome amigável (opcional):** crie um registo DNS local, por exemplo `portaria.empresa.local` a apontar para o IP.
- **Atalho:** no posto da receção crie um atalho do browser para o endereço. Com o Chrome/Edge pode usar *Instalar aplicação* para abrir em janela própria.
- Todos os postos veem os mesmos dados. O painel atualiza-se sozinho a cada 15 segundos.

---

## 5. Contas, perfis e turnos

| Perfil | O que pode fazer |
|---|---|
| **Vigilante** | Iniciar e terminar o seu turno, registar entradas e saídas, chaves, ler os e-mails recebidos, consultar o histórico, imprimir e descarregar CSV/PDF. Não vê o separador *Relatórios e e-mail*. |
| **Administração** | Tudo o que o vigilante faz, e ainda: gerir contas, ver e terminar turnos, editar, reabrir e apagar registos, configurar o servidor de e-mail, definir e fazer **todos os envios por e-mail** (o que é enviado, para quem e quando), gerir a frota e as chaves (incluindo importar CSV). **Não faz turnos**: entra diretamente na aplicação, com acesso total. |

**Fluxo diário do vigilante**
1. Inicia sessão com o **número de vigilante** e a palavra-passe.
2. Vê as **notas de passagem** do turno anterior e quantos registos ficaram em curso.
3. Carrega em **Iniciar turno**. Só a partir daqui pode fazer registos. Cada registo fica associado ao seu número e ao turno.
4. Trabalha no painel. A **régua do turno** mostra cada entrada (acima da linha) e cada saída (abaixo) desde o início do turno.
5. No fim, carrega em **Terminar turno**. Vê o resumo, escreve as notas para o colega seguinte e termina. Os **envios automáticos de fim de turno** são feitos nesse momento e a sessão é terminada.

**Segurança das contas**
- As palavras-passe são guardadas com PBKDF2-SHA256 e sal, e nunca em texto simples.
- 5 tentativas falhadas bloqueiam esse número durante 5 minutos.
- Desativar uma conta ou repor a palavra-passe termina as sessões abertas dessa conta.
- Tem de existir sempre pelo menos uma conta de administração ativa.
- Se um vigilante se esquecer de fechar o turno, a administração pode terminá-lo em *Administração › Turnos*.
- As contas de administração não fazem turnos. Os registos que fazem ficam associados ao seu nome, sem turno.

## 6. Envios por e-mail (definidos pela administração)

Em **Administração › Envios por e-mail** cria "envios" reutilizáveis. Para cada um define:
- **Período**: movimentos do turno, hoje, ontem, últimos 7 dias, este mês ou mês anterior.
- **Tipos de registo, estado e sala** a incluir.
- **Destinatários e assunto**.
- **Formato**: tabela no corpo, anexo CSV e/ou anexo PDF.
- **Quando é enviado**: *automaticamente no fim de cada turno*, por exemplo o "Relatório de fim de turno" para a direção, ou manualmente pela administração em *Relatórios e e-mail*, com o botão "Enviar agora".

Os vigilantes não configuram nem enviam e-mails. Os envios automáticos partem quando o vigilante termina o turno.

Todos os envios, com sucesso ou falha, ficam registados em **Envios realizados**. A administração pode ainda fazer um **envio personalizado**, escolhendo os filtros na hora.

## 7. Configurar o servidor de e-mail

Pode configurar no `.env` ou em **Administração › Servidor de e-mail**. Os valores guardados aí sobrepõem-se aos do `.env`. Use **"Enviar e-mail de teste"** para validar.

| Serviço | Servidor | Porta | Segurança | Notas |
|---|---|---|---|---|
| Gmail / Google Workspace | `smtp.gmail.com` | 587 | STARTTLS | Ative a verificação em 2 passos e crie uma **palavra-passe de aplicação** (conta Google → Segurança). Use-a em `SMTP_PASSWORD`. |
| Outlook / Office 365 | `smtp.office365.com` | 587 | STARTTLS | O administrador tem de ativar **SMTP AUTH autenticado** na caixa de correio (centro de administração do Microsoft 365). |
| Servidor interno / relay | IP ou nome do servidor | 25 | Nenhuma | Deixe o utilizador vazio se o relay aceitar o IP do servidor. Com certificado autoassinado use `SMTP_VERIFICAR_CERT=false`. |

O e-mail inclui uma **tabela HTML no corpo** e, à escolha, **CSV** (abre diretamente no Excel em português, separador `;`) e/ou **PDF** (A4 horizontal).

---

## 8. Utilização

### Painel
- **Régua do turno** no topo: linha temporal desde o início do turno, com cada movimento marcado e a hora atual a âmbar.
- **5 botões grandes** para novos registos (Funcionário, Viatura da frota, Chave de sala, Viaturas pessoais, Perdidos & Achados), com a contagem de cada tipo no interior ou fora. Atalhos de teclado: **F1** Funcionário, **F2** Viatura, **F3** Viaturas pessoais, **F4** Perdidos & Achados.
- **Viaturas pessoais:** o técnico deixa o carro pessoal no parque e leva uma viatura da empresa; regista-se o **n.º da etiqueta** entregue (opcional, não pode estar repetido entre as viaturas pessoais em curso).
- **Perdidos & Achados:** regista objetos encontrados em salas, viaturas ou estúdios (objeto, local, quem encontrou) e, quando o dono aparece, a quem foi entregue.
- **Mapa 3D das instalações** (botão no quadro de chaves): planta com os edifícios nas cores das etiquetas, telhados e fotografia aérea opcionais, e balões de informação. Todos veem os balões; só a administração os cria, edita, move ou apaga. O nome, a cor e a descrição dos edifícios vêm de Administração › Chaves. As divisões interiores não estão desenhadas e as alturas são aproximadas. Funciona sem internet (biblioteca Three.js local, licença MIT).
- **Lista de funcionários:** em Administração › Funcionários adiciona-se cada funcionário (n.º, nome, departamento, empresa) ou importa-se um CSV (colunas reconhecidas pelo nome: Nome, N.º, Departamento, Empresa, Estado, Notas). No registo de funcionários, os nomes aparecem como sugestão e o departamento é preenchido sozinho.
- **Edifícios com descrição:** no quadro de chaves aparece ao lado do nome o que fica em cada edifício (ex.: Edifício 7, Est. 3, Est. 4, NBN, Refeitório, Garagem). A descrição edita-se em Administração › Chaves.
- O registo de visitantes saiu do painel; os registos antigos de visitantes continuam no histórico e nos relatórios.
- A data/hora de início é gravada automaticamente.
- Cada linha "em curso" tem um botão verde para dar **baixa com 1 clique** (saída, regresso ou retorno). Nas viaturas abre-se uma pequena janela para os **km de entrada**, que são opcionais (basta carregar em Enter).
- Indicadores: 🟢 **No interior / Viatura fora / Carro no parque** (em curso) e ⚪ **Concluído**.
- Pesquisa instantânea nos registos ativos por nome, sala, matrícula (com ou sem hífens), empresa…

### Regras automáticas
- Matrículas são normalizadas (`aa12bb` → `AA-12-BB`).
- Não deixa registar duas entradas em curso para o mesmo funcionário, nem a mesma viatura da frota fora duas vezes.
- Os km de entrada não podem ser inferiores aos de saída.
- A matrícula escolhe-se numa lista com as matrículas da frota. Ao escolher, a Marca e modelo e os km atuais ficam preenchidos ao lado. As viaturas que já estão fora aparecem na lista mas não podem ser escolhidas. Para uma viatura que ainda não está na frota, escolha "Outra matrícula (viatura nova)…": a viatura é acrescentada à frota automaticamente.
- Pesquisa sem distinção de maiúsculas nem acentos (“joao” encontra “João”).

### Chaves das salas
O separador **Chaves** mostra o **quadro de chaves**: cada chave aparece como uma etiqueta com o código e a sala. Fica a rosa quando está entregue, com o nome de quem a tem e há quanto tempo.
- **Entregar:** toque numa chave do quadro, ou em "Entregar chave". Indique a quem é entregue e, opcionalmente, o departamento ou empresa. A hora e o vigilante ficam registados automaticamente.
- **Devolver:** toque na chave entregue e depois em "Registar devolução". Também pode fazê-lo no painel, onde as chaves por devolver aparecem na lista "No interior e em curso".
- Uma chave não pode ser entregue duas vezes sem ter sido devolvida.
- O ícone 🧾 imprime um talão de entrega com espaço para assinatura.
- As chaves entram no histórico, na régua do turno, nos relatórios A4/CSV/PDF e nos envios por e-mail, com o tipo "Chaves".
- **Edifícios e cores:** cada chave pertence a um edifício, e cada edifício tem a cor das etiquetas das suas chaves (ex.: Edifício 6 azul, Edifício 7 amarelo). A numeração é independente em cada edifício, por isso a chave 1 pode existir em todos. O quadro mostra um grupo por edifício, com filtro por edifício. As etiquetas coloridas são as chaves que estão no quadro; um contorno tracejado é um gancho vazio (chave entregue). Ao entregar, escolhe-se o edifício e depois a chave numa lista que mostra primeiro o número e depois a sala e a descrição (ex.: "3 — Sala 6.03, gancho 13"). A sala é preenchida automaticamente.
- **Edifícios já criados na instalação:** Edifício 6 (azul), Edifício 7 (verde), Edifício 8 (amarelo) e Zona do Parque (vermelho). São criados uma única vez e só se ainda não houver edifícios. Podem ser alterados ou removidos.
- **Administração › Chaves:** criar os edifícios e escolher a cor (paleta ou qualquer outra cor), **criar chaves numeradas de uma vez** (ex.: da 1 à 40 no Edifício 6), adicionar chaves uma a uma, ou várias de uma vez (uma por linha, no formato `S01; Sala de reuniões 1`), **importar de um ficheiro CSV**, corrigir a sala, desativar ou remover. As chaves usadas pela primeira vez entram no quadro automaticamente.

### Importar a frota e as chaves de ficheiros CSV
Em *Administração › Frota* e *Administração › Chaves* há o bloco **Importar de um ficheiro CSV**:
- **Colunas reconhecidas pelo nome** (sem distinguir maiúsculas nem acentos). Na frota: **Matrícula** (obrigatória), Marca e modelo, Km, Estado (Ativa/Inativa), Notas. Nas chaves: Edifício, **Código** (obrigatório), Sala, Descrição, Estado. Os edifícios que não existem são criados com uma cor automática. As linhas sem edifício vão para o edifício escolhido no ecrã de importação.
- **Formatos aceites:** CSV do Excel (separado por `;`, incluindo a codificação antiga do Windows), separado por vírgulas ou por tabulações. Sem cabeçalho, as colunas são lidas por essa ordem.
- **Pré-visualização antes de gravar:** quantas são novas, quantas são atualizadas e as linhas com erro. Erros possíveis: sem matrícula ou código, km inválidos, repetidas no ficheiro.
- **Atualizar as existentes:** altera só os campos que vêm preenchidos no ficheiro. Desligada, as existentes ficam como estão.
- **Descarregar modelo** dá um ficheiro de exemplo. **Exportar** descarrega a lista atual, que pode ser editada no Excel e importada de novo.

### E-mail recebido (com aviso luminoso)
O separador **E-mail** mostra a caixa de correio configurada em *Administração › Servidor de e-mail › Receção de e-mail (IMAP)*. A aplicação verifica-a a cada 60 segundos (configurável) e os e-mails ficam visíveis para **todos os utilizadores**.
- Quando há e-mails por ler, acende um **farol âmbar intermitente** no topo de todos os ecrãs e o separador E-mail mostra o número. O título do separador do browser também, ex.: `(2) Portaria`.
- Quando chega um e-mail novo aparece um aviso com o remetente e o assunto, e toca um **som** (pode ser desligado em cada posto).
- O aviso é **por utilizador**: fica aceso para cada vigilante até ele abrir o e-mail. Cada e-mail mostra quem já o leu e a que horas.
- Os e-mails podem ser **arquivados** por qualquer utilizador. A administração pode apagá-los da aplicação.
- Os anexos (até 15 MB cada) podem ser descarregados.
- Por segurança, o conteúdo HTML é mostrado isolado, sem scripts e sem carregar imagens da internet.
- A aplicação não marca os e-mails como lidos no servidor nem os apaga.
- **Servidores compatíveis:** Gmail/Google Workspace (`imap.gmail.com`, 993, com palavra-passe de aplicação), servidores de alojamento (cPanel, Plesk, etc.) e servidores internos. O Microsoft 365 já não aceita IMAP com palavra-passe (exige OAuth2), por isso não é suportado nesta versão.
- Na primeira ligação são importados os últimos 25 e-mails; depois, só os novos.

### Histórico
Filtros combináveis: pesquisa global, nome, sala/departamento, matrícula (empresa ou pessoal), tipo, estado e intervalo de datas (atalhos Hoje / Ontem / 7 dias / Este mês). Os resultados podem ser impressos, exportados em CSV/PDF ou enviados por e-mail **com os mesmos filtros**.

### Relatórios & E-mail
Escolha o período, os tipos, o estado, a sala, o nome ou a matrícula. A pré-visualização mostra quantos registos serão incluídos. Depois pode **imprimir** (A4 ou talão), **descarregar** (CSV/PDF) ou **enviar por e-mail**.

### Impressão em rede
Os botões de impressão abrem uma página otimizada (`@media print`) e o **diálogo de impressão do sistema**, onde se escolhe qualquer impressora instalada no PC, incluindo impressoras de rede.
- **A4:** relatório com cabeçalho, filtros, totais e espaço para assinaturas.
- **Talão 80 mm / 58 mm:** para impressoras térmicas. O 🧾 de cada registo imprime um talão individual (por exemplo, o cartão do visitante).
- Para talões, defina nas preferências da impressora térmica o papel de 80 mm e margens mínimas. No diálogo do Chrome/Edge escolha **Margens: Nenhuma** e desative “Cabeçalhos e rodapés”.

### Impressoras de rede (impressão direta)
Em *Administração › Impressoras* configuram-se as impressoras da portaria. A aplicação envia-lhes os documentos diretamente a partir do servidor, por isso não é preciso instalar as impressoras em cada PC.
- **Procurar impressoras na rede:** pesquisa a rede do servidor (portas 631 e 9100) e mostra o modelo de cada impressora encontrada. "Usar esta" preenche o formulário.
- **Folhas A4** (laser ou jato de tinta): ligação **IPP** (porta 631, caminho `/ipp/print`), com documentos em PDF. Funciona com as impressoras de rede atuais (HP, Brother, Canon, Epson, Kyocera, Ricoh…). Se uma impressora antiga não aceitar PDF por IPP, experimente **RAW** (porta 9100).
- **Talões térmicos** de 80 ou 58 mm: ligação **RAW** pela porta 9100 em ESC/POS (Epson TM, Star, Bixolon e compatíveis). Imprime com acentos portugueses e corta o papel.
- Pode marcar uma impressora **predefinida** para A4 e outra para talões. "Imprimir teste" envia uma página de teste.
- Na **página de impressão** (Imprimir A4, Imprimir talão ou 🧾) aparece a barra **"Enviar para a impressora"**, com a impressora predefinida já escolhida. Com impressoras configuradas, o diálogo do browser deixa de abrir automaticamente, mas continua disponível no botão "Imprimir (diálogo do browser)".
- O contentor da Portaria tem de conseguir chegar às impressoras na rede (mesma rede ou VLAN com rotas).

### Correções
Só a administração pode editar, reabrir ou apagar registos. Na edição é possível corrigir horas e **reabrir** um registo fechado por engano. Cada registo mostra quem o abriu e quem deu a baixa.

---

## 9. Cópias de segurança e manutenção

- Ao arrancar, a aplicação cria uma cópia diária em `data/backups/portaria-AAAA-MM-DD.db` e mantém as últimas `BACKUP_DIAS` (30 por omissão).
- Para uma cópia externa basta copiar a pasta `data/`. A cópia diária é feita de forma segura com o serviço a correr.
- **Restaurar:** pare o serviço, substitua `data/portaria.db` pela cópia pretendida (apague `portaria.db-wal` e `portaria.db-shm` se existirem) e volte a iniciar.
- **Atualizar a aplicação:** pare o serviço, substitua as pastas `app/` e `static/` (mantenha `.env` e `data/`) e volte a iniciar. A base de dados é migrada automaticamente, incluindo a das versões anteriores.
- **Logótipo:** para trocar, substitua `static/img/logo.png` (ecrãs) e `static/img/logo-escuro.png` (folhas impressas), ambos PNG transparentes com o logótipo a negro.
- **Documentação da API:** `http://IP:8080/docs`.

## 10. Segurança

A aplicação foi pensada para uma **rede interna de confiança**. Todas as operações exigem sessão iniciada. A sessão usa um cookie httpOnly que expira após `SESSAO_HORAS` sem atividade. As operações de configuração e correção estão reservadas ao perfil de administração.
- Não exponha a porta à internet. Se precisar de acesso remoto, use VPN.
- A palavra-passe SMTP guardada pelo painel fica na base de dados local. Proteja o acesso à pasta `data/`.
- Os dados de visitantes (nome, documento) são dados pessoais (RGPD). Defina internamente durante quanto tempo os conserva e apague o histórico antigo quando deixar de ser necessário.

## 11. Problemas comuns

| Sintoma | Solução |
|---|---|
| Outros PCs não abrem a página | Confirme o IP, que `HOST=0.0.0.0` no `.env` e a regra da firewall. Teste com `ping IP`. |
| “Address already in use” | A porta já está ocupada. Mude `PORT` no `.env` (ex.: 8090) e na firewall. |
| E-mail: “Autenticação SMTP recusada” | Gmail: use a palavra-passe de aplicação. Office 365: peça para ativarem SMTP AUTH. |
| E-mail: erro de certificado num servidor interno | `SMTP_VERIFICAR_CERT=false` ou desmarque a opção em Administração › Servidor de e-mail. |
| CSV com acentos estranhos no Excel | Abra-o com duplo clique (o ficheiro já inclui BOM UTF-8 e separador `;`). |
| Um vigilante esqueceu a palavra-passe | Administração › Vigilantes e contas › Editar › nova palavra-passe. Terá de a mudar no próximo acesso. |
| Perdeu-se o acesso de administração | Pare o serviço. Na pasta do projeto execute `python -c "from app import database as d; c=d.ligar(); c.execute(\"UPDATE utilizadores SET password_hash=?, mudar_password=1, ativo=1 WHERE numero='admin'\", (d.hash_password('admin'),)); c.commit()"` (com o Python do `.venv`) e entre com admin/admin. |
| Atualizei a partir da versão sem contas | Não é preciso fazer nada. A base de dados é migrada automaticamente e os registos antigos mantêm-se, sem vigilante associado. Entre com admin/admin. |
