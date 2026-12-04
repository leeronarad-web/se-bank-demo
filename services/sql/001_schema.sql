-- Kestrel Bank schema. Idempotent: safe to run on every deploy.
CREATE SCHEMA IF NOT EXISTS bank;
SET search_path = bank, public;

CREATE TABLE IF NOT EXISTS employees (
  username        text PRIMARY KEY,             -- = Cognito username
  display_name    text NOT NULL,
  role            text,                          -- admin | manager | analyst | support | auditor | NULL
  department      text NOT NULL,
  region          text NOT NULL CHECK (region IN ('US','EU','APAC')),
  approval_limit  numeric(14,2) NOT NULL DEFAULT 0,  -- max payment amount this person may approve
  active          boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS customers (
  id                   text PRIMARY KEY,         -- C-1001
  full_name            text NOT NULL,
  segment              text NOT NULL CHECK (segment IN ('retail','business','private')),
  region               text NOT NULL CHECK (region IN ('US','EU','APAC')),
  email                text NOT NULL,
  phone                text NOT NULL,
  tax_id               text NOT NULL,            -- SSN / national ID: PII
  date_of_birth        date NOT NULL,            -- PII
  address              text NOT NULL,            -- PII
  kyc_status           text NOT NULL CHECK (kyc_status IN ('verified','pending','expired')),
  risk_rating          text NOT NULL CHECK (risk_rating IN ('low','medium','high')),
  relationship_manager text REFERENCES employees(username),
  created_at           timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS accounts (
  id              text PRIMARY KEY,              -- US-1001, EU-2001, APAC-3001
  customer_id     text NOT NULL REFERENCES customers(id),
  type            text NOT NULL CHECK (type IN ('checking','savings','credit_card','mortgage','brokerage')),
  name            text NOT NULL,
  iban            text NOT NULL UNIQUE,
  currency        text NOT NULL,
  balance         numeric(14,2) NOT NULL,
  status          text NOT NULL CHECK (status IN ('active','frozen','closed')),
  region          text NOT NULL CHECK (region IN ('US','EU','APAC')),
  classification  text NOT NULL CHECK (classification IN ('standard','private')),
  opened_at       date NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
  id            bigserial PRIMARY KEY,
  account_id    text NOT NULL REFERENCES accounts(id),
  posted_at     timestamptz NOT NULL,
  amount        numeric(14,2) NOT NULL,          -- negative = debit
  currency      text NOT NULL,
  description   text NOT NULL,
  category      text NOT NULL,
  counterparty  text NOT NULL,
  channel       text NOT NULL CHECK (channel IN ('card','transfer','atm','direct_debit','branch')),
  flagged       boolean NOT NULL DEFAULT false   -- fraud/AML review flag
);
CREATE INDEX IF NOT EXISTS transactions_account_posted ON transactions (account_id, posted_at DESC);

CREATE TABLE IF NOT EXISTS payments (
  id                text PRIMARY KEY,            -- PAY-000123
  from_account      text NOT NULL REFERENCES accounts(id),
  beneficiary_name  text NOT NULL,
  beneficiary_iban  text NOT NULL,
  amount            numeric(14,2) NOT NULL CHECK (amount > 0),
  currency          text NOT NULL,
  reference         text NOT NULL DEFAULT '',
  status            text NOT NULL CHECK (status IN ('pending_approval','approved','rejected')),
  created_by        text NOT NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),
  decided_by        text,
  decided_at        timestamptz,
  decision_note     text
);
CREATE SEQUENCE IF NOT EXISTS payment_seq START 1000;

CREATE TABLE IF NOT EXISTS audit_events (
  id          bigserial PRIMARY KEY,
  at          timestamptz NOT NULL DEFAULT now(),
  actor       text NOT NULL,
  actor_type  text NOT NULL CHECK (actor_type IN ('user','service')),
  service     text NOT NULL,
  action      text NOT NULL,
  resource    text NOT NULL,
  outcome     text NOT NULL CHECK (outcome IN ('permit','deny')),
  details     jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS audit_events_at ON audit_events (at DESC);
