#!/usr/bin/env python3
"""
VoltLanka Smart EV Charging Network - source data generator
IT3021 DWBI Assignment 1 (Steps 1-2, 6)

Generates five source systems (plus the Step 6 completion files) for
1 Jan 2025 - 31 Mar 2026. Seeded, so every run gives identical data.

  01_billing_oltp      SQL Server OLTP load files (sessions, invoices, payments)
  02_crm               Customer and vehicle CSVs (+ delta files)
  03_asset_register    Excel workbook (Station, Charger sheets)
  04_pricing           Tariffs (XML) and promotions (JSON)
  05_telemetry         Daily pipe-delimited charger logs
  06_accumulating_fact Completion-time files for the accumulating fact package

Usage:  python3 generate_voltlanka_data.py   (env VOLT_OUT overrides output dir)
"""
import csv, itertools, json, math, os, random, datetime as dt
from collections import defaultdict, Counter
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

SEED = 2025
random.seed(SEED)
OUT = os.environ.get('VOLT_OUT', os.path.join(os.path.dirname(os.path.abspath(__file__))))
START, END = dt.date(2025, 1, 1), dt.date(2026, 3, 31)
N_SESSIONS, N_CUSTOMERS, N_VEHICLES, N_LATE, N_CHARGERS = 120_000, 5_000, 6_500, 150, 180
VAT = 0.18
FMT = '%Y-%m-%d %H:%M:%S'

SUBS = ['01_billing_oltp', '02_crm', '03_asset_register', '04_pricing', '05_telemetry', '06_accumulating_fact']
for s in SUBS:
    os.makedirs(os.path.join(OUT, s), exist_ok=True)
P = lambda sub, name: os.path.join(OUT, sub, name)


def rand_date(a, b):
    return a + dt.timedelta(days=random.randint(0, (b - a).days))


def write_csv(path, header, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ----------------------------------------------------------------------------
# 1. Geography and stations (Excel source)
# ----------------------------------------------------------------------------
CITIES = [  # province, district, city, stations, lat, lon
    ('Western', 'Colombo', 'Colombo', 5, 6.9271, 79.8612), ('Western', 'Colombo', 'Dehiwala', 2, 6.8518, 79.8650),
    ('Western', 'Colombo', 'Nugegoda', 2, 6.8649, 79.8997), ('Western', 'Colombo', 'Maharagama', 2, 6.8480, 79.9265),
    ('Western', 'Gampaha', 'Negombo', 3, 7.2083, 79.8358), ('Western', 'Gampaha', 'Gampaha', 2, 7.0873, 79.9925),
    ('Western', 'Gampaha', 'Ja-Ela', 1, 7.0744, 79.8919), ('Western', 'Gampaha', 'Kadawatha', 2, 7.0014, 79.9507),
    ('Western', 'Kalutara', 'Kalutara', 1, 6.5854, 79.9607), ('Western', 'Kalutara', 'Panadura', 2, 6.7132, 79.9026),
    ('Western', 'Kalutara', 'Horana', 1, 6.7159, 80.0626),
    ('Central', 'Kandy', 'Kandy', 4, 7.2906, 80.6337), ('Central', 'Kandy', 'Peradeniya', 1, 7.2590, 80.5970),
    ('Central', 'Kandy', 'Katugastota', 1, 7.3340, 80.6240), ('Central', 'Matale', 'Matale', 1, 7.4675, 80.6234),
    ('Central', 'Matale', 'Dambulla', 2, 7.8567, 80.6518), ('Central', 'Nuwara Eliya', 'Nuwara Eliya', 2, 6.9497, 80.7891),
    ('Southern', 'Galle', 'Galle', 3, 6.0535, 80.2210), ('Southern', 'Galle', 'Hikkaduwa', 1, 6.1395, 80.1063),
    ('Southern', 'Matara', 'Matara', 2, 5.9549, 80.5550), ('Southern', 'Matara', 'Weligama', 1, 5.9733, 80.4290),
    ('Southern', 'Hambantota', 'Hambantota', 1, 6.1241, 81.1185), ('Southern', 'Hambantota', 'Tangalle', 1, 6.0240, 80.7970),
    ('Northern', 'Jaffna', 'Jaffna', 2, 9.6615, 80.0255), ('Northern', 'Vavuniya', 'Vavuniya', 1, 8.7514, 80.4971),
    ('Eastern', 'Trincomalee', 'Trincomalee', 1, 8.5874, 81.2152), ('Eastern', 'Batticaloa', 'Batticaloa', 1, 7.7102, 81.6924),
    ('Eastern', 'Ampara', 'Ampara', 1, 7.2912, 81.6724),
    ('North Western', 'Kurunegala', 'Kurunegala', 2, 7.4863, 80.3647), ('North Western', 'Puttalam', 'Puttalam', 1, 8.0408, 79.8394),
    ('North Western', 'Puttalam', 'Chilaw', 1, 7.5758, 79.7953),
    ('North Central', 'Anuradhapura', 'Anuradhapura', 2, 8.3114, 80.4037), ('North Central', 'Polonnaruwa', 'Polonnaruwa', 1, 7.9403, 81.0188),
    ('Uva', 'Badulla', 'Badulla', 1, 6.9934, 81.0550), ('Uva', 'Badulla', 'Bandarawela', 1, 6.8328, 80.9876),
    ('Sabaragamuwa', 'Ratnapura', 'Ratnapura', 1, 6.6828, 80.3992), ('Sabaragamuwa', 'Kegalle', 'Kegalle', 1, 7.2513, 80.3464),
]
assert sum(c[3] for c in CITIES) == 60

HIGHWAY_FIRST = {'Kadawatha', 'Dambulla', 'Panadura', 'Kurunegala', 'Weligama', 'Ja-Ela'}
POP_MULT = {'City': 1.2, 'Mall': 1.1, 'Highway': 1.0, 'Hotel': 0.7}
OPERATORS = {'Mall': ('LankaMall Partners', 0.5), 'Hotel': ('CeylonStay Hotels', 0.7), 'Highway': ('HighwayServ Ltd', 0.6)}

stations, first_flags = [], []
for prov, dist, city, n, lat, lon in CITIES:
    for k in range(n):
        if (city in HIGHWAY_FIRST and k == 0) or city in ('Kadawatha', 'Dambulla'):
            stype = 'Highway'
        else:
            stype = random.choices(['City', 'Mall', 'Hotel', 'Highway'], [45, 28, 17, 10])[0]
        op = 'VoltLanka Operations'
        if stype in OPERATORS and random.random() < OPERATORS[stype][1]:
            op = OPERATORS[stype][0]
        name = f'VoltLanka {city} {stype}' + (f' {k + 1}' if n > 1 else '')
        stations.append(dict(
            id=f'ST-{len(stations) + 1:03d}', name=name, type=stype, city=city, district=dist, province=prov,
            lat=round(lat + random.uniform(-0.02, 0.02), 5), lon=round(lon + random.uniform(-0.02, 0.02), 5),
            operator=op, first=(k == 0),
            pop=random.lognormvariate(0, 0.35) * POP_MULT[stype] * (1.4 if dist == 'Colombo' else 1.0)))
early = [s for s in stations if s['first']]
others = [s for s in stations if not s['first']]
early += random.sample(others, 40 - len(early))
early_ids = {s['id'] for s in early}
for s in stations:
    if s['id'] in early_ids:
        s['open'] = rand_date(dt.date(2023, 3, 1), dt.date(2024, 12, 15))
    else:
        s['open'] = rand_date(dt.date(2025, 1, 20), dt.date(2026, 2, 15))
    s['early'] = s['id'] in early_ids

# ----------------------------------------------------------------------------
# 2. Chargers
# ----------------------------------------------------------------------------
BASE_COUNT = {'Highway': 4, 'City': 3, 'Mall': 3, 'Hotel': 2}
counts = {s['id']: max(1, BASE_COUNT[s['type']] + random.choice([-1, 0, 0, 1])) for s in stations}
while sum(counts.values()) < N_CHARGERS:
    sid = random.choice(list(counts)); counts[sid] = min(6, counts[sid] + 1)
while sum(counts.values()) > N_CHARGERS:
    sid = random.choice(list(counts))
    if counts[sid] > 2: counts[sid] -= 1
TYPE_MIX = {'Highway': [10, 50, 40], 'City': [40, 50, 10], 'Mall': [50, 40, 10], 'Hotel': [70, 30, 0]}
POWER = {'AC Slow': 7.4, 'DC Fast': 50.0, 'DC Ultra Fast': 150.0}
TYPE_W = {'AC Slow': 2.0, 'DC Fast': 4.0, 'DC Ultra Fast': 3.0}
FW = ['v2.1.4', 'v2.2.0', 'v3.0.1', 'v3.1.0']
chargers = []
for s in stations:
    n = counts[s['id']]
    n_initial = max(1, math.ceil(n * 0.7))
    for j in range(n):
        ctype = random.choices(['AC Slow', 'DC Fast', 'DC Ultra Fast'], TYPE_MIX[s['type']])[0]
        if ctype == 'AC Slow': conn = 'Type 2'
        elif ctype == 'DC Fast': conn = random.choices(['CCS2', 'CHAdeMO'], [60, 40])[0]
        else: conn = 'CCS2'
        if s['early'] and j >= n_initial:
            install = rand_date(dt.date(2025, 1, 15), dt.date(2026, 2, 10))
        else:
            install = s['open']
        chargers.append(dict(id=f'CHG-{len(chargers) + 1:03d}', station=s, type=ctype, power=POWER[ctype], connector=conn,
                             install=install, status='Active', decom=None, outages=[],
                             w=TYPE_W[ctype] * s['pop']))
# firmware (Type 3 SCD candidates)
for c in chargers:
    cur = random.choice(FW[1:])
    if random.random() < 0.7:
        prev = random.choice([f for f in FW if f < cur])
        fdate = rand_date(max(c['install'], dt.date(2025, 3, 1)), dt.date(2026, 2, 28))
        c.update(fw=cur, prev_fw=prev, fw_date=fdate)
    else:
        c.update(fw=cur, prev_fw=None, fw_date=None)
# make sure enough CHAdeMO chargers are live at the start
def live_at_start(c): return c['install'] <= START
while sum(1 for c in chargers if c['connector'] == 'CHAdeMO' and live_at_start(c)) < 12:
    random.choice([c for c in chargers if c['type'] == 'DC Fast' and live_at_start(c)]).update(connector='CHAdeMO')
# status: 6 in maintenance, 3 retired
old = [c for c in chargers if c['install'] < dt.date(2025, 1, 1)]
for c in random.sample(old, 3):
    c['status'] = 'Retired'; c['decom'] = rand_date(dt.date(2025, 7, 1), dt.date(2026, 1, 31))
for c in random.sample([c for c in chargers if c['status'] == 'Active'], 6):
    c['status'] = 'Maintenance'

# outages (faults) per charger, ~1 per 75 operating days
FAULTS = [('E101', 'Overcurrent'), ('E205', 'Communication loss'), ('E310', 'Connector lock'),
          ('E404', 'Over-temperature'), ('E512', 'Payment module')]
all_days = [START + dt.timedelta(days=i) for i in range((END - START).days + 1)]
for c in chargers:
    last_end = None
    for d in all_days:
        if d < c['install'] or (c['decom'] and d > c['decom']):
            continue
        if random.random() < 1 / 75:
            st = dt.datetime.combine(d, dt.time(random.randint(0, 23), random.randint(0, 59)))
            if last_end and st < last_end:
                continue
            hrs = min(48, max(1, random.lognormvariate(math.log(8), 0.8)))
            en = st + dt.timedelta(hours=hrs)
            code = random.choice(FAULTS)[0]
            c['outages'].append((st, en, code)); last_end = en

# ----------------------------------------------------------------------------
# 3. Tariffs (XML) and promotions (JSON)
# ----------------------------------------------------------------------------
PERIODS = [('2025-01-01', '2025-04-30', 1.00), ('2025-05-01', '2025-09-30', 1.06),
           ('2025-10-01', '2025-12-31', 1.09), ('2026-01-01', '2026-12-31', 1.13)]
BASE = {'AC Slow': (85, 65, 0), 'DC Fast': (140, 115, 10), 'DC Ultra Fast': (175, 145, 15)}
tariffs = []
for pi, (vf, vt, mult) in enumerate(PERIODS, 1):
    for ctype, (pk, op, idle) in BASE.items():
        tariffs.append(dict(id=f'T{len(tariffs) + 1:02d}', name=f'{ctype} Standard P{pi}', ctype=ctype,
                            peak=round(pk * mult, 2), off=round(op * mult, 2), idle=round(idle * mult, 2),
                            vf=dt.date.fromisoformat(vf), vt=dt.date.fromisoformat(vt)))
TARIFF_LOOKUP = {}
for t in tariffs:
    d = t['vf']
    while d <= min(t['vt'], END):
        TARIFF_LOOKUP[(t['ctype'], d)] = t; d += dt.timedelta(days=1)

with open(P('04_pricing', 'tariffs.xml'), 'w', encoding='utf-8') as f:
    f.write('<?xml version="1.0" encoding="utf-8"?>\n<Tariffs>\n')
    for t in tariffs:
        f.write(f'  <Tariff id="{t["id"]}">\n    <TariffName>{escape(t["name"])}</TariffName>\n'
                f'    <ChargerType>{t["ctype"]}</ChargerType>\n'
                f'    <PeakRatePerKwh>{t["peak"]:.2f}</PeakRatePerKwh>\n'
                f'    <OffPeakRatePerKwh>{t["off"]:.2f}</OffPeakRatePerKwh>\n'
                f'    <IdleFeePerMinute>{t["idle"]:.2f}</IdleFeePerMinute>\n'
                f'    <ValidFrom>{t["vf"]}</ValidFrom>\n    <ValidTo>{t["vt"]}</ValidTo>\n  </Tariff>\n')
    f.write('</Tariffs>\n')

PROMOS = [
    ('New Year Boost', 'Percentage', 10, '2025-01-01', '2025-01-15', 'All'),
    ('Thai Pongal Special', 'Percentage', 8, '2025-01-13', '2025-01-16', 'All'),
    ('Avurudu Festive Charge', 'Percentage', 15, '2025-04-10', '2025-04-20', 'All'),
    ('Vesak Glow', 'Percentage', 10, '2025-05-10', '2025-05-14', 'All'),
    ('Silver Saver 2025', 'Percentage', 5, '2025-02-01', '2025-12-31', 'Silver'),
    ('Gold Member Perk', 'Percentage', 8, '2025-01-01', '2026-12-31', 'Gold'),
    ('Night Owl Credit', 'Fixed', 100, '2025-06-01', '2025-08-31', 'All'),
    ('Poson Poya Offer', 'Percentage', 7, '2025-06-09', '2025-06-12', 'All'),
    ('First Charge Welcome', 'Percentage', 20, '2025-01-01', '2026-12-31', 'Basic'),
    ('Referral Credit', 'Fixed', 200, '2025-03-01', '2026-03-31', 'All'),
    ('Mid-Year Sale', 'Percentage', 12, '2025-07-01', '2025-07-31', 'All'),
    ('Christmas Cheer', 'Percentage', 10, '2025-12-20', '2025-12-31', 'All'),
    ('New Year 2026 Boost', 'Percentage', 10, '2026-01-01', '2026-01-15', 'All'),
    ('Silver Saver 2026', 'Percentage', 6, '2026-01-01', '2026-12-31', 'Silver'),
    ('Fast Lane Credit', 'Fixed', 150, '2025-09-01', '2025-11-30', 'All'),
]
promos = [dict(promo_id=f'P{i:02d}', promo_name=n, discount_type=t, discount_value=v, start_date=a, end_date=b, eligible_tier=e)
          for i, (n, t, v, a, b, e) in enumerate(PROMOS, 1)]
with open(P('04_pricing', 'promotions.json'), 'w', encoding='utf-8') as f:
    json.dump({'promotions': promos}, f, indent=2)
PROMO_BY_DAY = {}
for d in all_days:
    PROMO_BY_DAY[d] = [p for p in promos if dt.date.fromisoformat(p['start_date']) <= d <= dt.date.fromisoformat(p['end_date'])]

# ----------------------------------------------------------------------------
# 4. Customers and vehicles (CRM CSV)
# ----------------------------------------------------------------------------
SIN_F = 'Nimal Kasun Chamara Dilshan Tharindu Buddhika Sanduni Nadeeka Ishara Dinusha Sachini Malsha Ruwan Lahiru Prasanna Anusha Thilini Chathura Gayan Hasini Janaka Kumari Lakmal Madhavi Nuwan Oshadi Pradeep Rangika Samantha Upul'.split()
SIN_L = ['Perera', 'Fernando', 'Silva', 'De Silva', 'Jayawardena', 'Wijesinghe', 'Gunawardena', 'Bandara', 'Herath', 'Senanayake',
         'Dissanayake', 'Karunaratne', 'Ratnayake', 'Weerasinghe', 'Amarasinghe', 'Abeywickrama', 'Liyanage', 'Samarasinghe', 'Pathirana', 'Kodikara']
TAM_F = 'Arun Kumaran Priya Vijay Anjali Suresh Kavitha Ramesh Nirmala Dinesh Sathya Thushara Selvam Meena Karthik Lavanya'.split()
TAM_L = ['Selvarajah', 'Thiyagarajah', 'Rajendran', 'Sivakumar', 'Balasingam', 'Krishnan', 'Nadarajah', 'Maheswaran']
MUS_F = 'Mohamed Fathima Rizwan Aisha Imran Nusrath Faizal Rasheed Zainab Shafraz Hafsa Irfan'.split()
MUS_L = ['Cassim', 'Hameed', 'Jaleel', 'Marikar', 'Nazeer', 'Raheem', 'Sulaiman', 'Farook']
DOMAINS = ['gmail.com', 'yahoo.com', 'outlook.com', 'hotmail.com']
CITY_W = [c[3] + 0.5 for c in CITIES]
TIER_FACTOR = {'Basic': 1.0, 'Silver': 1.2, 'Gold': 1.6}


def person():
    r = random.random()
    if r < 0.75: return random.choice(SIN_F), random.choice(SIN_L)
    if r < 0.88: return random.choice(TAM_F), random.choice(TAM_L)
    return random.choice(MUS_F), random.choice(MUS_L)


def pick_city():
    prov, dist, city = random.choices(CITIES, weights=CITY_W)[0][:3]
    return city, dist, prov


def make_phone(): return '07' + random.choice('01245678') + f'{random.randint(0, 9999999):07d}'


def make_nic():
    return f'{random.randint(1960, 2003)}{random.randint(1, 366) + (500 if random.random() < 0.5 else 0):03d}{random.randint(0, 9999):04d}{random.randint(0, 9)}'


def make_customer(cid, reg, late=False):
    f, l = person(); city, dist, prov = pick_city()
    tier = 'Basic' if late else random.choices(['Basic', 'Silver', 'Gold'], [68, 24, 8])[0]
    status = 'Active' if late else random.choices(['Active', 'Inactive', 'Suspended'], [94, 4, 2])[0]
    w = random.lognormvariate(0, 0.9) * TIER_FACTOR[tier] * {'Active': 1, 'Inactive': 0.5, 'Suspended': 0.1}[status]
    return dict(id=cid, name=f'{f} {l}', email=f'{f.lower()}.{l.lower().replace(" ", "")}{random.randint(1, 99)}@{random.choice(DOMAINS)}',
                phone=make_phone(), nic=make_nic(), city=city, district=dist, province=prov, reg=reg, tier=tier,
                status=status, weight=w, tier_changes=[], vehicles=[], updated=reg, late=late)


customers = []
for i in range(1, N_CUSTOMERS + 1):
    reg = rand_date(dt.date(2023, 3, 1), dt.date(2024, 12, 31)) if random.random() < 0.55 else rand_date(START, dt.date(2026, 2, 28))
    customers.append(make_customer(f'C{i:05d}', reg))
late_customers = [make_customer(f'C{N_CUSTOMERS + i:05d}', None, late=True) for i in range(1, N_LATE + 1)]

MODELS = [  # make, model, type, battery kWh, connector, weight, dc_max kW, ac_max kW, years
    ('Nissan', 'Leaf', 'Car', 40.0, 'CHAdeMO', 12, 50, 6.6, (2018, 2022)),
    ('BYD', 'Dolphin', 'Car', 44.9, 'CCS2', 10, 60, 7.0, (2022, 2025)),
    ('BYD', 'Seal', 'Car', 82.5, 'CCS2', 5, 110, 11.0, (2023, 2025)),
    ('Tesla', 'Model 3', 'Car', 60.0, 'CCS2', 4, 170, 11.0, (2020, 2025)),
    ('Renault', 'Zoe', 'Car', 52.0, 'CCS2', 3, 50, 22.0, (2019, 2023)),
    ('BYD', 'Atto 3', 'SUV', 60.5, 'CCS2', 14, 88, 7.0, (2022, 2025)),
    ('MG', 'ZS EV', 'SUV', 51.0, 'CCS2', 9, 76, 7.0, (2020, 2025)),
    ('Hyundai', 'Kona Electric', 'SUV', 64.8, 'CCS2', 8, 77, 11.0, (2019, 2024)),
    ('Hyundai', 'Ioniq 5', 'SUV', 72.6, 'CCS2', 5, 220, 11.0, (2022, 2025)),
    ('Kia', 'EV6', 'SUV', 77.4, 'CCS2', 3, 230, 11.0, (2022, 2025)),
    ('Mahindra', 'Treo', 'Three-wheeler', 7.4, 'Type 2', 14, 0, 3.3, (2021, 2025)),
    ('BYD', 'K6 Electric Bus', 'Bus', 216.0, 'CCS2', 1.5, 150, 0, (2019, 2024)),
]
MODEL_W = [m[5] for m in MODELS]
plates = set()


def make_vehicle(vid, cust):
    m = random.choices(MODELS, weights=MODEL_W)[0]
    while True:
        plate = ''.join(random.choices('ABCDEFGHJKLMNPQRSTUVWXYZ', k=random.choice([2, 3]))) + f'-{random.randint(1000, 9999)}'
        if plate not in plates: plates.add(plate); break
    cat = 'AC2' if m[4] == 'Type 2' else 'CHADEMO' if m[4] == 'CHAdeMO' else 'CCS_DC' if m[2] == 'Bus' else 'CCS_ALL'
    v = dict(id=vid, cust=cust['id'], plate=plate, make=m[0], model=m[1], vtype=m[2], year=random.randint(*m[8]),
             battery=m[3], connector=m[4], dc_max=m[6], ac_max=m[7], cat=cat)
    cust['vehicles'].append(v)
    return v


vehicles = []
for i, c in enumerate(customers, 1):
    vehicles.append(make_vehicle(f'V{i:05d}', c))
while len(vehicles) < N_VEHICLES:
    c = random.choice(customers)
    if len(c['vehicles']) < 3:
        vehicles.append(make_vehicle(f'V{len(vehicles) + 1:05d}', c))
late_vehicles = [make_vehicle(f'V{N_VEHICLES + i:05d}', c) for i, c in enumerate(late_customers, 1)]

# customer changes (for SCD Type 2): tier upgrades, moves, phone changes
delta_rows = []
eligible = [c for c in customers if c['reg'] <= dt.date(2025, 12, 31) and c['status'] != 'Suspended']
for c in random.sample(eligible, 700):
    cur = dict(c)
    last = None
    for k in range(2 if random.random() < 0.11 else 1):
        lo = max(c['reg'], dt.date(2025, 4, 1))
        cd = rand_date(lo, dt.date(2025, 12, 31)) if last is None else last + dt.timedelta(days=random.randint(20, 120))
        if cd > dt.date(2026, 3, 15): break
        kind = random.choices(['tier', 'move', 'phone'], [60, 25, 15])[0]
        if kind == 'tier' and cur['tier'] == 'Gold': kind = 'move'
        if kind == 'tier':
            new = {'Basic': 'Silver', 'Silver': 'Gold'}[cur['tier']]
            cur['tier'] = new; c['tier_changes'].append((cd, new))
        elif kind == 'move':
            cc, dd, pp = pick_city(); cur.update(city=cc, district=dd, province=pp)
        else:
            cur['phone'] = make_phone()
        cur['updated'] = cd
        delta_rows.append(dict(cur, change_type='UPDATE'))
        last = cd


def tier_at(c, d):
    t = c['tier']
    for cd, nt in c['tier_changes']:
        if cd <= d: t = nt
    return t


# ----------------------------------------------------------------------------
# 5. Sessions (billing OLTP) - the core simulation
# ----------------------------------------------------------------------------
HOURS_W = [1, 1, 1, 1, 1, 2, 6, 9, 10, 7, 5, 5, 6, 6, 5, 5, 6, 9, 11, 12, 10, 7, 3, 2]
PEAK_HOURS = {6, 7, 8, 18, 19, 20, 21}
HOLIDAYS = {dt.date(2025, 1, 14): (1.1, 1.8), dt.date(2025, 2, 4): (1.1, 1.8), dt.date(2025, 5, 12): (1.1, 1.8),
            dt.date(2025, 6, 10): (1.1, 1.8), dt.date(2025, 12, 25): (1.1, 1.8), dt.date(2026, 1, 14): (1.1, 1.8),
            dt.date(2026, 2, 4): (1.1, 1.8)}
for k in range(11, 17): HOLIDAYS[dt.date(2025, 4, k)] = (0.85, 2.2)  # Avurudu week
WEEKDAY = [1.0, 1.0, 1.0, 1.0, 1.1, 1.2, 1.15]


def is_active(c, d): return c['install'] <= d and (c['decom'] is None or d <= c['decom'])


def compat(cat, c):
    k = c['connector']
    if cat == 'AC2': return k == 'Type 2'
    if cat == 'CCS_ALL': return k in ('CCS2', 'Type 2')
    if cat == 'CCS_DC': return k == 'CCS2'
    return k == 'CHAdeMO'


# day volumes
raw = []
for d in all_days:
    n_act = sum(1 for c in chargers if is_active(c, d))
    hv = HOLIDAYS.get(d, (1.0, 1.0))[0]
    season = 1 + 0.08 * math.sin(2 * math.pi * d.timetuple().tm_yday / 365)
    raw.append((n_act ** 0.9) * WEEKDAY[d.weekday()] * season * hv * random.lognormvariate(0, 0.04))
tot = sum(raw)
shares = [N_SESSIONS * r / tot for r in raw]
day_counts = [int(s) for s in shares]
rema = sorted(range(len(shares)), key=lambda i: shares[i] - day_counts[i], reverse=True)
for i in rema[:N_SESSIONS - sum(day_counts)]: day_counts[i] += 1

cw = list(itertools.accumulate(c['weight'] for c in customers))
sessions, invoices, payments, completions, events = [], [], [], [], defaultdict(list)
inv_id = pay_id = sess_id = 0
first_seen = {}


def outage_hit(ch, s, charge_end):
    for o in ch['outages']:
        if o[0] <= s < o[1]: return 'down', o
        if s < o[0] < charge_end: return 'cut', o
    return None, None


for di, d in enumerate(all_days):
    active = [c for c in chargers if is_active(c, d)]
    hboost = HOLIDAYS.get(d, (1.0, 1.0))[1]
    cache = {}

    def cands(cat, district):
        key = (cat, district)
        if key not in cache:
            lst = [c for c in active if compat(cat, c) and (district is None or c['station']['district'] == district)]
            cache[key] = (lst, [c['w'] * (hboost if c['station']['type'] == 'Highway' else 1.0) for c in lst])
        return cache[key]

    todays = []
    for _ in range(day_counts[di]):
        if random.random() < 0.005:
            cust = random.choice(late_customers)
        else:
            for _t in range(30):
                cust = random.choices(customers, cum_weights=cw)[0]
                if cust['reg'] <= d: break
            else:
                cust = random.choice([c for c in customers if c['reg'] <= d])
        veh = random.choice(cust['vehicles'])
        lst, ws = cands(veh['cat'], cust['district']) if random.random() < 0.7 else ([], [])
        if not lst: lst, ws = cands(veh['cat'], None)
        ch = random.choices(lst, weights=ws)[0]
        h = random.choices(range(24), HOURS_W)[0]
        start = dt.datetime.combine(d, dt.time(h, random.randint(0, 59), random.randint(0, 59)))
        is_dc = ch['type'] != 'AC Slow'
        start_soc = int(min(75, max(4, random.betavariate(2, 4.5) * 100)))
        target = random.choices([70, 80, 85, 90, 95, 100], [8, 50, 15, 15, 7, 5])[0] if is_dc else random.choices([100, 90, 80, 70], [35, 30, 20, 15])[0]
        if target < start_soc + 8: target = min(100, start_soc + random.randint(10, 30))
        energy = round((target - start_soc) / 100 * veh['battery'] * 1.06, 2)
        eff = (min(ch['power'], veh['dc_max']) * 0.62) if is_dc else (min(ch['power'], veh['ac_max']) * 0.92)
        dur = energy / eff * 60
        idle = 0 if random.random() < 0.55 else min(240 if not is_dc else 120, int(random.expovariate(1 / (40 if not is_dc else 14))))
        charge_end = start + dt.timedelta(minutes=dur)
        end_soc, status = target, 'Completed'
        kind, o = outage_hit(ch, start, charge_end)
        r = random.random()
        if kind == 'down' or (kind is None and 0.017 <= r < 0.022):
            status = 'Faulted'
        elif kind == 'cut' or (kind is None and r < 0.017):
            status = 'Interrupted'
        if status == 'Interrupted':
            if kind == 'cut':
                frac = min(0.95, max(0.1, (o[0] - start).total_seconds() / max(1, (charge_end - start).total_seconds())))
            else:
                frac = random.uniform(0.15, 0.9)
            energy = round(energy * frac, 2); end_soc = int(start_soc + (target - start_soc) * frac)
            charge_end = start + dt.timedelta(minutes=dur * frac); idle = 0
        if status == 'Faulted':
            x = random.random()
            energy = 0.0 if x < 0.65 else -round(random.uniform(0.1, 2.0), 2) if x < 0.73 else round(random.uniform(0.05, 0.6), 2)
            end_soc = start_soc; idle = 0; charge_end = start + dt.timedelta(minutes=random.randint(1, 6))
        end = charge_end + dt.timedelta(minutes=idle)
        todays.append(dict(cust=cust, veh=veh, ch=ch, start=start, end=end, energy=energy, s_soc=start_soc, e_soc=end_soc,
                           idle=idle, status=status, d=d))
    todays.sort(key=lambda x: x['start'])
    for s in todays:
        sess_id += 1
        cust, ch, d0 = s['cust'], s['ch'], s['d']
        if cust['late'] and cust['id'] not in first_seen: first_seen[cust['id']] = d0
        t = TARIFF_LOOKUP[(ch['type'], d0)]
        promo_id = ''
        pr = None
        eligible_p = [p for p in PROMO_BY_DAY[d0] if p['eligible_tier'] in ('All', tier_at(cust, d0))]
        billable = s['status'] != 'Faulted' and s['energy'] >= 0.5
        if billable and eligible_p and random.random() < 0.22:
            pr = random.choice(eligible_p); promo_id = pr['promo_id']
        sessions.append([sess_id, cust['id'], s['veh']['id'], ch['id'], t['id'], promo_id, s['start'].strftime(FMT),
                         s['end'].strftime(FMT), f"{s['energy']:.2f}", s['s_soc'], s['e_soc'], s['idle'], s['status']])
        ev_t = s['end']
        if ev_t.date() <= END:
            events[ev_t.date()].append((ev_t, ch['id'], 'ENERGY_READING', f"{s['energy']:.2f}", '', ''))
        last_paid = s['end']
        if billable:
            rate = t['peak'] if s['start'].hour in PEAK_HOURS else t['off']
            energy_charge = round(s['energy'] * rate, 2)
            idle_fee = round(max(0, s['idle'] - 10) * t['idle'], 2) if t['idle'] > 0 else 0.0
            sub = energy_charge + idle_fee
            disc = 0.0
            if pr:
                disc = round(energy_charge * pr['discount_value'] / 100, 2) if pr['discount_type'] == 'Percentage' else min(float(pr['discount_value']), energy_charge)
            vat = round((sub - disc) * VAT, 2)
            total = round(sub - disc + vat, 2)
            issued = s['end'] + dt.timedelta(seconds=random.randint(10, 180))
            inv_id += 1
            invoices.append([inv_id, sess_id, f'{energy_charge:.2f}', f'{idle_fee:.2f}', f'{disc:.2f}', f'{vat:.2f}', f'{total:.2f}', issued.strftime(FMT)])
            method = random.choices(['Card', 'Mobile Wallet', 'App Credit', 'Cash at Station'], [45, 25, 20, 10])[0]
            channel = 'Walk-in' if method == 'Cash at Station' else random.choices(['App', 'RFID Card', 'Walk-in'], [65, 25, 10])[0]
            network = random.choices(['Visa', 'Mastercard'], [58, 42])[0] if method == 'Card' else ''
            if method == 'Cash at Station':
                paid = issued + dt.timedelta(minutes=random.randint(0, 5))
            else:
                paid = issued + dt.timedelta(minutes=random.lognormvariate(math.log(2), 0.7))
                if random.random() < 0.04: paid += dt.timedelta(days=random.randint(1, 3), minutes=random.randint(0, 600))
            if method in ('Card', 'Mobile Wallet') and random.random() < 0.03:
                pay_id += 1
                payments.append([pay_id, sess_id, method, network, channel, f'{total:.2f}', 'Failed', (issued + dt.timedelta(minutes=1)).strftime(FMT)])
                paid += dt.timedelta(minutes=random.randint(3, 20))
            pay_id += 1
            pstatus = 'Refunded' if random.random() < 0.01 else 'Paid'
            payments.append([pay_id, sess_id, method, network, channel, f'{total:.2f}', pstatus, paid.strftime(FMT)])
            last_paid = max(last_paid, paid)
            hrs = random.uniform(8, 72) if random.random() < 0.9 else random.uniform(72, 168)
            comp = last_paid + dt.timedelta(hours=hrs)
        else:
            comp = s['end'] + dt.timedelta(hours=random.uniform(1, 6))
        completions.append((sess_id, s['start'].date(), comp))

# ----------------------------------------------------------------------------
# 6. Write billing OLTP files + scripts
# ----------------------------------------------------------------------------
write_csv(P('01_billing_oltp', 'ChargingSession.csv'),
          ['session_id', 'customer_id', 'vehicle_id', 'charger_id', 'tariff_id', 'promo_id', 'start_time', 'end_time',
           'energy_kwh', 'start_soc_pct', 'end_soc_pct', 'idle_minutes', 'session_status'], sessions)
write_csv(P('01_billing_oltp', 'Invoice.csv'),
          ['invoice_id', 'session_id', 'energy_charge', 'idle_fee', 'discount_amount', 'vat_amount', 'total_amount', 'issued_time'], invoices)
write_csv(P('01_billing_oltp', 'Payment.csv'),
          ['payment_id', 'session_id', 'payment_method', 'card_network', 'payment_channel', 'amount_lkr', 'payment_status', 'paid_time'], payments)

open(P('01_billing_oltp', '01_create_oltp.sql'), 'w').write("""-- VoltLanka billing OLTP database (SQL Server)
IF DB_ID('VoltLanka_OLTP') IS NULL CREATE DATABASE VoltLanka_OLTP;
GO
USE VoltLanka_OLTP;
GO
DROP TABLE IF EXISTS dbo.Payment;
DROP TABLE IF EXISTS dbo.Invoice;
DROP TABLE IF EXISTS dbo.ChargingSession;
GO
-- customer_id, vehicle_id, charger_id, tariff_id and promo_id point to other source systems
-- (CRM CSV, Excel asset register, XML/JSON pricing), so they carry no foreign keys here.
CREATE TABLE dbo.ChargingSession (
    session_id     INT           NOT NULL CONSTRAINT PK_ChargingSession PRIMARY KEY,
    customer_id    VARCHAR(10)   NOT NULL,
    vehicle_id     VARCHAR(10)   NOT NULL,
    charger_id     VARCHAR(10)   NOT NULL,
    tariff_id      VARCHAR(5)    NOT NULL,
    promo_id       VARCHAR(5)    NULL,
    start_time     DATETIME2(0)  NOT NULL,
    end_time       DATETIME2(0)  NOT NULL,
    energy_kwh     DECIMAL(9,2)  NOT NULL,
    start_soc_pct  TINYINT       NOT NULL,
    end_soc_pct    TINYINT       NOT NULL,
    idle_minutes   SMALLINT      NOT NULL,
    session_status VARCHAR(15)   NOT NULL
);
CREATE INDEX IX_ChargingSession_start ON dbo.ChargingSession(start_time);
CREATE TABLE dbo.Invoice (
    invoice_id      INT           NOT NULL CONSTRAINT PK_Invoice PRIMARY KEY,
    session_id      INT           NOT NULL CONSTRAINT UQ_Invoice_session UNIQUE
                                  CONSTRAINT FK_Invoice_Session REFERENCES dbo.ChargingSession(session_id),
    energy_charge   DECIMAL(12,2) NOT NULL,
    idle_fee        DECIMAL(12,2) NOT NULL,
    discount_amount DECIMAL(12,2) NOT NULL,
    vat_amount      DECIMAL(12,2) NOT NULL,
    total_amount    DECIMAL(12,2) NOT NULL,
    issued_time     DATETIME2(0)  NOT NULL
);
CREATE TABLE dbo.Payment (
    payment_id      INT           NOT NULL CONSTRAINT PK_Payment PRIMARY KEY,
    session_id      INT           NOT NULL CONSTRAINT FK_Payment_Session REFERENCES dbo.ChargingSession(session_id),
    payment_method  VARCHAR(20)   NOT NULL,
    card_network    VARCHAR(12)   NULL,
    payment_channel VARCHAR(12)   NOT NULL,
    amount_lkr      DECIMAL(12,2) NOT NULL,
    payment_status  VARCHAR(10)   NOT NULL,
    paid_time       DATETIME2(0)  NOT NULL
);
GO
""")
open(P('01_billing_oltp', '02_load_oltp.sql'), 'w').write("""-- Loads the three CSV files into VoltLanka_OLTP (SQL Server 2017 or later).
-- Edit @p to the folder that holds the CSV files (keep the trailing backslash).
USE VoltLanka_OLTP;
GO
DECLARE @p NVARCHAR(400) = N'C:\\VoltLanka_Sources\\01_billing_oltp\\';
DECLARE @sql NVARCHAR(MAX);
SET @sql = N'BULK INSERT dbo.ChargingSession FROM ''' + @p + N'ChargingSession.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
SET @sql = N'BULK INSERT dbo.Invoice FROM ''' + @p + N'Invoice.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
SET @sql = N'BULK INSERT dbo.Payment FROM ''' + @p + N'Payment.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
GO
SELECT 'ChargingSession' AS tbl, COUNT(*) AS row_count FROM dbo.ChargingSession
UNION ALL SELECT 'Invoice', COUNT(*) FROM dbo.Invoice
UNION ALL SELECT 'Payment', COUNT(*) FROM dbo.Payment;
""")

# ----------------------------------------------------------------------------
# 7. CRM CSVs (with deliberate dirt)
# ----------------------------------------------------------------------------
for c in late_customers:
    fs = first_seen.get(c['id'], START)
    c['reg'] = min(END, fs + dt.timedelta(days=random.randint(1, 7))); c['updated'] = c['reg']


def reg_fmt(d):
    r = random.random()
    return d.strftime('%Y-%m-%d') if r < 0.70 else d.strftime('%d/%m/%Y') if r < 0.90 else d.strftime('%d-%b-%Y')


def dirty_geo(prov, dist):
    if random.random() < 0.06:
        fn = random.choice([str.upper, str.lower, lambda s: s + ' '])
        return fn(prov), fn(dist)
    return prov, dist


def cust_row(c, dirty=True, fmt=reg_fmt):
    prov, dist = dirty_geo(c['province'], c['district']) if dirty else (c['province'], c['district'])
    email = '' if dirty and random.random() < 0.04 else c['email']
    phone = c['phone']
    if dirty:
        if random.random() < 0.03: phone = ''
        elif random.random() < 0.03: phone = '+94' + phone[1:]
        elif random.random() < 0.03: phone = phone[:3] + '-' + phone[3:]
    return [c['id'], c['name'], email, phone, c['nic'], c['city'], dist, prov, fmt(c['reg']), c['tier'], c['status'],
            c['updated'].strftime('%Y-%m-%d')]


CUST_HDR = ['customer_id', 'full_name', 'email', 'phone', 'nic_number', 'address_city', 'district', 'province',
            'registration_date', 'membership_tier', 'customer_status', 'last_updated_date']
crows = [cust_row(c) for c in customers]
for r in random.sample(crows, int(0.015 * len(crows))):
    dup = list(r)
    if random.random() < 0.4: dup[1] = dup[1].lower() + ' '
    crows.insert(random.randint(0, len(crows)), dup)
write_csv(P('02_crm', 'customers.csv'), CUST_HDR, crows)

delta_rows.sort(key=lambda r: r['updated'])
drows = [cust_row(r, dirty=False, fmt=lambda d: d.strftime('%Y-%m-%d')) + ['UPDATE'] for r in delta_rows]
drows += [cust_row(c, dirty=False, fmt=lambda d: d.strftime('%Y-%m-%d')) + ['NEW'] for c in sorted(late_customers, key=lambda c: c['reg'])]
write_csv(P('02_crm', 'customers_delta.csv'), CUST_HDR + ['change_type'], drows)


def veh_row(v, dirty=True):
    make, battery, conn = v['make'], v['battery'], v['connector']
    if dirty:
        if random.random() < 0.04: make = random.choice([make.lower(), make.upper()])
        if random.random() < 0.03: battery = ''
        if conn == 'CCS2' and random.random() < 0.02: conn = random.choice(['CCS 2', 'ccs2'])
    return [v['id'], v['cust'], v['plate'], make, v['model'], v['vtype'], v['year'], battery, conn]


VEH_HDR = ['vehicle_id', 'customer_id', 'plate_number', 'make', 'model', 'vehicle_type', 'model_year', 'battery_capacity_kwh', 'connector_type']
write_csv(P('02_crm', 'vehicles.csv'), VEH_HDR, [veh_row(v) for v in vehicles])
write_csv(P('02_crm', 'vehicles_delta.csv'), VEH_HDR, [veh_row(v, dirty=False) for v in late_vehicles])

# ----------------------------------------------------------------------------
# 8. Excel asset register
# ----------------------------------------------------------------------------
wb = Workbook()
hdr_font = Font(name='Arial', bold=True, color='FFFFFF')
hdr_fill = PatternFill('solid', start_color='1F4E78')
body_font = Font(name='Arial', size=10)


def sheet(ws, header, rows, widths, date_cols=()):
    ws.append(header)
    for r in rows: ws.append(r)
    for c in ws[1]:
        c.font, c.fill, c.alignment = hdr_font, hdr_fill, Alignment(horizontal='center')
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = body_font
            if isinstance(c.value, dt.date): c.number_format = 'yyyy-mm-dd'
    for i, w in enumerate(widths, 1): ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = 'A2'


srows = []
for s in stations:
    prov = s['province']
    if random.random() < 0.05: prov = random.choice([prov.upper(), prov.lower(), prov + ' '])
    opn = s['open']
    srows.append([s['id'], s['name'], s['type'], s['city'], s['district'], prov, s['lat'], s['lon'], opn, s['operator']])
for i in random.sample(range(len(srows)), 2):  # two text-typed dates
    srows[i][8] = srows[i][8].strftime('%d/%m/%Y')
ws = wb.active; ws.title = 'Station'
sheet(ws, ['station_id', 'station_name', 'station_type', 'city', 'district', 'province', 'latitude', 'longitude', 'opening_date', 'operator_name'],
      srows, [12, 34, 14, 16, 16, 16, 11, 11, 14, 24])
ws2 = wb.create_sheet('Charger')
sheet(ws2, ['charger_id', 'station_id', 'charger_type', 'power_kw', 'connector_type', 'install_date', 'firmware_version',
            'previous_firmware_version', 'firmware_upgrade_date', 'charger_status', 'decommission_date'],
      [[c['id'], c['station']['id'], c['type'], c['power'], c['connector'], c['install'], c['fw'], c['prev_fw'], c['fw_date'],
        c['status'], c['decom']] for c in chargers], [12, 12, 16, 10, 16, 14, 16, 24, 20, 16, 18])
wb.save(P('03_asset_register', 'VoltLanka_Asset_Register.xlsx'))

# ----------------------------------------------------------------------------
# 9. Telemetry logs
# ----------------------------------------------------------------------------
for c in chargers:
    for st, en, code in c['outages']:
        if st.date() <= END: events[st.date()].append((st, c['id'], 'FAULT', '0.00', code, ''))
        if en.date() <= END: events[en.date()].append((en, c['id'], 'RECOVERY', '', code, ''))
for d in all_days:
    for c in chargers:
        if not is_active(c, d): continue
        for h in (0, 8, 16):
            t = dt.datetime.combine(d, dt.time(h, 0, random.randint(0, 40)))
            if any(o[0] <= t < o[1] for o in c['outages']): continue
            down = sum(max(0, (min(o[1], t) - max(o[0], t - dt.timedelta(hours=8))).total_seconds()) for o in c['outages'])
            events[d].append((t, c['id'], 'HEARTBEAT', '0.00', '', str(int(28800 - down))))
n_lines = 0
for d in all_days:
    lines = []
    for t, cid, et, kwh, code, up in sorted(events[d], key=lambda e: (e[0], e[1])):
        ts = t.strftime(FMT) if random.random() > 0.05 else t.strftime('%d/%m/%Y %H:%M:%S')
        line = f'{ts}|{cid}|{et}|{kwh}|{code}|{up}'
        if random.random() < 0.002: line = line[:random.randint(10, len(line) - 5)]
        lines.append(line)
    n_lines += len(lines)
    with open(P('05_telemetry', f'telemetry_{d:%Y%m%d}.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')

# ----------------------------------------------------------------------------
# 10. Step 6 completion files
# ----------------------------------------------------------------------------
b1 = [(i, c) for i, d0, c in completions if d0 < dt.date(2026, 1, 1)]
b2 = [(i, c) for i, d0, c in completions if d0 >= dt.date(2026, 1, 1) and c <= dt.datetime(2026, 3, 31, 23, 59, 59)]
write_csv(P('06_accumulating_fact', 'txn_completion_batch1.csv'), ['txn_id', 'accm_txn_complete_time'], [(i, c.strftime(FMT)) for i, c in b1])
write_csv(P('06_accumulating_fact', 'txn_completion_batch2.csv'), ['txn_id', 'accm_txn_complete_time'], [(i, c.strftime(FMT)) for i, c in b2])

# ----------------------------------------------------------------------------
# 11. Summary
# ----------------------------------------------------------------------------
st = Counter(s[12] for s in sessions)
summary = {
    'period': f'{START} to {END}', 'stations': len(stations), 'chargers': len(chargers),
    'customers_crm_rows': len(crows), 'customers_unique': len(customers), 'customers_delta_rows': len(drows),
    'vehicles': len(vehicles), 'late_vehicles': len(late_vehicles), 'tariffs': len(tariffs), 'promotions': len(promos),
    'sessions': len(sessions), 'invoices': len(invoices), 'payments': len(payments), 'telemetry_files': len(all_days),
    'telemetry_lines': n_lines, 'completion_batch1_rows': len(b1), 'completion_batch2_rows': len(b2),
    'session_status': dict(st), 'total_energy_kwh': round(sum(float(s[8]) for s in sessions), 1),
    'total_invoiced_lkr': round(sum(float(i[6]) for i in invoices), 2),
    'sessions_by_province': dict(Counter({ch['id']: ch['station']['province'] for ch in chargers}[s[3]] for s in sessions)),
}
json.dump(summary, open(P('.', 'generation_summary.json'), 'w'), indent=2, default=str)
print(json.dumps(summary, indent=2, default=str))
