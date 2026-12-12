#!/usr/bin/env bash
# 每日备份。在仓库根目录执行：bash deploy/backup.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

read_env() {
  local key="$1"
  local file="$2"
  local line val
  line="$(grep -E "^${key}=" "$file" | tail -n 1 || true)"
  if [[ -z "$line" ]]; then
    log "deploy/.env 里没有 ${key}"
    exit 1
  fi
  val="${line#*=}"
  val="${val%$'\r'}"
  if [[ "$val" == \"*\" && "$val" == *\" ]]; then
    val="${val:1:${#val}-2}"
  elif [[ "$val" == \'*\' && "$val" == *\' ]]; then
    val="${val:1:${#val}-2}"
  fi
  printf '%s' "$val"
}

ENV_FILE="$ROOT/deploy/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  log "找不到 deploy/.env"
  exit 1
fi

POSTGRES_USER="$(read_env POSTGRES_USER "$ENV_FILE")"
POSTGRES_DB="$(read_env POSTGRES_DB "$ENV_FILE")"
if [[ -z "$POSTGRES_USER" || -z "$POSTGRES_DB" ]]; then
  log "POSTGRES_USER 或 POSTGRES_DB 为空"
  exit 1
fi

mkdir -p "$ROOT/deploy/backups"
STAMP="$(date '+%Y%m%d-%H%M')"
OUT="$ROOT/deploy/backups/gojo-${STAMP}.tar"
TAR_TMP="${OUT}.tmp"
STAGE="$(mktemp -d "$ROOT/deploy/backups/.stage-${STAMP}.XXXXXX")"
DUMP="$STAGE/gojo.dump"
COMPOSE=(docker compose --project-directory deploy -f deploy/docker-compose.yml)

cleanup_tmp() {
  status=$?
  rm -rf "$STAGE"
  if [[ $status -ne 0 ]]; then
    rm -f "$TAR_TMP"
  fi
  return "$status"
}
trap cleanup_tmp EXIT

log "开始导出 ${POSTGRES_DB}（用户 ${POSTGRES_USER}）"
"${COMPOSE[@]}" exec -T db \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$DUMP"

log "检查导出文件大小"
SIZE="$(wc -c < "$DUMP" | tr -d '[:space:]')"
if [[ -z "$SIZE" || "$SIZE" -le 0 ]]; then
  log "导出文件大小为 0，失败"
  exit 1
fi

log "用 pg_restore --list 校验导出文件"
"${COMPOSE[@]}" exec -T db \
  sh -c 'cat > /tmp/gojo-backup-validate.dump && pg_restore --list /tmp/gojo-backup-validate.dump >/dev/null; status=$?; rm -f /tmp/gojo-backup-validate.dump; exit $status' \
  < "$DUMP"

UPLOAD_IN_APP="$("${COMPOSE[@]}" exec -T app sh -c 'printf %s "${UPLOAD_DIR:-/data/uploads}"' | tr -d '\r\n')"
log "打包图片目录 ${UPLOAD_IN_APP}"
mkdir -p "$STAGE/uploads"
"${COMPOSE[@]}" exec -T app tar -C "$UPLOAD_IN_APP" -cf - . | tar -C "$STAGE/uploads" -xf -

tar -C "$STAGE" -cf "$TAR_TMP" gojo.dump uploads
mv "$TAR_TMP" "$OUT"
log "备份完成 ${OUT}（数据库 ${SIZE} 字节）"

log "删除 14 天前的备份"
find "$ROOT/deploy/backups" \( -name '*.tar' -o -name '*.dump' \) -type f -mtime +14 -print -delete

log "删除 1 天前残留的 tmp"
find "$ROOT/deploy/backups" -name '*.tmp' -type f -mtime +1 -print -delete

if [[ -z "${COS_BUCKET+x}" ]]; then
  cos_line="$(grep -E '^COS_BUCKET=' "$ENV_FILE" | tail -n 1 || true)"
  if [[ -n "$cos_line" ]]; then
    COS_BUCKET="$(read_env COS_BUCKET "$ENV_FILE")"
    log "从 deploy/.env 读取 COS_BUCKET"
  else
    COS_BUCKET=""
  fi
fi

if [[ -n "${COS_BUCKET:-}" ]] && command -v coscli >/dev/null 2>&1; then
  log "上传到 cos://${COS_BUCKET}/gojo-backups/"
  coscli cp "$OUT" "cos://${COS_BUCKET}/gojo-backups/"
  log "上传完成"
else
  log "未配置 COS_BUCKET 或系统里没有 coscli，跳过上传"
fi

log "备份结束"
