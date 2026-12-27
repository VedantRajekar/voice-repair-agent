CREATE TABLE IF NOT EXISTS customers (
  id text PRIMARY KEY, name text NOT NULL, phone text NOT NULL,
  do_not_call boolean NOT NULL DEFAULT false);
CREATE TABLE IF NOT EXISTS technicians (id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS visits (
  id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
  visit_date date NOT NULL, slot text NOT NULL CHECK (slot IN ('09-11','11-13','14-16','16-18')),
  appliance text NOT NULL, status text NOT NULL DEFAULT 'booked');
CREATE TABLE IF NOT EXISTS waiting_list (
  id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
  priority int NOT NULL, preferred_slots text[] NOT NULL, problem text NOT NULL);
CREATE TABLE IF NOT EXISTS call_responses (
  id bigserial PRIMARY KEY, run_id text NOT NULL, ref text NOT NULL, attempt int NOT NULL,
  key_pressed text, outcome text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS schedule (
  id bigserial PRIMARY KEY, visit_date date NOT NULL,
  slot text NOT NULL CHECK (slot IN ('09-11','11-13','14-16','16-18')),
  technician_id text NOT NULL REFERENCES technicians,
  customer_id text NOT NULL REFERENCES customers,
  ref text NOT NULL, status text NOT NULL CHECK (status IN ('confirmed','held')),
  reason text NOT NULL,
  CONSTRAINT one_job_per_technician_slot UNIQUE (technician_id, visit_date, slot),
  CONSTRAINT one_booking_per_customer_day UNIQUE (customer_id, visit_date));
