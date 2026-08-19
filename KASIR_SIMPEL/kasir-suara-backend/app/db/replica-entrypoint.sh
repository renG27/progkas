#!/bin/bash
set -e

# ==========================================
# FASE 4: ENTRYPOINT REPLICA
# ==========================================
# Kalau data directory masih kosong (container replica baru pertama kali
# jalan), tarik salinan penuh dari primary via pg_basebackup dengan flag
# -R (otomatis membuat standby.signal + primary_conninfo, jadi begitu
# postgres dijalankan setelah ini, replica langsung masuk mode standby
# dan mulai streaming WAL dari primary).
#
# Retry loop diperlukan karena saat docker-compose up pertama kali,
# container 'db' (primary) mungkin belum selesai initdb + siap menerima
# koneksi replication saat container ini mulai jalan.
if [ -z "$(ls -A "$PGDATA" 2>/dev/null)" ]; then
    echo "[replica] Data directory kosong -- menjalankan pg_basebackup dari primary (db)..."
    until PGPASSWORD="$REPLICATION_PASSWORD" pg_basebackup -h db -p 5432 -U replicator -D "$PGDATA" -Fp -Xs -P -R; do
        echo "[replica] Primary (db) belum siap menerima koneksi replication, retry dalam 5 detik..."
        sleep 5
    done
    chmod 700 "$PGDATA"
    echo "[replica] pg_basebackup selesai. standby.signal & primary_conninfo sudah otomatis dibuat."
fi

exec docker-entrypoint.sh postgres
