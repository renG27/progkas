#!/bin/bash
set -e

# ==========================================
# FASE 4: SETUP ROLE REPLICATION (PRIMARY)
# ==========================================
# Dijalankan otomatis oleh image postgres:15-alpine lewat mekanisme
# docker-entrypoint-initdb.d, HANYA saat volume data db masih kosong
# (first init). Membuat role khusus untuk streaming replication, dan
# mengizinkan koneksi replication dari db_replica lewat pg_hba.conf.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD '${REPLICATION_PASSWORD}';
EOSQL

echo "host replication replicator all md5" >> "$PGDATA/pg_hba.conf"

echo "[init] Role 'replicator' dibuat & pg_hba.conf diupdate untuk streaming replication."
