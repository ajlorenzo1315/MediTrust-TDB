#!/usr/bin/env bash
set -Eeuo pipefail
# MediTrust Consortium V4: orchestrator for the existing repository.
usage(){ cat <<'EOF'
Usage: bash scripts/run_meditrust_controlled.sh [qbft|hardhat|both] [--gas] [--no-failover]
       [--stop-legacy-qbft] [--release-hardhat-apps] [--stop-v4-qbft-for-gas]
       [--root PATH]
Default: qbft with controlled failover. Never stops Hardhat chain containers.
Environment: MIN_QBFT_MIB=5500 MIN_HARDHAT_MIB=1800 MIN_GAS_MIB=2200
             MIN_DISK_MIB=4096 QBFT_PREFIX=172.30.87 (or saved V4 prefix)
EOF
}
mode=qbft; gas=0; failover=1; stop_old=0; release=0; stop_gas=0; root=''
if [[ ${1:-} =~ ^(qbft|hardhat|both)$ ]]; then mode=$1; shift; fi
while (($#)); do case "$1" in
 --gas) gas=1;; --no-failover) failover=0;; --stop-legacy-qbft) stop_old=1;;
 --release-hardhat-apps) release=1;; --stop-v4-qbft-for-gas) stop_gas=1;;
 --root) shift; root=${1:?Missing root};; -h|--help) usage; exit 0;; *) usage; exit 2;; esac; shift; done
if [[ -z $root ]]; then
 if [[ -f scripts/run_all.sh && -f src/qbft-init.mjs ]]; then root=$PWD; else root=$(dirname -- "${BASH_SOURCE[0]}")/..; fi
fi
cd -- "$root"; ROOT=$(pwd -P); cd "$ROOT"
for f in scripts/run_all.sh scripts/start_qbft.sh docker-compose.qbft.yml src/qbft-init.mjs scripts/run_gas_docker.sh; do [[ -f $f ]] || { echo "Missing $f in $ROOT" >&2; exit 2; }; done
for cmd in docker python3 flock tee awk df realpath; do command -v "$cmd" >/dev/null || { echo "Missing $cmd"; exit 2; }; done
grep -q 31348 src/qbft-init.mjs || { echo 'Not V4'; exit 2; }
mkdir -p evidencias/control
# Host-wide lock for this user, including different copies of the repository.
exec 9>"/tmp/meditrust-v4-${UID}.lock"; flock -n 9 || { echo 'Another controlled campaign is running'; exit 3; }
OUT="$ROOT/evidencias/control/$(date -u +%Y%m%dT%H%M%SZ)-$$"; mkdir -p "$OUT"
exec > >(tee -a "$OUT/control.log") 2>&1
phase=preflight; monitor=''; active=''; STOPPED="$OUT/stopped-containers.txt"; touch "$STOPPED"
export CONTROL_OUT="$OUT"
export PORT=8082 QBFT_PORT=8083
export LAB_UID=$(id -u) LAB_GID=$(id -g)
export WALLET_RPC=0
snapshot(){
 { date -Is; free -m; df -h "$ROOT"; docker compose ls -a; docker ps -a --format '{{.Names}} {{.Status}}'; docker stats --no-stream; } > "$OUT/$1.txt" 2>&1 || true
}
finish(){
 local rc=$?; trap - EXIT; set +e
 [[ -z $monitor ]] || { kill "$monitor" 2>/dev/null; wait "$monitor" 2>/dev/null; }
 cd "$ROOT" || { echo "Repository inaccessible: $ROOT"; exit "$rc"; }
 # Restore only nodes normally temporarily stopped by the failover checks, and only if present.
 if [[ $active == qbft || $active == hardhat ]]; then
  local project=meditrust-consortium; local file=docker-compose.yml
  [[ $active != qbft ]] || { project=meditrust-consortium-qbft; file=docker-compose.qbft.yml; }
  if ((rc != 0 && failover)); then
   for service in ipfs-a node-d; do
    [[ $service != node-d || $active == qbft ]] || continue
    if grep -qx "$service" "$OUT/failover-running-$active.txt" 2>/dev/null; then
     docker compose -p "$project" -f "$file" start "$service" >> "$OUT/recovery.log" 2>&1 || true
    fi
   done
  fi
 fi
 snapshot final
 docker ps -aq | xargs -r docker inspect --format '{{.Name}} OOM={{.State.OOMKilled}} Exit={{.State.ExitCode}} Status={{.State.Status}}' > "$OUT/container-exits.txt" 2>&1
 printf 'exit=%s\nphase=%s\n' "$rc" "$phase" > "$OUT/status.txt"
 if ((rc==0)); then touch "$OUT/COMPLETE"; fi
 echo "Finished: $phase exit=$rc | $OUT"
 echo "Intentionally stopped containers (not automatically restarted): $STOPPED"
 exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT; trap 'exit 143' TERM

docker info >/dev/null; docker compose version
snapshot initial
# Refuse to silently switch existing target containers to another repository's bind mounts.
check_project_root(){
 local p=$1 id wd
 while IFS= read -r id; do
  [[ -n $id ]] || continue
  wd=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
  [[ -z $wd || $wd == '<no value>' || $(realpath -m "$wd") == "$ROOT" ]] || { echo "Project $p belongs to $wd; current root $ROOT. Use that root or resolve explicitly."; return 1; }
 done < <(docker ps -aq --filter "label=com.docker.compose.project=$p")
}
[[ $mode == qbft ]] || check_project_root meditrust-consortium
[[ $mode == hardhat ]] || check_project_root meditrust-consortium-qbft

# Patch exactly the V4 files, retaining legacy genesis and backup of original text.
python3 - "$OUT" <<'PY'
import pathlib,re,sys,shutil
out=pathlib.Path(sys.argv[1]); backup=out/'source-backup'; backup.mkdir()
for name in ['scripts/start_qbft.sh','docker-compose.qbft.yml','.gitignore','.dockerignore','scripts/run_all.sh']:
 p=pathlib.Path(name); s=p.read_text() if p.exists() else ''; t=s
 if name in ['scripts/start_qbft.sh','docker-compose.qbft.yml']:
  t=re.sub(r'(?<![\w-])\.qbft(?![\w-])','.qbft-v4',s)
 elif name in ['.gitignore','.dockerignore']:
  for line in ['.qbft/','.qbft-v4/','.auth/','evidencias/']:
   # Keep historical evidence tracked if already configured in git; only exclude backups there.
   if name=='.gitignore' and line=='evidencias/': continue
   if line not in t.splitlines(): t=t.rstrip()+'\n'+line+'\n'
  if name=='.gitignore' and 'evidencias/control/' not in t.splitlines(): t=t.rstrip()+'\nevidencias/control/\n'
 elif name=='scripts/run_all.sh':
  t=t.replace('cd "$(dirname "$0")/.."','cd "$(dirname "$0")/.."\nROOT=$(pwd -P)') if 'ROOT=$(pwd -P)' not in t else t
  t=t.replace('out="evidencias/consortium/','out="$ROOT/evidencias/consortium/')
  t=t.replace('\"${dc[@]}\" ps -a > \"$out/containers.txt\"', '\"${dc[@]}\" ps -a > \"$out/containers.txt\"\nif [[ -n ${CONTROL_OUT:-} ]]; then \"${dc[@]}\" ps --status running --services > \"$CONTROL_OUT/failover-running-$mode.txt\"; fi') if 'CONTROL_OUT/failover-running' not in t else t
  t=t.replace('python3 scripts/summarize_campaign.py "$out"','(cd "$ROOT" && python3 "$ROOT/scripts/summarize_campaign.py" "$out")')
 if t!=s:
  if p.exists():
   dest=backup/name; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
  p.write_text(t); print('Patched',name)
PY
bash -n scripts/start_qbft.sh scripts/run_all.sh
if [[ $mode != hardhat ]]; then
 # A manifest is immutable: reuse its prefix unless explicitly conflicting.
 if [[ -f .qbft-v4/manifest.json ]]; then
  saved=$(python3 -c 'import json; d=json.load(open(".qbft-v4/manifest.json")); assert d["chainId"]==31348 and len(d["nodes"])==4; print(d["prefix"])')
  [[ ${QBFT_PREFIX:-$saved} == "$saved" ]] || { echo 'QBFT_PREFIX differs from saved V4 manifest'; exit 4; }
  export QBFT_PREFIX=$saved
 else
  export QBFT_PREFIX=${QBFT_PREFIX:-172.30.87}
  # Existing V4 containers/volumes with no manifest may contain ledger state.
  [[ -z $(docker ps -aq --filter label=com.docker.compose.project=meditrust-consortium-qbft) && -z $(docker volume ls -q --filter label=com.docker.compose.project=meditrust-consortium-qbft) ]] || { echo 'V4 containers/volumes exist without local manifest; inspect before creating genesis'; exit 4; }
  if [[ -d .qbft-v4 && -n $(find .qbft-v4 -mindepth 1 -maxdepth 1 -print -quit) ]]; then echo 'Incomplete .qbft-v4 directory; inspect before retry'; exit 4; fi
 fi
 python3 - <<'PY'
import ipaddress,os,json,subprocess
net=ipaddress.ip_network(os.environ['QBFT_PREFIX']+'.0/24')
ids=subprocess.check_output(['docker','network','ls','-q'],text=True).split()
if ids:
 for n in json.loads(subprocess.check_output(['docker','network','inspect',*ids])):
  for c in n.get('IPAM',{}).get('Config',[]) or []:
   if not c.get('Subnet'):continue
   other=ipaddress.ip_network(c['Subnet'],strict=False)
   if other.version==4 and net.overlaps(other) and not (other==net and (n.get('Labels') or {}).get('com.docker.compose.project')=='meditrust-consortium-qbft' and (n.get('Labels') or {}).get('com.docker.compose.network')=='private'):
    raise SystemExit(f'Subnet conflict: {net} with {n["Name"]} {other}')
print('QBFT subnet OK:',net)
PY
fi
stop_ids(){ local id; for id in "$@"; do [[ -n $id ]] || continue; docker stop -t 45 "$id"; echo "$id" >> "$STOPPED"; done; }
if ((stop_old)); then
 mapfile -t ids < <(docker ps -q --filter label=com.docker.compose.project=meditrust-qbft --filter status=running); stop_ids "${ids[@]}"
fi
release_apps(){
 local p=$1 id service; local -a ids=()
 while IFS= read -r id; do
  [[ -n $id ]] || continue
  service=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' "$id")
  case "$service" in proxy|identity|clinical|pharmacy|scheduling|alerts|ipfs-a|ipfs-b) ids+=("$id");; esac
 done < <(docker ps -q --filter "label=com.docker.compose.project=$p" --filter status=running)
 stop_ids "${ids[@]}"
}
if ((release)); then release_apps meditrust; [[ $mode != qbft ]] || release_apps meditrust-consortium; fi
# Use both the WSL and Docker daemon memory readings as context; WSL is not necessarily the daemon host.
check_resources(){
 local need=$1 available disk
 available=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
 disk=$(df -Pm "$ROOT" | awk 'END {print $4}')
 echo "WSL available=${available}MiB (minimum $need); disk=${disk}MiB"
 docker info --format 'Docker daemon total memory: {{.MemTotal}} bytes'
 ((available >= need && disk >= ${MIN_DISK_MIB:-4096})) || { echo 'Insufficient resources; no new phase started. Free RAM/disk or adjust thresholds deliberately.'; return 1; }
}
( while true; do { date -Is; free -m; docker stats --no-stream; } >> "$OUT/resources.log" 2>&1; sleep 20; done ) & monitor=$!
run_lab(){
 local m=$1 need; local -a flags=()
 phase=$m; active=$m
 need=${MIN_HARDHAT_MIB:-1800}; [[ $m != qbft ]] || need=${MIN_QBFT_MIB:-5500}
 check_resources "$need"
 ((failover==0)) || flags+=(--failover)
 # run_all has its own new scenario and full per-campaign logs.
 bash "$ROOT/scripts/run_all.sh" "$m" "${flags[@]}" | tee "$OUT/$m.log"
 active=''
}
if [[ $mode == hardhat || $mode == both ]]; then run_lab hardhat; fi
if [[ $mode == both && $release == 1 ]]; then release_apps meditrust-consortium; fi
if [[ $mode == qbft || $mode == both ]]; then run_lab qbft; fi
if ((gas)); then
 phase=gas
 if ((stop_gas)) && [[ $mode != hardhat ]]; then
  mapfile -t ids < <(docker ps -q --filter label=com.docker.compose.project=meditrust-consortium-qbft --filter status=running); stop_ids "${ids[@]}"
 fi
 check_resources "${MIN_GAS_MIB:-2200}"
 bash "$ROOT/scripts/run_gas_docker.sh" "$OUT/gas" | tee "$OUT/gas.log"
fi
phase=complete
