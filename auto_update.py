import urllib.request, xml.etree.ElementTree as ET, json, re, time, os

XML_URL = os.environ["XML_URL"]
req = urllib.request.Request(XML_URL, headers={"User-Agent": "Mozilla/5.0"})
root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())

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
warehouses_found = set()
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

    wh_name = ""
    for attr_k, attr_v in offer.attrib.items():
        if any(k in attr_k.lower() for k in ["sklad", "warehouse", "supplier", "vendor", "store"]):
            if attr_v and attr_v.strip():
                wh_name = attr_v.strip()
                break
    if not wh_name:
        for child in offer:
            tag_l = child.tag.lower()
            pname_l = (child.get("name") or "").lower()
            if any(k in tag_l or k in pname_l for k in ["склад", "постачальник", "поставщик", "sklad", "warehouse", "supplier", "vendor", "company", "store"]):
                if child.text and child.text.strip():
                    wh_name = child.text.strip()
                    break
    if not wh_name:
        m = re.search(r"/sklad[_-]?(\d+)|/s(\d+)/|sklad(\d+)", img.lower())
        if m:
            num = next(g for g in m.groups() if g)
            wh_name = f"Склад №{num}"
        elif "-" in oid and oid.split("-")[0].isdigit():
            wh_name = f"Склад №{oid.split('-')[0]}"

    old = old_products.get(oid, {})
    if not wh_name and old.get("warehouse") and "Основний" not in old.get("warehouse", ""):
        warehouse = old.get("warehouse")
    else:
        warehouse = wh_name if wh_name.lower().startswith("склад") else (f"Склад: {wh_name}" if wh_name else "Склад: Основний склад")

    warehouses_found.add(warehouse)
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
    print("Успішно оновлено товарів:", len(new_list), "| Склади:", sorted(list(warehouses_found))[:15])
