-- Read-only views for the PlainID Policy Information Point (PIP).
-- PlainID reads identity and asset attributes from here; it never sees PII.
CREATE SCHEMA IF NOT EXISTS pip;

CREATE OR REPLACE VIEW pip.employee_attributes AS
  SELECT username, role, department, region, approval_limit, active
  FROM bank.employees;

CREATE OR REPLACE VIEW pip.account_attributes AS
  SELECT a.id AS account_id, a.region, a.classification, a.type, a.status,
         c.segment AS customer_segment, c.risk_rating, c.relationship_manager
  FROM bank.accounts a JOIN bank.customers c ON c.id = a.customer_id;

CREATE OR REPLACE VIEW pip.customer_attributes AS
  SELECT id AS customer_id, region, segment, risk_rating, kyc_status, relationship_manager
  FROM bank.customers;

CREATE OR REPLACE VIEW pip.payment_attributes AS
  SELECT p.id AS payment_id, p.amount, p.currency, p.status, p.created_by, a.region, a.classification
  FROM bank.payments p JOIN bank.accounts a ON a.id = p.from_account;

-- The plainid_pip login role and its grants are created by bank/migrate.py,
-- which sets its password from PIP_DB_PASSWORD.
