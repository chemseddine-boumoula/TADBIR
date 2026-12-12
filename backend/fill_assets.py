import sqlite3, shutil, glob, os, sys, zipfile, io, time, csv, calendar

DB = 'tadbir.db'
APPLY = len(sys.argv) > 1 and sys.argv[1] == 'apply'
YEAR = 2024
NAME = 'algeria_water_storage_58_wilayas_2000_2026_corrected.csv'

def load_rows():
    home = os.path.expanduser('~')
    for d in ['data_import/data', home + '/tadbir/backend/data_import/data']:
        p = os.path.join(d, NAME)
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

def empty_count():
    return c.execute("select count(*) from wilayas w where cast(w.code as int)<=58 and not exists (select 1 from water_assets a where a.host_wilaya_code=w.code)").fetchone()[0]

print('wilayas 01-58 without hosted asset BEFORE:', empty_count())
if APPLY:
    bak = DB + '.bak-' + time.strftime('%Y%m%d-%H%M%S')
    shutil.copy(DB, bak)
    print('backup:', bak)

todo = [r[0] for r in c.execute("select w.code from wilayas w where cast(w.code as int)<=58 and not exists (select 1 from water_assets a where a.host_wilaya_code=w.code) order by 1")]
src = c.execute("select id from sources where code='mizan_handoff_2024'").fetchone()
added = 0
skipped = []
try:
    if APPLY and src is None:
        c.execute("insert into sources(code,name,source_type,organization,description,created_at) values('mizan_handoff_2024','MIZAN handoff water storage 2024','csv_upload','MIZAN','Monthly 2024 storage/inflow/outflow/groundwater from mizan_fastapi_handoff.zip (mixed synthetic and measured).',datetime('now'))")
        src = c.execute("select id from sources where code='mizan_handoff_2024'").fetchone()
    sid = src[0] if src else -1
    for code in todo:
        g = sorted(by.get(int(code), []), key=lambda r: int(r['Month']))
        sa = c.execute("select id from service_areas where wilaya_code=?", (code,)).fetchone()
        if len(g) != 12 or sa is None:
            skipped.append(code)
            continue
        cap = max(f(r['Total_Dam_Capacity_MCM']) for r in g)
        is_res = cap > 0
        kind = 'reservoir' if is_res else 'wellfield'
        design = cap if is_res else sum(f(r['Groundwater_Extraction_MCM']) for r in g)
        added += 1
        if not APPLY:
            continue
        cur = c.execute("insert into water_assets(code,name,asset_type,host_wilaya_code,design_capacity_mm3,operational_status,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
            ('AST-IMP-' + code, 'Imported ' + kind + ' ' + code, kind, code, design, 'active', 'SIMULATED', 'medium', sid))
        aid = cur.lastrowid
        if is_res:
            c.execute("insert into reservoirs(asset_id,total_capacity_mm3,dead_storage_mm3,usable_capacity_mm3,initial_storage_mm3,evaporation_rate_monthly) values(?,?,?,?,?,?)",
                (aid, cap, 0.0, cap, f(g[0]['Stored_Water_Volume_MCM']), 0.015))
        for r in g:
            m = int(r['Month'])
            ps = '%d-%02d-01' % (YEAR, m)
            pe = '%d-%02d-%02d' % (YEAR, m, calendar.monthrange(YEAR, m)[1])
            if is_res:
                rows = [('inflow', f(r['Monthly_Inflow_MCM'])), ('release', f(r['Monthly_Outflow_MCM'])), ('storage', f(r['Stored_Water_Volume_MCM']))]
            else:
                rows = [('production', f(r['Groundwater_Extraction_MCM']))]
            for var, val in rows:
                c.execute("insert into observations(asset_id,variable,period_start,period_end,value,unit,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
                    (aid, var, ps, pe, val, 'Mm3', 'SIMULATED', 'medium', sid))
        c.execute("insert into asset_service_links(asset_id,service_area_id,wilaya_code,period_start,period_end,service_share,status,quality,source_id) values(?,?,?,?,?,?,?,?,?)",
            (aid, sa[0], code, '%d-01-01' % YEAR, '%d-12-31' % YEAR, 1.0, 'SIMULATED', 'medium', sid))
    if APPLY:
        c.commit()
except Exception as e:
    c.rollback()
    raise SystemExit('ROLLED BACK: ' + repr(e))
print('assets to add' if not APPLY else 'assets added:', added)
print('skipped (no data or no service area):', skipped)
print('wilayas 01-58 without hosted asset AFTER:', empty_count())
if not APPLY:
    print('DRY RUN only. Re-run with: python3 fill_assets.py apply')
