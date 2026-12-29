CREATE TABLE invoices (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    file_sha256     char(64) NOT NULL UNIQUE,
    -- Extracted fields are nullable: what the invoice does not print is never guessed.
    vendor          text,
    invoice_number  text,
    invoice_date    date,
    currency        char(3),
    subtotal        numeric(14, 2),
    tax             numeric(14, 2),
    other_charges   numeric(14, 2),
    total           numeric(14, 2),
    status          text NOT NULL CHECK (status IN ('ok', 'needs_review', 'reviewed')),
    review_reasons  text[] NOT NULL DEFAULT '{}',
    source_kind     text NOT NULL CHECK (source_kind IN ('pdf_text', 'image')),
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX invoices_invoice_date_idx ON invoices (invoice_date);

CREATE TABLE line_items (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    invoice_id   uuid NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    position     integer NOT NULL,
    description  text,
    quantity     numeric(14, 3),
    unit_price   numeric(14, 4),
    amount       numeric(14, 2),
    UNIQUE (invoice_id, position)
);

-- One row per attempt, including failed ones. Never holds prompt or invoice text.
CREATE TABLE llm_calls (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at      timestamptz NOT NULL DEFAULT now(),
    purpose         text NOT NULL CHECK (purpose IN ('extract', 'chat', 'eval')),
    invoice_id      uuid REFERENCES invoices (id) ON DELETE SET NULL,
    model           text NOT NULL,
    prompt_version  text NOT NULL,
    input_tokens    integer,
    output_tokens   integer,
    cached_tokens   integer,
    cost_usd        numeric(12, 8),
    list_price_usd  numeric(12, 8),
    latency_ms      integer NOT NULL,
    status          text NOT NULL,
    error           text
);
