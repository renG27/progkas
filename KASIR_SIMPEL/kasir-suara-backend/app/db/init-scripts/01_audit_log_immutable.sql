-- ==========================================
-- FASE 4: AUDIT LOG IMMUTABLE DI LEVEL DATABASE
-- ==========================================
-- Sebelumnya, "immutable" cuma komentar di model SQLAlchemy -- level
-- aplikasi bisa saja (sengaja atau tidak sengaja, misal lewat script
-- cleanup_db.py) tetap UPDATE/DELETE tabel ini. Sekarang ditegakkan
-- oleh Postgres sendiri: trigger ini akan MENOLAK setiap UPDATE atau
-- DELETE ke admin_audit_logs, apa pun yang memanggilnya (aplikasi,
-- psql manual, bahkan admin yang keliru).
--
-- File ini otomatis dijalankan oleh image postgres:15-alpine saat
-- volume data db MASIH KOSONG (first init) lewat mekanisme
-- docker-entrypoint-initdb.d. Karena app juga membuat tabel ini lewat
-- Base.metadata.create_all() saat startup, trigger di bawah dibuat
-- kondisional (DO block) supaya tidak error kalau tabel belum ada saat
-- db baru pertama kali nyala sebelum backend sempat jalan.

CREATE OR REPLACE FUNCTION reject_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'admin_audit_logs bersifat immutable: operasi % tidak diizinkan (baris id=%)',
        TG_OP,
        COALESCE(OLD.id::text, 'unknown');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Trigger dipasang di sini lewat event trigger DDL, supaya otomatis
-- terpasang begitu tabel admin_audit_logs benar-benar dibuat oleh
-- backend (create_all), tanpa perlu urutan startup yang rewel.
CREATE OR REPLACE FUNCTION attach_audit_log_trigger()
RETURNS event_trigger AS $$
DECLARE
    obj record;
BEGIN
    FOR obj IN SELECT * FROM pg_event_trigger_ddl_commands()
    LOOP
        IF obj.object_identity = 'public.admin_audit_logs' AND obj.command_tag = 'CREATE TABLE' THEN
            EXECUTE 'DROP TRIGGER IF EXISTS trg_audit_log_immutable ON admin_audit_logs';
            EXECUTE '
                CREATE TRIGGER trg_audit_log_immutable
                BEFORE UPDATE OR DELETE ON admin_audit_logs
                FOR EACH ROW EXECUTE FUNCTION reject_audit_log_mutation()
            ';
        END IF;
    END LOOP;
END;
$$ LANGUAGE plpgsql;

DROP EVENT TRIGGER IF EXISTS trg_attach_audit_log_immutable;
CREATE EVENT TRIGGER trg_attach_audit_log_immutable
    ON ddl_command_end
    WHEN TAG IN ('CREATE TABLE')
EXECUTE FUNCTION attach_audit_log_trigger();
