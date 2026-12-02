"""
Generate the CloudDesk dataset: a fictional B2B helpdesk SaaS company.

Deterministic (fixed random seed), so everyone who runs it gets the same numbers.
Usage:  uv run python data/generate_data.py
Creates data/clouddesk.db (SQLite).
"""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "clouddesk.db"
SEED = 1404
START = date(2024, 1, 1)
END = date(2026, 11, 30)  # last full month in the data: 2026-11

PLANS = [
    (1, "Starter", 29.0),
    (2, "Growth", 99.0),
    (3, "Business", 299.0),
]
COUNTRIES = [("India", 0.28), ("United States", 0.24), ("United Kingdom", 0.12), ("Germany", 0.10),
             ("Brazil", 0.08), ("Australia", 0.07), ("Singapore", 0.06), ("Canada", 0.05)]
INDUSTRIES = ["E-commerce", "SaaS", "Education", "Healthcare", "Fintech", "Travel", "Logistics"]
CHANNELS = [("organic", 0.30), ("paid_search", 0.25), ("referral", 0.18), ("partner", 0.12),
            ("outbound", 0.10), ("social", 0.05)]
TICKET_CATEGORIES = ["billing", "bug", "how-to", "integration", "account", "feature-request"]
NAME_PARTS_A = ["Blue", "Nova", "Bright", "Swift", "Prime", "Urban", "Green", "Peak", "Silver", "Metro",
                "Lotus", "Apex", "Cedar", "Orbit", "Pixel", "Harbor", "Summit", "Vertex", "Coral", "Atlas"]
NAME_PARTS_B = ["Labs", "Retail", "Health", "Logistics", "Learning", "Pay", "Travels", "Systems",
                "Foods", "Studio", "Works", "Commerce", "Cloud", "Analytics", "Mart"]

SCHEMA = """
CREATE TABLE plans (
    plan_id INTEGER PRIMARY KEY,
    plan_name TEXT NOT NULL,
    monthly_price REAL NOT NULL
);
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    company_name TEXT NOT NULL,
    contact_email TEXT NOT NULL,          -- PII: blocked for the AI
    country TEXT NOT NULL,
    industry TEXT NOT NULL,
    acquisition_channel TEXT NOT NULL,
    signup_date TEXT NOT NULL
);
CREATE TABLE subscriptions (
    subscription_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    plan_id INTEGER NOT NULL REFERENCES plans(plan_id),
    seats INTEGER NOT NULL,
    mrr REAL NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT                          -- NULL = still active
);
CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    payment_date TEXT NOT NULL,
    amount REAL NOT NULL,
    status TEXT NOT NULL                   -- paid | failed | refunded
);
CREATE TABLE support_tickets (
    ticket_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    created_at TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,                -- low | medium | high
    resolution_hours REAL NOT NULL,
    csat INTEGER                           -- 1-5, NULL = no survey answer
);
"""


def weighted(rng, pairs):
    values, weights = zip(*pairs)
    return rng.choices(values, weights=weights, k=1)[0]


def month_starts(start, end):
    d = date(start.year, start.month, 1)
    while d <= end:
        yield d
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def _active_on(sub, day: str) -> bool:
    return sub[5] <= day and (sub[6] is None or sub[6] > day)


def apply_story(subs, customers, sub_id):
    """Plant two events in the data (with their own random seed, so they are reproducible):

    1. June 2026 - seat expansion: about 30% of Business-plan customers add 3-10 seats mid-month.
    2. October 2026 - churn spike: a competitor's discount campaign targets Growth-plan customers who came
       through paid search; about 70% of them cancel during October. MRR drops that month.
    """
    rng = random.Random(SEED + 1)
    channel = {c[0]: c[5] for c in customers}
    price = {p[0]: p[2] for p in PLANS}
    out = []

    for sub in subs:
        s_id, c_id, plan_id, seats, mrr, start, end = sub
        # Event 1: Business expansion on 2026-06-15
        if plan_id == 3 and _active_on(sub, "2026-06-15") and start < "2026-06-01" and rng.random() < 0.30:
            new_seats = seats + rng.randint(3, 10)
            new_mrr = round(price[3] * new_seats * (0.9 if new_seats >= 20 else 1.0), 2)
            out.append((s_id, c_id, plan_id, seats, mrr, start, "2026-06-15"))
            sub_id += 1
            out.append((sub_id, c_id, plan_id, new_seats, new_mrr, "2026-06-15", end))
            continue
        out.append(sub)

    final = []
    cancelled = set()
    for sub in sorted(out, key=lambda x: (x[1], x[5])):
        s_id, c_id, plan_id, seats, mrr, start, end = sub
        if c_id in cancelled:
            continue  # nothing after the cancellation
        # Event 2: October 2026 churn spike (Growth plan, paid search)
        if (plan_id == 2 and channel[c_id] == "paid_search" and _active_on(sub, "2026-09-30")
                and (end is None or end > "2026-10-31") and rng.random() < 0.70):
            cancel_day = f"2026-10-{rng.randint(5, 28):02d}"
            final.append((s_id, c_id, plan_id, seats, mrr, start, cancel_day))
            cancelled.add(c_id)
            continue
        final.append(sub)
    return final, sub_id


def build(db_path=DB_PATH):
    rng = random.Random(SEED)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO plans VALUES (?, ?, ?)", PLANS)

    customers, subs, payments, tickets = [], [], [], []
    customer_id = sub_id = pay_id = ticket_id = 0
    total_days = (END - START).days

    for _ in range(1500):
        customer_id += 1
        # signups grow over time: bias towards later dates
        signup = START + timedelta(days=int(total_days * (rng.random() ** 0.8)))
        country = weighted(rng, COUNTRIES)
        channel = weighted(rng, CHANNELS)
        industry = rng.choice(INDUSTRIES)
        name = f"{rng.choice(NAME_PARTS_A)} {rng.choice(NAME_PARTS_B)} {customer_id}"
        email = f"admin@{name.lower().replace(' ', '')}.example.com"
        customers.append((customer_id, name, email, country, industry, channel, signup.isoformat()))

        # plan journey: start plan, maybe upgrade/downgrade, maybe churn
        plan_id = rng.choices([1, 2, 3], weights=[0.55, 0.33, 0.12])[0]
        seats = rng.randint(1, 3) if plan_id == 1 else rng.randint(3, 12) if plan_id == 2 else rng.randint(10, 35)
        churn_risk = {"paid_search": 0.035, "social": 0.04, "outbound": 0.03}.get(channel, 0.022)
        churn_risk *= {1: 1.4, 2: 1.0, 3: 0.6}[plan_id]
        period_start = signup
        current = period_start
        while True:
            current = date(current.year + (current.month == 12), current.month % 12 + 1, min(current.day, 28))
            if current > END:
                end_date = None
                break
            roll = rng.random()
            if roll < churn_risk:
                end_date = current
                break
            if roll < churn_risk + 0.012 and plan_id < 3:          # upgrade
                end_date = current
                break
            if roll < churn_risk + 0.016 and plan_id > 1:          # downgrade
                end_date = current
                break
        price = dict((p[0], p[2]) for p in PLANS)[plan_id]
        mrr = round(price * seats * (0.9 if seats >= 20 else 1.0), 2)
        sub_id += 1
        subs.append((sub_id, customer_id, plan_id, seats, mrr, period_start.isoformat(),
                     end_date.isoformat() if end_date else None))

        # a plan change continues the customer on a new plan (not churn)
        if end_date and rng.random() < 0.45:
            new_plan = min(3, plan_id + 1) if rng.random() < 0.7 else max(1, plan_id - 1)
            if new_plan != plan_id:
                new_seats = max(1, seats + rng.randint(-2, 8))
                new_price = dict((p[0], p[2]) for p in PLANS)[new_plan]
                new_mrr = round(new_price * new_seats * (0.9 if new_seats >= 20 else 1.0), 2)
                new_end = None
                d = end_date
                while True:
                    d = date(d.year + (d.month == 12), d.month % 12 + 1, min(d.day, 28))
                    if d > END:
                        break
                    if rng.random() < churn_risk * 0.8:
                        new_end = d
                        break
                sub_id += 1
                subs.append((sub_id, customer_id, new_plan, new_seats, new_mrr, end_date.isoformat(),
                             new_end.isoformat() if new_end else None))

    # ---- The data story: two real business events for the Explainer agent to discover ----
    subs, sub_id = apply_story(subs, customers, sub_id)

    # payments: one invoice per active subscription month
    for (s_id, c_id, p_id, seats, mrr, start_s, end_s) in subs:
        start_d = date.fromisoformat(start_s)
        end_d = date.fromisoformat(end_s) if end_s else END
        for m in month_starts(start_d, end_d):
            pay_day = date(m.year, m.month, min(start_d.day, 28))
            if pay_day < start_d or pay_day >= end_d and end_s:
                continue
            if pay_day > END:
                continue
            pay_id += 1
            r = rng.random()
            status = "failed" if r < 0.04 else "refunded" if r < 0.05 else "paid"
            payments.append((pay_id, c_id, pay_day.isoformat(), mrr, status))

    # support tickets: busier customers on bigger plans
    for (c_id, *_rest) in customers:
        signup = date.fromisoformat(_rest[5])
        n = rng.randint(0, 6)
        for _ in range(n):
            created = signup + timedelta(days=rng.randint(0, max(1, (END - signup).days)))
            if created > END:
                continue
            ticket_id += 1
            category = rng.choice(TICKET_CATEGORIES)
            priority = rng.choices(["low", "medium", "high"], weights=[0.5, 0.35, 0.15])[0]
            hours = round(rng.lognormvariate(2.2 if priority != "high" else 1.4, 0.7), 1)
            csat = None if rng.random() < 0.3 else max(1, min(5, round(5.2 - hours / 30 + rng.gauss(0, 0.8))))
            tickets.append((ticket_id, c_id, created.isoformat(), category, priority, hours, csat))

    con.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", customers)
    con.executemany("INSERT INTO subscriptions VALUES (?, ?, ?, ?, ?, ?, ?)", subs)
    con.executemany("INSERT INTO payments VALUES (?, ?, ?, ?, ?)", payments)
    con.executemany("INSERT INTO support_tickets VALUES (?, ?, ?, ?, ?, ?, ?)", tickets)
    con.commit()
    con.close()
    return {"customers": len(customers), "subscriptions": len(subs), "payments": len(payments),
            "support_tickets": len(tickets)}


if __name__ == "__main__":
    counts = build()
    print(f"Created {DB_PATH.name}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
