import urllib.request, xml.etree.ElementTree as ET, json, re, time, os

XML_URL = os.environ["XML_URL"]
req = urllib.request.Request(XML_URL, headers={"User-Agent": "Mozilla/5.0"})
root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())

# Тут можна підписати реальні назви складів, наприклад: "275": "Склад №1 (Одеса)"
WAREHOUSE_NAMES = {}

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
wh_counts = {}
for offer in root.findall(".//offer"):
    if offer.get("available", "true") == "false":
        continue
    oid = str(offer.get("id") or "")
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

    raw_wh = ""
    for p in offer.findall("param"):
        pname = (p.get("name") or "").lower()
        if any(w in pname for w in ["склад", "постачальник", "поставщик", "warehouse", "supplier", "відправка"]):
            if p.text and p.text.strip():
                raw_wh = p.text.strip()
                break
    if not raw_wh:
        for tag in ["supplier", "warehouse"]:
            el = offer.find(tag)
            if el is not None and el.text and el.text.strip():
                raw_wh = el.text.strip()
                break
    if not raw_wh:
        m = re.search(r"/products/(\d+)/", img)
        if m:
            wh_id = m.group(1)
            raw_wh = WAREHOUSE_NAMES.get(wh_id, f"Склад №{wh_id}")

    warehouse = raw_wh if raw_wh.lower().startswith("склад") else (f"Склад: {raw_wh}" if raw_wh else "Склад: Основний склад")
    wh_counts[warehouse] = wh_counts.get(warehouse, 0) + 1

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

print("Товарів:", len(new_list), "| Склади:", sorted(wh_counts.items(), key=lambda x: -x[1])[:20])
