import urllib.request, xml.etree.ElementTree as ET, json, re, time, os, zipfile

XML_URL = os.environ["XML_URL"]
req = urllib.request.Request(XML_URL, headers={"User-Agent": "Mozilla/5.0"})
root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())

wh_map = {}
xlsx_headers = []
if os.path.exists("warehouses.xlsx"):
    try:
        with zipfile.ZipFile("warehouses.xlsx") as z:
            strings = []
            if "xl/sharedStrings.xml" in z.namelist():
                sroot = ET.fromstring(z.read("xl/sharedStrings.xml"))
                for si in sroot.findall(".//{*}si"):
                    strings.append("".join(t.text or "" for t in si.findall(".//{*}t")))
            sheet_name = sorted([n for n in z.namelist() if n.startswith("xl/worksheets/sheet")])[0]
            sroot = ET.fromstring(z.read(sheet_name))
            rows = []
            for r in sroot.findall(".//{*}row"):
                vals = {}
                for c in r.findall("{*}c"):
                    ref = re.sub(r"\d+", "", c.get("r", ""))
                    v = c.find("{*}v")
                    t = c.get("t", "")
                    if v is not None and v.text is not None:
                        vals[ref] = strings[int(v.text)] if t == "s" else v.text
                    else:
                        it = c.find(".//{*}t")
                        vals[ref] = it.text if it is not None and it.text else ""
                rows.append(vals)
            if rows:
                hdr = rows[0]
                xlsx_headers = list(hdr.values())
                id_col = next((k for k, v in hdr.items() if any(w in v.lower() for w in ["код", "артикул", "id", "sku"])), "")
                wh_col = next((k for k, v in hdr.items() if any(w in v.lower() for w in ["склад", "постачальник", "поставщик", "warehouse", "supplier", "бренд", "vendor"])), "")
                if id_col and wh_col:
                    for r in rows[1:]:
                        cid = str(r.get(id_col, "")).strip()
                        cwh = str(r.get(wh_col, "")).strip()
                        if cid and cwh:
                            wh_map[cid] = cwh
    except Exception as e:
        print("XLSX read error:", e)

cats = {}
for c in root.findall(".//category"):
    cid = c.get("id")
    if cid and c.text:
        cats[cid] = c.text.strip()

old_products = {}
if os.path.exists("products.js"):
    with open("products.js", "r", encoding="utf-8") as f:
        txt = f.read()
    try:
        arr = json.loads(txt[txt.find("["):].rstrip(" ;\n\r"))
        for item in arr:
            old_products[str(item.get("id"))] = item
    except Exception:
        pass

new_list = []
for offer in root.findall(".//offer"):
    if offer.get("available", "true") == "false":
        continue
    oid = str(offer.get("id") or "")
    vcode_el = offer.find("vendorCode")
    vcode = (vcode_el.text or "").strip() if vcode_el is not None else ""
    name_el = offer.find("name_ua") if offer.find("name_ua") is not None else offer.find("name")
    name = (name_el.text or "").strip() if name_el is not None else ""
    if not name:
        continue
    price_el = offer.find("price")
    try:
        drop_price = float((price_el.text or "0").strip())
    except Exception:
        drop_price = 0
    if drop_price <= 0:
        continue

    sell_price = int(round(max(drop_price * 1.45, drop_price + 100)))
    cat_el = offer.find("categoryId")
    cat_name = cats.get((cat_el.text or "").strip(), "Інше") if cat_el is not None else "Інше"
    pic_el = offer.find("picture")
    img = (pic_el.text or "").strip() if pic_el is not None else ""
    desc_el = offer.find("description_ua") if offer.find("description_ua") is not None else offer.find("description")
    desc = (desc_el.text or "").strip() if desc_el is not None else ""

    raw_wh = wh_map.get(oid) or wh_map.get(vcode) or ""
    warehouse = raw_wh if raw_wh.lower().startswith("склад") else (f"Склад: {raw_wh}" if raw_wh else "Склад: Основний склад")

    old = old_products.get(oid, {})
    final_name = old.get("name") if old.get("name") and re.search(r"[іїєґІЇЄҐ]", old.get("name", "")) else name
    final_desc = old.get("description") if old.get("description") and re.search(r"[іїєґІЇЄҐ]", old.get("description", "")) else desc

    new_list.append({
        "id": oid,
        "name": final_name,
        "price": sell_price,
        "category": cat_name,
        "image": img,
        "description": final_desc,
        "warehouse": warehouse
    })

if len(new_list) > 500:
    with open("products.js", "w", encoding="utf-8") as f:
        f.write("const ALL_PRODUCTS = " + json.dumps(new_list, ensure_ascii=False) + ";\n")
    v = int(time.time())
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = re.sub(r"products\.js(\?v=\d+)?", f"products.js?v={v}", html)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    sw_code = (
        "const CACHE_NAME = 'domocomfort-" + str(v) + "';\n"
        "self.addEventListener('install', e => self.skipWaiting());\n"
        "self.addEventListener('activate', e => {\n"
        "  e.waitUntil(caches.keys().then(keys => Promise.all(keys.map(k => caches.delete(k)))).then(() => self.clients.claim()));\n"
        "});\n"
        "self.addEventListener('fetch', e => {\n"
        "  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));\n"
        "});\n"
    )
    with open("sw.js", "w", encoding="utf-8") as f:
        f.write(sw_code)

print("Товарів:", len(new_list), "| Складів із warehouses.xlsx:", len(set(wh_map.values())), "| Колонки:", xlsx_headers)
