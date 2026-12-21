#!/usr/bin/env bash
# =============================================================================
#  Portaria & Receção — instalador para Proxmox VE (cria um contentor LXC)
#
#  No shell do Proxmox (como root), um só comando:
#    bash -c "$(wget -qLO - https://github.com/kan0bi/portaria/raw/main/instalar-proxmox.sh)"
#
#  Ou a partir do ZIP (sem GitHub): copie portaria.zip para o Proxmox e execute
#    ZIP=/root/portaria.zip bash instalar-proxmox.sh
#
#  Todas as perguntas aceitam o valor sugerido com Enter. Também podem ser
#  respondidas por variáveis de ambiente (instalação sem perguntas), ex.:
#    CTID=120 REDE=192.168.1.50/24 GATEWAY=192.168.1.1 PORTA=80 SEM_PERGUNTAS=1 bash instalar-proxmox.sh
# =============================================================================
set -euo pipefail

REPO="${REPO:-kan0bi/portaria}"
RAMO="${RAMO:-main}"
APP="Portaria & Receção"

# ------------------------------------------------------------------ aspeto
VD=$'\e[32m'; AM=$'\e[33m'; VM=$'\e[31m'; AZ=$'\e[36m'; NG=$'\e[1m'; RS=$'\e[0m'
info()  { echo -e " ${AZ}•${RS} $*"; }
ok()    { echo -e " ${VD}✔${RS} $*"; }
aviso() { echo -e " ${AM}!${RS} $*"; }
erro()  { echo -e " ${VM}✘ $*${RS}" >&2; exit 1; }
trap 'echo; erro "A instalação parou na linha $LINENO. Corrija o problema e volte a executar."' ERR

perguntar() {  # perguntar VARIAVEL "Pergunta" "valor sugerido"
  local var="$1" texto="$2" sugerido="${3:-}" resposta
  if [[ -n "${!var:-}" ]]; then return; fi
  if [[ -n "${SEM_PERGUNTAS:-}" ]]; then printf -v "$var" '%s' "$sugerido"; return; fi
  read -r -p "   ${texto} [${sugerido}]: " resposta </dev/tty || true
  printf -v "$var" '%s' "${resposta:-$sugerido}"
}

clear 2>/dev/null || true
cat <<EOF
${NG}
   ┌─────────────────────────────────────────────────────────┐
   │   GRUPO NOVA IMAGEM — ${APP}                │
   │   Instalação num contentor LXC do Proxmox               │
   └─────────────────────────────────────────────────────────┘${RS}

EOF

# ------------------------------------------------------------- verificações
[[ $EUID -eq 0 ]] || erro "Execute como root no shell do Proxmox."
command -v pct >/dev/null && command -v pveam >/dev/null || erro "Este script tem de ser executado num servidor Proxmox VE."

if [[ -n "${ZIP:-}" ]]; then
  [[ -f "$ZIP" ]] || erro "Ficheiro ZIP não encontrado: $ZIP"
  FONTE="zip"
  info "Origem da aplicação: ficheiro ${NG}$ZIP${RS}"
else
  FONTE="github"
  info "Origem da aplicação: GitHub ${NG}${REPO}${RS} (ramo ${RAMO})"
  if ! wget -q --spider "https://github.com/${REPO}" 2>/dev/null && [[ -z "${GITHUB_TOKEN:-}" ]]; then
    aviso "O repositório ${REPO} não está acessível publicamente."
    aviso "Se for privado, defina GITHUB_TOKEN=...; ou instale a partir do ZIP com ZIP=/caminho/portaria.zip"
  fi
fi
echo

# --------------------------------------------------------------- perguntas
SUG_CTID="$(pvesh get /cluster/nextid 2>/dev/null || echo 120)"
mapfile -t ARMAZENS < <(pvesm status -content rootdir 2>/dev/null | awk 'NR>1 && $3=="active" {print $1}')
[[ ${#ARMAZENS[@]} -gt 0 ]] || erro "Nenhum armazenamento ativo aceita contentores (rootdir)."
SUG_ARM="${ARMAZENS[0]}"; for a in "${ARMAZENS[@]}"; do [[ "$a" == "local-lvm" ]] && SUG_ARM="local-lvm"; done
SUG_TPL_ARM="$(pvesm status -content vztmpl 2>/dev/null | awk 'NR>1 && $3=="active" {print $1; exit}')"
SUG_TPL_ARM="${SUG_TPL_ARM:-local}"
mapfile -t PONTES < <(ip -o link show type bridge 2>/dev/null | awk -F': ' '{print $2}' | cut -d@ -f1)
SUG_PONTE="${PONTES[0]:-vmbr0}"
SUG_TZ="$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo Europe/Lisbon)"

echo -e "${NG}Contentor${RS}"
perguntar CTID      "ID do contentor"                           "$SUG_CTID"
perguntar NOME_CT   "Nome (hostname)"                           "portaria"
perguntar ARMAZEM   "Armazenamento do disco (${ARMAZENS[*]})"   "$SUG_ARM"
perguntar DISCO     "Tamanho do disco em GB"                    "4"
perguntar RAM       "Memória RAM em MB"                         "512"
perguntar CPUS      "Núcleos de CPU"                            "1"
echo -e "\n${NG}Rede${RS} (o endereço que os postos da portaria vão usar)"
perguntar PONTE     "Bridge de rede (${PONTES[*]:-vmbr0})"      "$SUG_PONTE"
perguntar VLAN      "VLAN (vazio = sem VLAN)"                   ""
perguntar REDE      "IP fixo com máscara, ex. 192.168.1.50/24, ou dhcp" "dhcp"
if [[ "$REDE" != "dhcp" ]]; then
  [[ "$REDE" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}$ ]] || erro "IP inválido: use o formato 192.168.1.50/24"
  SUG_GW="$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}' || true)"
  perguntar GATEWAY "Gateway"                                   "${SUG_GW:-192.168.1.1}"
fi
perguntar PORTA     "Porta web (80 = endereço sem :porta)"      "80"
echo -e "\n${NG}Aplicação${RS}"
perguntar EMPRESA   "Nome da empresa"                           "Grupo Nova Imagem"
perguntar FUSO      "Fuso horário"                              "$SUG_TZ"
if [[ -z "${SENHA_CT:-}" ]]; then SENHA_CT="$(set +o pipefail; tr -dc 'A-Za-z0-9' </dev/urandom | head -c 14)"; fi

pct status "$CTID" &>/dev/null && erro "Já existe um contentor com o ID $CTID."
[[ "$PORTA" =~ ^[0-9]+$ ]] || erro "Porta inválida: $PORTA"

echo
info "Resumo: CT ${NG}$CTID${RS} (${NOME_CT}), ${DISCO} GB em ${ARMAZEM}, ${RAM} MB RAM, ${CPUS} CPU, rede ${REDE} em ${PONTE}${VLAN:+ (VLAN $VLAN)}, porta ${PORTA}"
if [[ -z "${SEM_PERGUNTAS:-}" ]]; then
  read -r -p "   Continuar com a instalação? [S/n]: " c </dev/tty || true
  [[ "${c,,}" =~ ^(n|nao|não)$ ]] && { echo "   Cancelado."; exit 0; }
fi
echo

# ----------------------------------------------------------------- modelo
# Debian 12 primeiro: é suportado por todas as versões do Proxmox 7 e 8.
# Versões mais recentes do Debian só são usadas se o Proxmox as aceitar.
DEBIAN="${DEBIAN:-12}"
info "A procurar modelos Debian…"
pveam update >/dev/null 2>&1 || aviso "Não foi possível atualizar a lista de modelos; a usar a lista local."
DISPONIVEIS="$(pveam available --section system 2>/dev/null | awk '{print $2}' | grep -E '^debian-1[2-9]-standard' | sort -V || true)"
LOCAIS="$(pveam list "$SUG_TPL_ARM" 2>/dev/null | awk -F'[/ ]' '/debian-1[2-9]-standard/ {print $2}' | sort -V || true)"
mapfile -t CANDIDATOS < <(
  { grep -E "^debian-${DEBIAN}-standard" <<<"$DISPONIVEIS"$'\n'"$LOCAIS" | sort -uV | tail -1
    grep -vE "^debian-${DEBIAN}-standard" <<<"$DISPONIVEIS" | sort -rV | awk -F- '!visto[$2]++'
  } | grep -v '^$' || true)
[[ ${#CANDIDATOS[@]} -gt 0 ]] || erro "Não encontrei nenhum modelo Debian 12 ou superior."

REDE_CFG="name=eth0,bridge=${PONTE},ip=${REDE}"
[[ "$REDE" != "dhcp" ]] && REDE_CFG+=",gw=${GATEWAY}"
[[ -n "$VLAN" ]] && REDE_CFG+=",tag=${VLAN}"

CRIADO=""
for MODELO in "${CANDIDATOS[@]}"; do
  if ! grep -q "$MODELO" <<<"$LOCAIS"; then
    info "A descarregar ${MODELO}…"
    pveam download "$SUG_TPL_ARM" "$MODELO" >/dev/null || { aviso "Falhou o download de $MODELO"; continue; }
  fi
  info "A criar o contentor ${CTID} com ${MODELO}…"
  if SAIDA="$(pct create "$CTID" "${SUG_TPL_ARM}:vztmpl/${MODELO}" \
      --hostname "$NOME_CT" --cores "$CPUS" --memory "$RAM" --swap 512 \
      --rootfs "${ARMAZEM}:${DISCO}" --net0 "$REDE_CFG" \
      --unprivileged 1 --features nesting=1 --onboot 1 --ostype debian \
      --password "$SENHA_CT" --tags "gni;portaria" \
      --description "Portaria & Receção — Grupo Nova Imagem. Atualizar: pct exec ${CTID} -- /usr/local/bin/portaria-atualizar" 2>&1)"; then
    CRIADO="$MODELO"; break
  fi
  if grep -qi "unsupported" <<<"$SAIDA"; then
    aviso "Este Proxmox não suporta ${MODELO%%_*}; a tentar outro modelo."
    pct destroy "$CTID" >/dev/null 2>&1 || true
    continue
  fi
  erro "Não foi possível criar o contentor: $SAIDA"
done
[[ -n "$CRIADO" ]] || erro "Nenhum modelo Debian disponível é suportado por esta versão do Proxmox (atualize o Proxmox ou instale o modelo Debian 12)."
ok "Contentor criado com $CRIADO"

pct start "$CTID"
info "A aguardar pela rede do contentor…"
for i in $(seq 1 40); do
  pct exec "$CTID" -- bash -c 'getent hosts deb.debian.org >/dev/null 2>&1' && break
  sleep 2
  [[ $i -eq 40 ]] && erro "O contentor não tem acesso à internet (necessário para instalar pacotes). Verifique gateway/DNS."
done
ok "Rede disponível"

# ------------------------------------------------- configuração do instalador
CONF="$(mktemp)"
{
  echo "FONTE=$FONTE"
  echo "REPO=$REPO"
  echo "RAMO=$RAMO"
  printf 'PORTA=%q\n' "$PORTA"
  printf 'EMPRESA=%q\n' "$EMPRESA"
  printf 'FUSO=%q\n' "$FUSO"
  printf 'GITHUB_TOKEN=%q\n' "${GITHUB_TOKEN:-}"
} >"$CONF"
pct push "$CTID" "$CONF" /etc/portaria-instalador.conf --perms 600
rm -f "$CONF"

# Script de instalação/atualização dentro do contentor (também fica como portaria-atualizar)
SETUP="$(mktemp)"
cat >"$SETUP" <<'SCRIPT_INTERNO'
#!/usr/bin/env bash
# portaria-atualizar — instala ou atualiza a aplicação, mantendo a base de dados e o .env
#   portaria-atualizar                    (versão mais recente do GitHub)
#   portaria-atualizar /tmp/portaria.zip  (a partir de um ZIP copiado para o contentor)
set -euo pipefail
source /etc/portaria-instalador.conf
DESTINO=/opt/portaria
ZIP_LOCAL="${1:-}"
export DEBIAN_FRONTEND=noninteractive
echo " • Fuso horário: $FUSO"
ln -sf "/usr/share/zoneinfo/$FUSO" /etc/localtime && echo "$FUSO" >/etc/timezone

if ! command -v rsync >/dev/null || ! python3 -c 'import venv' 2>/dev/null; then
  echo " • A instalar pacotes do sistema…"
  apt-get update -qq
  apt-get install -y -qq python3 python3-venv python3-pip curl ca-certificates unzip rsync tzdata >/dev/null
fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [[ -n "$ZIP_LOCAL" || "$FONTE" == "zip" ]]; then
  ZIP_LOCAL="${ZIP_LOCAL:-/tmp/portaria.zip}"
  [[ -f "$ZIP_LOCAL" ]] || { echo " ✘ ZIP não encontrado: $ZIP_LOCAL"; exit 1; }
  echo " • A extrair $ZIP_LOCAL…"
  unzip -q "$ZIP_LOCAL" -d "$TMP/src"
else
  echo " • A descarregar ${REPO} (${RAMO}) do GitHub…"
  AUT=(); [[ -n "${GITHUB_TOKEN:-}" ]] && AUT=(-H "Authorization: Bearer ${GITHUB_TOKEN}")
  curl -fsSL "${AUT[@]}" "https://api.github.com/repos/${REPO}/tarball/${RAMO}" -o "$TMP/src.tar.gz" \
    || { echo " ✘ Não foi possível descarregar do GitHub (repositório privado? defina GITHUB_TOKEN em /etc/portaria-instalador.conf)"; exit 1; }
  mkdir -p "$TMP/src" && tar -xzf "$TMP/src.tar.gz" -C "$TMP/src"
fi
ORIGEM="$(dirname "$(find "$TMP/src" -maxdepth 3 -name run.py -path '*/run.py' | head -1)")"
[[ -f "$ORIGEM/app/main.py" ]] || { echo " ✘ O pacote não contém a aplicação Portaria."; exit 1; }

id portaria &>/dev/null || useradd --system --home-dir "$DESTINO" --shell /usr/sbin/nologin portaria
mkdir -p "$DESTINO/data"

if [[ -f "$DESTINO/data/portaria.db" ]]; then
  COPIA="$DESTINO/data/backups/antes-de-atualizar-$(date +%Y%m%d-%H%M%S).tar.gz"
  mkdir -p "$DESTINO/data/backups"
  systemctl stop portaria 2>/dev/null || true
  tar -czf "$COPIA" -C "$DESTINO/data" --exclude backups . && echo " • Cópia dos dados: $COPIA"
fi

echo " • A copiar a aplicação…"
rsync -a --delete --exclude '.env' --exclude 'data/' --exclude '.venv/' --exclude '__pycache__/' "$ORIGEM/" "$DESTINO/"

echo " • A preparar o ambiente Python…"
[[ -x "$DESTINO/.venv/bin/python" ]] || python3 -m venv "$DESTINO/.venv"
"$DESTINO/.venv/bin/pip" install -q --upgrade pip
"$DESTINO/.venv/bin/pip" install -q -r "$DESTINO/requirements.txt"

if [[ ! -f "$DESTINO/.env" ]]; then
  cp "$DESTINO/.env.example" "$DESTINO/.env"
  PORTA="$PORTA" EMPRESA="$EMPRESA" python3 - "$DESTINO/.env" <<'PY'
import os, re, sys
caminho = sys.argv[1]
texto = open(caminho, encoding="utf-8").read()
for chave, valor in {"HOST": "0.0.0.0", "PORT": os.environ["PORTA"], "EMPRESA_NOME": os.environ["EMPRESA"]}.items():
    texto = re.sub(rf"^{chave}=.*$", f"{chave}={valor}", texto, flags=re.M)
open(caminho, "w", encoding="utf-8").write(texto)
PY
  chmod 600 "$DESTINO/.env"
fi
chown -R portaria:portaria "$DESTINO"

PORTA_ATUAL="$(awk -F= '/^PORT=/ {print $2}' "$DESTINO/.env")"
cat >/etc/systemd/system/portaria.service <<UNIT
[Unit]
Description=Portaria & Rececao (Grupo Nova Imagem)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=portaria
WorkingDirectory=${DESTINO}
ExecStart=${DESTINO}/.venv/bin/python run.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1
# permite usar a porta 80 sem correr como root
AmbientCapabilities=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ProtectSystem=full
ReadWritePaths=${DESTINO}

[Install]
WantedBy=multi-user.target
UNIT

# disponível também pelo nome curto, mesmo com o PATH reduzido do "pct exec"
ln -sf /usr/local/bin/portaria-atualizar /usr/bin/portaria-atualizar 2>/dev/null || true
systemctl daemon-reload
systemctl enable --now portaria >/dev/null 2>&1
systemctl restart portaria

for _ in $(seq 1 30); do
  curl -fs "http://127.0.0.1:${PORTA_ATUAL}/api/info" >/dev/null && break
  sleep 1
done
VERSAO="$(curl -fs "http://127.0.0.1:${PORTA_ATUAL}/api/info" | python3 -c 'import sys,json; print(json.load(sys.stdin)["versao"])' 2>/dev/null || echo '?')"
[[ "$VERSAO" != "?" ]] || { echo " ✘ O serviço não respondeu. Veja: journalctl -u portaria -n 50"; exit 1; }
echo " ✔ Portaria versão ${VERSAO} a funcionar na porta ${PORTA_ATUAL}"
SCRIPT_INTERNO

pct push "$CTID" "$SETUP" /usr/local/bin/portaria-atualizar --perms 755
rm -f "$SETUP"
if [[ "$FONTE" == "zip" ]]; then
  info "A copiar o ZIP para o contentor…"
  pct push "$CTID" "$ZIP" /tmp/portaria.zip
fi

info "A instalar a aplicação (pode demorar 1 a 3 minutos)…"
pct exec "$CTID" -- /usr/local/bin/portaria-atualizar

# ----------------------------------------------------------------- resumo
IP_CT="$(pct exec "$CTID" -- bash -c "hostname -I | awk '{print \$1}'")"
[[ "$PORTA" == "80" ]] && URL="http://${IP_CT}" || URL="http://${IP_CT}:${PORTA}"

cat <<EOF

${VD}${NG}   ✔ Instalação concluída${RS}

   Endereço para os postos da portaria:  ${NG}${URL}${RS}
   Primeiro acesso:                       número ${NG}admin${RS}, palavra-passe ${NG}admin${RS}
                                          (a aplicação obriga a mudar no primeiro acesso)

   Contentor:         CT ${CTID} (${NOME_CT}), arranca com o Proxmox
   Root do contentor: ${SENHA_CT}   ${AM}(guarde esta palavra-passe)${RS}

   Comandos úteis no Proxmox:
     pct exec ${CTID} -- /usr/local/bin/portaria-atualizar           atualizar a partir do GitHub
     pct push ${CTID} portaria.zip /tmp/portaria.zip && pct exec ${CTID} -- /usr/local/bin/portaria-atualizar /tmp/portaria.zip
                                                     atualizar a partir de um ZIP
     pct exec ${CTID} -- journalctl -u portaria -f   ver o registo do serviço
     pct exec ${CTID} -- nano /opt/portaria/.env     editar a configuração (depois: systemctl restart portaria)

   Os dados ficam em /opt/portaria/data (cópia diária automática em data/backups).
EOF
[[ "$REDE" == "dhcp" ]] && aviso "O IP foi atribuído por DHCP. Crie uma reserva no router/MikroTik para que não mude."
exit 0
