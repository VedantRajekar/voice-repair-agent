"""PostgreSQL holds the system of record; MongoDB holds documents. MemoryStore is for tests."""
from pathlib import Path

from app.config import get

ROOT = Path(__file__).resolve().parent.parent
COLLECTIONS = ("transcripts", "extractions", "decision_logs")


class MemoryStore:
    def __init__(self):
        self.schedule, self.responses, self.opted_out = [], [], set()
        self.docs = {name: [] for name in COLLECTIONS}

    def seed(self, data, date, keep_optouts=False):
        self.schedule, self.responses = [], []
        if not keep_optouts:
            self.opted_out = set()

    def opt_outs(self):
        return set(self.opted_out)

    def book(self, row: dict, date: str) -> bool:
        clash = any(s["slot"] == row["slot"] and (s["technician_id"] == row["technician_id"]
                    or s["customer_id"] == row["customer_id"]) for s in self.schedule)
        if not clash:
            self.schedule.append(row)
        return not clash

    def save_results(self, run_id, date, responses, decisions, opted_out):
        self.responses = responses
        self.opted_out |= set(opted_out)

    def save_docs(self, collection, docs):
        self.docs[collection] += docs


class DatabaseStore:
    def __init__(self):
        import psycopg
        from pymongo import MongoClient
        self.pg = psycopg.connect(get("POSTGRES_DSN", "postgresql://repair:repair@localhost:5432/repair"),
                                  autocommit=True, connect_timeout=5)
        self.pg.execute((ROOT / "db" / "schema.sql").read_text())
        client = MongoClient(get("MONGO_URL", "mongodb://localhost:27017"), serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        self.mongo = client[get("MONGO_DB", "repair")]

    def seed(self, data, date, keep_optouts=False):
        """Reset the demo day. Opt-outs survive only with keep_optouts."""
        run = self.pg.execute
        with self.pg.transaction():
            run("DELETE FROM schedule WHERE visit_date = %s", [date])
            for t in data["technicians"]:
                run("INSERT INTO technicians VALUES (%s,%s) ON CONFLICT DO NOTHING", [t["id"], t["name"]])
            for c in data["customers"]:
                run("INSERT INTO customers (id,name,phone) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    [c["id"], c["name"], c["phone"]])
            if not keep_optouts:
                run("UPDATE customers SET do_not_call = false")
            for v in data["visits"]:
                run("INSERT INTO visits (id,customer_id,visit_date,slot,appliance) VALUES (%s,%s,%s,%s,%s) "
                    "ON CONFLICT (id) DO UPDATE SET visit_date=excluded.visit_date, slot=excluded.slot, status='booked'",
                    [v["id"], v["customer_id"], date, v["slot"], v["appliance"]])
            for w in data["waiting_list"]:
                run("INSERT INTO waiting_list VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    [w["id"], w["customer_id"], w["priority"], w["preferred_slots"], w["problem"]])

    def opt_outs(self):
        return {r[0] for r in self.pg.execute("SELECT id FROM customers WHERE do_not_call").fetchall()}

    def book(self, row: dict, date: str) -> bool:
        """Atomic: the unique constraints reject a second booking even under concurrency."""
        done = self.pg.execute(
            "INSERT INTO schedule (visit_date,slot,technician_id,customer_id,ref,status,reason) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
            [date, row["slot"], row["technician_id"], row["customer_id"], row["ref"],
             row["status"], row["reason"]]).fetchone()
        return done is not None

    def save_results(self, run_id, date, responses, decisions, opted_out):
        with self.pg.transaction():
            for r in responses:
                self.pg.execute("INSERT INTO call_responses (run_id,ref,attempt,key_pressed,outcome) "
                                "VALUES (%s,%s,%s,%s,%s)", [run_id, r["ref"], r["attempt"], r["key"], r["outcome"]])
            for d in decisions:
                self.pg.execute("UPDATE visits SET status=%s WHERE id=%s", [d["status"], d["ref"]])
            for customer in opted_out:
                self.pg.execute("UPDATE customers SET do_not_call = true WHERE id = %s", [customer])

    def save_docs(self, collection, docs):
        if docs:
            self.mongo[collection].insert_many([dict(d) for d in docs])
