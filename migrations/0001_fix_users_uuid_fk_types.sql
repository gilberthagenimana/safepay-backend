-- Migration 0001: fix UUID / VARCHAR foreign-key type mismatch on users.id
--
-- Problem: `users.id` is a native `uuid` column, but one or more foreign-key
-- columns referencing `users.id` were created as `character varying(36)`.
-- PostgreSQL rejects `FOREIGN KEY(col) REFERENCES users(id)` when `col` is
-- `varchar` and `users.id` is `uuid`:
--   psycopg2.errors.DatatypeMismatch: foreign key constraint ... cannot be implemented
--
-- Fix: convert every FK column that references `users.id` to `uuid`, matching
-- `users.id`. NON-DESTRUCTIVE: no tables dropped, no rows deleted, `users.id`
-- untouched, nullable/not-null, existing indexes, and `ON DELETE` actions are
-- preserved. Safe to run once; each step is guarded so re-running is a no-op.
--
-- ---------------------------------------------------------------------------
-- PRE-FLIGHT (run first; read-only). Every non-NULL value must be a canonical
-- UUID or PostgreSQL `::uuid` will fail (nothing is deleted on failure):
--
--   SELECT 'audit_logs.actor_user_id'        AS col, actor_user_id::text AS bad FROM audit_logs
--     WHERE actor_user_id IS NOT NULL AND actor_user_id::text !~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$';
--   -- repeat for each column below; investigate any rows returned before proceeding.
-- ---------------------------------------------------------------------------

BEGIN;

-- Confirm the referenced type (informational; should be `uuid`):
-- SELECT data_type FROM information_schema.columns WHERE table_name='users' AND column_name='id';

DO $$
DECLARE
    rec text[];
    -- (table, column, fk_name, on_delete) for every FK referencing users.id
    fks text[][] := ARRAY[
        ['audit_logs',               'actor_user_id',    'audit_logs_actor_user_id_fkey',          'NO ACTION'],
        ['auth_sessions',            'user_id',          'auth_sessions_user_id_fkey',             'NO ACTION'],
        ['behavioral_profiles',      'user_id',          'behavioral_profiles_user_id_fkey',       'NO ACTION'],
        ['case_files',               'subject_user_id',  'case_files_subject_user_id_fkey',        'NO ACTION'],
        ['case_files',               'opened_by_id',     'case_files_opened_by_id_fkey',           'NO ACTION'],
        ['case_files',               'assigned_to_id',   'case_files_assigned_to_id_fkey',         'NO ACTION'],
        ['detection_rules',          'created_by',       'detection_rules_created_by_fkey',        'SET NULL'],
        ['fraud_alerts',             'user_id',          'fraud_alerts_user_id_fkey',              'NO ACTION'],
        ['fraud_feedback',           'recorded_by',      'fraud_feedback_recorded_by_fkey',        'NO ACTION'],
        ['login_events',             'user_id',          'login_events_user_id_fkey',              'NO ACTION'],
        ['money_accounts',           'user_id',          'money_accounts_user_id_fkey',            'NO ACTION'],
        ['notification_preferences', 'user_id',          'notification_preferences_user_id_fkey',  'NO ACTION'],
        ['otp_codes',                'user_id',          'otp_codes_user_id_fkey',                 'NO ACTION'],
        ['password_resets',          'user_id',          'password_resets_user_id_fkey',           'NO ACTION'],
        ['recipient_verifications',  'requested_by',     'recipient_verifications_requested_by_fkey','NO ACTION'],
        ['transactions',             'sender_id',        'transactions_sender_id_fkey',            'NO ACTION'],
        ['transactions',             'recipient_user_id','transactions_recipient_user_id_fkey',    'NO ACTION'],
        ['trusted_devices',          'user_id',          'trusted_devices_user_id_fkey',           'NO ACTION'],
        ['wallets',                  'user_id',          'wallets_user_id_fkey',                   'NO ACTION']
    ];
    tbl text;
    col text;
    fk  text;
    ondel text;
    cur_type text;
BEGIN
    FOREACH rec SLICE 1 IN ARRAY fks LOOP
        tbl   := rec[1];
        col   := rec[2];
        fk    := rec[3];
        ondel := rec[4];

        -- Skip tables/columns that don't exist in this database.
        SELECT c.data_type INTO cur_type
        FROM information_schema.columns c
        WHERE c.table_schema = 'public' AND c.table_name = tbl AND c.column_name = col;

        IF cur_type IS NULL THEN
            CONTINUE;
        END IF;

        -- Nothing to do if already uuid.
        IF cur_type = 'uuid' THEN
            CONTINUE;
        END IF;

        -- Only fix the UUID/VARCHAR mismatch; leave other exotic types alone.
        IF cur_type NOT IN ('character varying', 'text', 'character') THEN
            RAISE NOTICE 'Skipping %.% (type %)', tbl, col, cur_type;
            CONTINUE;
        END IF;

        RAISE NOTICE 'Converting %.% from % to uuid', tbl, col, cur_type;

        -- Drop any existing FK on this column (name may vary); re-added below.
        EXECUTE format('ALTER TABLE public.%I DROP CONSTRAINT IF EXISTS %I', tbl, fk);

        -- Convert type; ::uuid fails loudly on non-UUID data (no data lost).
        EXECUTE format('ALTER TABLE public.%I ALTER COLUMN %I TYPE uuid USING %I::uuid', tbl, col, col);

        -- Re-add FK with identical nullability + ON DELETE behaviour.
        EXECUTE format(
            'ALTER TABLE public.%I ADD CONSTRAINT %I FOREIGN KEY (%I) REFERENCES public.users (id) ON DELETE %s',
            tbl, fk, col, ondel
        );
    END LOOP;
END $$;

COMMIT;
