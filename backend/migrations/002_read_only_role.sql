-- The user the chat tools connect as. It can read invoices and nothing else.
-- It has no password here: the repo is public, so app/migrate.py sets one from the environment.
DO $$
BEGIN
    -- Roles belong to the whole server, so another database may have created it already.
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'invoiceiq_reader') THEN
        CREATE ROLE invoiceiq_reader LOGIN;
    END IF;
END
$$;

ALTER ROLE invoiceiq_reader SET default_transaction_read_only = on;
ALTER ROLE invoiceiq_reader SET statement_timeout = '5s';

-- llm_calls is left out on purpose.
GRANT SELECT ON invoices, line_items TO invoiceiq_reader;
