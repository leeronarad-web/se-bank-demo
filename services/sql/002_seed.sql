-- Demo data. Idempotent: existing rows are left alone; transactions are generated once.
SET search_path = bank, public;

INSERT INTO employees (username, display_name, role, department, region, approval_limit) VALUES
  ('alice_admin',      'Alice Admin',     'admin',   'IT',              'US',   1000000),
  ('bob_manager',      'Bob Manager',     'manager', 'Finance',         'US',     10000),
  ('carol_analyst_eu', 'Carol Analyst',   'analyst', 'Finance',         'EU',         0),
  ('dave_support',     'Dave Support',    'support', 'CustomerService', 'US',         0),
  ('erin_auditor',     'Erin Auditor',    'auditor', 'Compliance',      'EU',         0),
  ('frank_no_role',    'Frank NoRole',    NULL,      'Marketing',       'APAC',       0),
  -- Not Cognito personas: they own customers and raise payments for others to approve.
  ('gina_ops',         'Gina Alvarez',    'manager', 'Operations',      'US',     50000),
  ('hugo_ops',         'Hugo Lindqvist',  'manager', 'Operations',      'EU',     25000),
  ('ivy_ops',          'Ivy Tan',         'manager', 'Operations',      'APAC',   20000)
ON CONFLICT (username) DO NOTHING;

INSERT INTO customers (id, full_name, segment, region, email, phone, tax_id, date_of_birth, address, kyc_status, risk_rating, relationship_manager) VALUES
  ('C-1001','Jordan Lee','retail','US','jordan.lee@example.com','+1 415 555 0142','123-45-6789','1986-03-14','218 Alder St, San Francisco, CA 94110','verified','low','bob_manager'),
  ('C-1002','Maya Patel','private','US','maya.patel@example.com','+1 212 555 0187','219-44-1093','1971-11-02','40 Riverside Dr, New York, NY 10024','verified','medium','gina_ops'),
  ('C-1003','Ethan Brooks','retail','US','ethan.brooks@example.com','+1 312 555 0119','301-22-8741','1994-07-23','1550 N Wells St, Chicago, IL 60610','verified','low','bob_manager'),
  ('C-1004','Brightline Logistics LLC','business','US','finance@brightline.example.com','+1 713 555 0160','84-2219034','2009-05-01','9 Port Rd, Houston, TX 77029','verified','medium','gina_ops'),
  ('C-1005','Sofia Ramirez','retail','US','sofia.ramirez@example.com','+1 305 555 0133','415-87-2290','1990-01-30','77 Coral Way, Miami, FL 33145','pending','low','bob_manager'),
  ('C-1006','Harper & Cole Architects','business','US','accounts@harpercole.example.com','+1 617 555 0171','27-5510983','2014-09-15','12 Beacon St, Boston, MA 02108','verified','low','gina_ops'),
  ('C-1007','William Chen','private','US','william.chen@example.com','+1 206 555 0124','502-31-7718','1968-06-09','3 Lakeview Ter, Seattle, WA 98112','verified','high','gina_ops'),
  ('C-1008','Olivia Turner','retail','US','olivia.turner@example.com','+1 503 555 0196','611-09-4425','1999-12-11','845 SE Ash St, Portland, OR 97214','verified','low','bob_manager'),
  ('C-1009','Daniel Okafor','retail','US','daniel.okafor@example.com','+1 404 555 0158','702-66-1834','1983-04-18','60 Peachtree Pl, Atlanta, GA 30309','expired','medium','bob_manager'),
  ('C-1010','Grace Kim','private','US','grace.kim@example.com','+1 310 555 0112','818-20-5567','1975-08-27','1200 Ocean Ave, Santa Monica, CA 90401','verified','low','gina_ops'),
  ('C-2001','Lukas Weber','retail','EU','lukas.weber@example.com','+49 30 5550 1842','DE 12 345 678 901','1988-02-05','Kastanienallee 21, 10435 Berlin','verified','low','hugo_ops'),
  ('C-2002','Amélie Laurent','private','EU','amelie.laurent@example.com','+33 1 5550 2290','FR 1 72 04 75 116 042','1972-04-19','14 Rue de Varenne, 75007 Paris','verified','medium','hugo_ops'),
  ('C-2003','Nordhavn Shipping ApS','business','EU','finance@nordhavn.example.com','+45 3555 0144','DK 38 22 91 04','2006-10-10','Pakhus 4, 2150 Nordhavn','verified','high','hugo_ops'),
  ('C-2004','Giulia Romano','retail','EU','giulia.romano@example.com','+39 02 5550 3381','RMNGLI91A41F205X','1991-01-01','Via Tortona 33, 20144 Milano','verified','low','hugo_ops'),
  ('C-2005','Pieter de Vries','retail','EU','pieter.devries@example.com','+31 20 555 0177','NL 1846 20 937','1985-09-12','Prinsengracht 501, 1016 HR Amsterdam','pending','low','hugo_ops'),
  ('C-2006','Isabel Fernández','private','EU','isabel.fernandez@example.com','+34 91 555 0136','ES 50839217-K','1969-03-08','Calle de Serrano 88, 28006 Madrid','verified','medium','hugo_ops'),
  ('C-2007','Atelier Moreau SARL','business','EU','compta@ateliermoreau.example.com','+33 4 5550 7712','FR 82 491 003 118','2012-06-20','5 Quai Saint-Antoine, 69002 Lyon','verified','low','hugo_ops'),
  ('C-2008','Katarzyna Nowak','retail','EU','katarzyna.nowak@example.com','+48 22 555 0163','PL 89042113548','1989-04-21','ul. Mokotowska 12, 00-561 Warszawa','verified','low','hugo_ops'),
  ('C-3001','Hiro Tanaka','retail','APAC','hiro.tanaka@example.com','+81 3 5550 4471','JP 4021-8873-1190','1992-10-03','2-14 Jingumae, Shibuya, Tokyo 150-0001','verified','low','ivy_ops'),
  ('C-3002','Mei Lin Wong','private','APAC','meilin.wong@example.com','+65 6555 0128','S7712039D','1977-05-16','8 Nassim Rd, Singapore 258376','verified','medium','ivy_ops'),
  ('C-3003','Coral Bay Trading Pty Ltd','business','APAC','accounts@coralbay.example.com','+61 7 5550 2201','AU 51 824 753 556','2011-03-01','22 Wharf St, Brisbane QLD 4000','verified','high','ivy_ops'),
  ('C-3004','Arjun Mehta','retail','APAC','arjun.mehta@example.com','+91 22 5550 9934','IN ABCPM1234F','1995-08-08','Flat 12, Carter Rd, Bandra, Mumbai 400050','pending','low','ivy_ops'),
  ('C-3005','Seo-yeon Park','retail','APAC','seoyeon.park@example.com','+82 2 555 0119','KR 960512-2345678','1996-05-12','17 Itaewon-ro, Yongsan-gu, Seoul','verified','low','ivy_ops'),
  ('C-3006','Liam O''Connor','private','APAC','liam.oconnor@example.com','+61 2 5550 6648','AU 412 883 102','1966-12-01','40 Wolseley Rd, Point Piper NSW 2027','verified','low','ivy_ops')
ON CONFLICT (id) DO NOTHING;

-- Accounts: every customer has checking; others depend on segment. IDs are numbered per region.
WITH kinds AS (
  SELECT c.id AS customer_id, c.full_name, c.region, c.segment, k.type, k.ord
  FROM customers c
  CROSS JOIN (VALUES ('checking',1),('savings',2),('brokerage',3),('credit_card',4),('mortgage',5)) AS k(type, ord)
  WHERE k.type = 'checking'
     OR (k.type = 'savings'     AND c.segment <> 'business')
     OR (k.type = 'brokerage'   AND c.segment = 'private')
     OR (k.type = 'credit_card' AND (c.segment = 'business' OR right(c.id,1) IN ('1','3','5','7')))
     OR (k.type = 'mortgage'    AND right(c.id,1) IN ('2','6'))
), numbered AS (
  SELECT *, row_number() OVER (PARTITION BY region ORDER BY customer_id, ord) AS n,
         (abs(hashtext(customer_id || type)) % 100000) / 100000.0 AS r
  FROM kinds
)
INSERT INTO accounts (id, customer_id, type, name, iban, currency, balance, status, region, classification, opened_at)
SELECT
  region || '-' || ((CASE region WHEN 'US' THEN 1000 WHEN 'EU' THEN 2000 ELSE 3000 END) + n),
  customer_id, type,
  CASE type WHEN 'checking' THEN 'Everyday Checking' WHEN 'savings' THEN 'High-Yield Savings'
            WHEN 'brokerage' THEN 'Wealth Portfolio' WHEN 'credit_card' THEN 'Kestrel Platinum Card'
            ELSE 'Home Mortgage' END,
  CASE region WHEN 'US' THEN 'US44KSTR' WHEN 'EU' THEN 'DE89KSTR' ELSE 'SG21KSTR' END
    || lpad(((CASE region WHEN 'US' THEN 1000 WHEN 'EU' THEN 2000 ELSE 3000 END) + n)::text, 6, '0') || '00' || ord,
  CASE region WHEN 'US' THEN 'USD' WHEN 'EU' THEN 'EUR' ELSE 'SGD' END,
  round((CASE type
    WHEN 'checking'    THEN 1500 + r * (CASE segment WHEN 'business' THEN 240000 WHEN 'private' THEN 90000 ELSE 14000 END)
    WHEN 'savings'     THEN 4000 + r * (CASE segment WHEN 'private' THEN 600000 ELSE 45000 END)
    WHEN 'brokerage'   THEN 250000 + r * 2400000
    WHEN 'credit_card' THEN -(r * 8000)
    ELSE -(180000 + r * 520000) END)::numeric, 2),
  CASE WHEN customer_id = 'C-1009' AND type = 'checking' THEN 'frozen' ELSE 'active' END,
  region,
  CASE WHEN segment = 'private' THEN 'private' ELSE 'standard' END,
  date '2015-01-01' + (r * 3500)::int
FROM numbered
ON CONFLICT (id) DO NOTHING;

-- Transactions: ~45 per account over the last 120 days, generated once, deterministic.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM bank.transactions) THEN
    PERFORM setseed(0.42);
    INSERT INTO bank.transactions (account_id, posted_at, amount, currency, description, category, counterparty, channel, flagged)
    SELECT a.id,
           now() - (g.i * interval '64 hours') - (random() * interval '20 hours'),
           CASE
             WHEN g.i % 15 = 0 AND a.type IN ('checking','savings') THEN round((2800 + random() * 6200)::numeric, 2)
             WHEN a.type = 'brokerage' THEN round(((random() - 0.45) * 18000)::numeric, 2)
             ELSE -round((m.lo + random() * (m.hi - m.lo))::numeric, 2)
           END,
           a.currency,
           CASE WHEN g.i % 15 = 0 AND a.type IN ('checking','savings') THEN 'Salary deposit'
                WHEN a.type = 'brokerage' THEN 'Portfolio rebalance'
                ELSE m.descr END,
           CASE WHEN g.i % 15 = 0 AND a.type IN ('checking','savings') THEN 'income'
                WHEN a.type = 'brokerage' THEN 'investments'
                ELSE m.category END,
           CASE WHEN g.i % 15 = 0 AND a.type IN ('checking','savings') THEN 'Employer payroll'
                WHEN a.type = 'brokerage' THEN 'Kestrel Securities'
                ELSE m.counterparty END,
           m.channel,
           (random() < 0.025)
    FROM bank.accounts a
    CROSS JOIN generate_series(1, 45) AS g(i)
    CROSS JOIN LATERAL (
      SELECT * FROM (VALUES
        ('Greenleaf Market',        'groceries',     'Greenleaf Market',        'card',          18, 160),
        ('Blue Fern Café',          'dining',        'Blue Fern Café',          'card',           6,  48),
        ('Metro Transit pass',      'transport',     'Metro Transit',           'card',           3,  95),
        ('Northside Utilities',     'utilities',     'Northside Utilities',     'direct_debit',  60, 240),
        ('Parkview Residences rent','housing',       'Parkview Residences',     'direct_debit', 1400, 3200),
        ('Cloudway Software',       'business',      'Cloudway Software',       'card',          29, 900),
        ('Harbor Fuel',             'transport',     'Harbor Fuel',             'card',          35, 120),
        ('City Pharmacy',           'health',        'City Pharmacy',           'card',           8,  85),
        ('ATM withdrawal',          'cash',          'Kestrel ATM',             'atm',           40, 400),
        ('Supplier invoice',        'business',      'Atlas Components',        'transfer',     900, 24000),
        ('Skyline Airlines',        'travel',        'Skyline Airlines',        'card',         180, 1900),
        ('Mortgage installment',    'housing',       'Kestrel Home Lending',    'direct_debit', 1800, 4200)
      ) AS t(descr, category, counterparty, channel, lo, hi)
      WHERE (a.type = 'mortgage') = (t.descr = 'Mortgage installment')
        AND (t.category <> 'business' OR a.customer_id IN (SELECT id FROM bank.customers WHERE segment = 'business'))
      ORDER BY random() + g.i * 0 LIMIT 1
    ) AS m;
  END IF;
END $$;

INSERT INTO payments (id, from_account, beneficiary_name, beneficiary_iban, amount, currency, reference, status, created_by, created_at, decided_by, decided_at, decision_note)
SELECT v.id, v.from_account, v.ben, v.iban, v.amount, a.currency, v.ref, v.status, v.created_by,
       now() - v.age, v.decided_by, CASE WHEN v.decided_by IS NULL THEN NULL ELSE now() - v.age + interval '3 hours' END, v.note
FROM (VALUES
  ('PAY-000901','US-1001','Parkview Residences','US44PARK00881200',     2400.00,'December rent','pending_approval','gina_ops',   interval '2 hours',  NULL, NULL),
  ('PAY-000902','US-1016','Atlas Components','US44ATLS00120044',        8750.00,'INV-7781','pending_approval','gina_ops',          interval '5 hours',  NULL, NULL),
  ('PAY-000903','US-1011','Steelworks Supply Co','US44STWK00031999',   15000.00,'PO 22-118','pending_approval','gina_ops',         interval '1 day',    NULL, NULL),
  ('PAY-000904','US-1019','Pacific Freight Lines','US44PFLN00660021',  48000.00,'Q4 freight settlement','pending_approval','bob_manager', interval '3 hours', NULL, NULL),
  ('PAY-000905','US-1008','Olivia Turner','US44KSTR00102000',            350.00,'Concert tickets','approved','bob_manager',         interval '6 days',   'gina_ops', 'Within limit'),
  ('PAY-000906','US-1027','Lakeside Motors','US44LKSM00500170',        32000.00,'Vehicle purchase','rejected','gina_ops',          interval '9 days',   'alice_admin', 'Beneficiary not verified'),
  ('PAY-000907','EU-2001','Hausverwaltung Mitte','DE89HVMT00004411',    1150.00,'Miete Dezember','pending_approval','hugo_ops',      interval '4 hours',  NULL, NULL),
  ('PAY-000908','EU-2008','Baltic Marine Services','DK50BMSV00090012',   12500.00,'Hull inspection','pending_approval','hugo_ops',     interval '20 hours', NULL, NULL),
  ('PAY-000909','EU-2004','Amélie Laurent','DE89KSTR00200300',          3200.00,'Gift','approved','hugo_ops',                       interval '12 days',  'alice_admin', 'Verified by phone'),
  ('PAY-000910','APAC-3001','Tokyo Gas','JP12TKGS00004411',              180.00,'Utilities','approved','ivy_ops',                    interval '7 days',   'ivy_ops', 'Auto'),
  ('PAY-000911','APAC-3008','Harbourline Imports','AU33HBLI00211000',   6800.00,'Container deposit','pending_approval','ivy_ops',   interval '8 hours',  NULL, NULL),
  ('PAY-000912','APAC-3015','Marina Yacht Club','SG21MYCC00012345',    26500.00,'Annual membership','pending_approval','ivy_ops',   interval '2 days',   NULL, NULL)
) AS v(id, from_account, ben, iban, amount, ref, status, created_by, age, decided_by, note)
JOIN accounts a ON a.id = v.from_account
ON CONFLICT (id) DO NOTHING;

INSERT INTO audit_events (at, actor, actor_type, service, action, resource, outcome, details)
SELECT * FROM (VALUES
  (now() - interval '2 days', 'gina_ops',     'user',    'payments-svc', 'payments.approve', 'PAY-000905', 'permit', '{"amount": 350}'::jsonb),
  (now() - interval '2 days', 'bob_manager',  'user',    'payments-svc', 'payments.approve', 'PAY-000904', 'deny',   '{"reason": "approver created the payment"}'::jsonb),
  (now() - interval '1 day',  'reporting-svc','service', 'reporting-svc','payments.read',    '/internal/payments', 'deny', '{"reason": "service edge not allowed"}'::jsonb),
  (now() - interval '5 hours','dave_support', 'user',    'customers-svc','customers.read',   'C-1001', 'permit', '{"masked": ["tax_id","date_of_birth","address"]}'::jsonb)
) AS v
WHERE NOT EXISTS (SELECT 1 FROM audit_events);
