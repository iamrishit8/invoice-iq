-- Each browser is a visitor. It sees its own uploads and the demo invoices, nothing else.
-- Rows saved before this have no visitor: they stay in the table but nobody can see them.
ALTER TABLE invoices
    ADD COLUMN visitor_id uuid,
    ADD COLUMN is_demo boolean NOT NULL DEFAULT false;

-- One visitor's upload must not answer, or block, another's upload of the same file.
ALTER TABLE invoices DROP CONSTRAINT invoices_file_sha256_key;
ALTER TABLE invoices
    ADD CONSTRAINT invoices_visitor_file_key UNIQUE NULLS NOT DISTINCT (visitor_id, file_sha256);

ALTER TABLE llm_calls ADD COLUMN visitor_id uuid;

-- A second wall for the chat tools, in case a query forgets its filter. The app's own user
-- owns the tables, so it is not subject to these and must filter in every query.
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
CREATE POLICY reader_sees_own_and_demo ON invoices FOR SELECT TO invoiceiq_reader
    USING (is_demo OR visitor_id = NULLIF(current_setting('app.visitor_id', true), '')::uuid);

-- The subquery is filtered by the policy above, so items follow their invoice.
ALTER TABLE line_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY reader_sees_items_of_visible ON line_items FOR SELECT TO invoiceiq_reader
    USING (EXISTS (SELECT 1 FROM invoices WHERE invoices.id = line_items.invoice_id));
