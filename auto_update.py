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
for offer in root.findall(".//offer"):
    if offer.get("available", "true") == "false":
        continue
    oid = str(offer.get("id") or "")

    vcode = ""
    for tag in ["vendorCode", "article", "sku", "code"]:
        el = offer.find(tag)
        if el is not None and el.text and el.text.strip():
            vcode = el.text.strip()
            break
    if not vcode:
        for p in offer.findall("param"):
            pname = (p.get("name") or "").lower()
            if any(w in pname for w in ["артикул", "код", "sku", "article"]):
                if p.text and p.text.strip():
                    vcode = p.text.strip()
                    break
    if not vcode:
        vcode = oid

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

    old_price_el = offer.find("oldprice")
    is_promo = False
    if old_price_el is not None and old_price_el.text:
        try:
            if float(old_price_el.text.strip()) > drop_price:
                is_promo = True
        except Exception:
            pass

    sell_price = int(round(max(drop_price * 1.45, drop_price + 100)))
    cat_el = offer.find("categoryId")
    cat_name = cats.get((cat_el.text or "").strip(), "Інше") if cat_el is not None else "Інше"
    pics = [(p.text or "").strip() for p in offer.findall("picture") if p.text and p.text.strip()]
    img = pics[0] if pics else ""
    desc_el = offer.find("description_ua") if offer.find("description_ua") is not None else offer.find("description")
    desc = (desc_el.text or "").strip() if desc_el is not None else ""

    code_src = vcode or oid
    m = re.match(r"^([А-ЯІЇЄҐA-Za-z]{1,6})[\-\s_\/]?\d+", code_src)
    if m:
        prefix = m.group(1).upper()
        warehouse = f"Склад «{prefix}»"
    else:
        warehouse = "Склад: Основний склад"

    old = old_products.get(oid, {})
    final_name = old.get("name") if old.get("name") and re.search(r"[іїєґІЇЄҐ]", old.get("name", "")) else name
    final_desc = old.get("description") if old.get("description") and re.search(r"[іїєґІЇЄҐ]", old.get("description", "")) else desc

    status = "promo" if old.get("status") == "promo" or is_promo else "in"

    new_list.append({
        "id": oid,
        "code": vcode,
        "name": final_name,
        "price": sell_price,
        "category": cat_name,
        "image": img,
        "description": final_desc,
        "warehouse": warehouse,
        "status": status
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

print("Товарів в наявності:", len(new_list))
