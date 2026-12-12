import sqlite3, shutil, glob, os, sys, zipfile, io, time, csv, calendar

DB = 'tadbir.db'
APPLY = len(sys.argv) > 1 and sys.argv[1] == 'apply'
YEAR = 2024
NAME = 'algeria_water_storage_58_wilayas_2000_2026_corrected.csv'
TARGETS = ['07', '16', '31']

def load_rows():
    home = os.path.expanduser('~')
    p = 'data_import/data/' + NAME
    if os.path.exists(p):
        return list(csv.DictReader(open(p, encoding='utf-8-sig', newline='')))
    for z in glob.glob(home + '/Downloads/mizan_fastapi_handoff*.zip'):
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.endswith(NAME):
                    txt = zf.read(n).decode('utf-8-sig')
                    return list(csv.DictReader(io.StringIO(txt)))
    raise SystemExit('storage csv not found')

def f(x):
    try:
        return float(x)
    except Exception:
        return 0.0

by = {}
for r in load_rows():
    if int(r['Year']) == YEAR:
        by.setdefault(int(r['Wilaya_Code']), []).append(r)

c = sqlite3.connect(DB)
c.execute('PRAGMA foreign_keys=ON')
if APPLY:
    bak = DB + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy(DB, bak)
    print('backup:', bak)

src = c.execute("select id from sources where code='mizan_handoff_2024'").fetchone()
sid = src[0] if src else -1
added = []
try:
    for code in TARGETS:
        g = sorted(by.get(int(code), []), key=lambda r: int(r['Month']))
        sa = c.execute("select id from service_areas where wilaya_code=?", (code,)).fetchone()
        exists = c.execute("select 1 from water_assets where code=?", ('AST-DAM-' + code,)).fetchone()
        if len(g) != 12 or sa is None or exists:
            print('skip', code, 'rows=%d' % len(g), 'sa=%s' % (sa is not None), 'exists=%s' % bool(exists))
            continue
        cap = max(f(r['Total_Dam_Capacity_MCM']) for r in g)
        added.append((code, cap))
        if not APPLY:
            continue
        cur = c.execute("insert into water_assets(code,name,asset_type,host_wilaya_code,design_capacity_mm3,operational_status,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
            ('AST-DAM-' + code, 'Imported reservoir ' + code, 'reservoir', code, cap, 'active', 'SIMULATED', 'medium', sid))
        aid = cur.lastrowid
        c.execute("insert into reservoirs(asset_id,total_capacity_mm3,dead_storage_mm3,usable_capacity_mm3,initial_storage_mm3,evaporation_rate_monthly) values(?,?,?,?,?,?)",
            (aid, cap, 0.0, cap, f(g[0]['Stored_Water_Volume_MCM']), 0.015))
        for r in g:
            m = int(r['Month'])
            ps = '%d-%02d-01' % (YEAR, m)
            pe = '%d-%02d-%02d' % (YEAR, m, calendar.monthrange(YEAR, m)[1])
            rows = [('inflow', f(r['Monthly_Inflow_MCM'])), ('release', f(r['Monthly_Outflow_MCM'])), ('storage', f(r['Stored_Water_Volume_MCM']))]
            for var, val in rows:
                c.execute("insert into observations(asset_id,variable,period_start,period_end,value,unit,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
                    (aid, var, ps, pe, val, 'Mm3', 'SIMULATED', 'medium', sid))
        c.execute("insert into asset_service_links(asset_id,service_area_id,wilaya_code,period_start,period_end,service_share,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
            (aid, sa[0], code, '%d-01-01' % YEAR, '%d-12-31' % YEAR, 0.0, 'SIMULATED', 'medium', sid))
    if APPLY:
        c.commit()
except Exception as e:
    c.rollback()
    raise SystemExit('ROLLED BACK: ' + repr(e))
print('would add:' if not APPLY else 'added:', added)
if not APPLY:
    print('DRY RUN only. Re-run with: python3 fix_dams.py apply')
