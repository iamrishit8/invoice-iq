-- One row for each upload or question that was about to call a model. Kept apart from invoices,
-- so deleting an upload does not give the visitor another one. The IP is only ever an HMAC.
CREATE TABLE usage_events (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visitor_id  uuid NOT NULL,
    ip_hash     text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('upload', 'question')),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX usage_events_created_at_idx ON usage_events (created_at);
