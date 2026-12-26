import urllib.request, xml.etree.ElementTree as ET, json, re, time, os
from concurrent.futures import ThreadPoolExecutor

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

def fetch_warehouse(url):
    if not url:
        return ""
    try:
        r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(r, timeout=12).read().decode("utf-8", errors="ignore")
        clean = re.sub(r"<[^>]+>", " ", html)
        clean = re.sub(r"\s+", " ", clean)
        m = re.search(r"(?:Склад|Постачальник|Поставщик|Відправка зі складу)\s*[:\-–]\s*([А-ЯІЇЄҐA-Z0-9][^.,;|\n]{1,40})", clean)
        if m:
            val = m.group(1).strip()
            if len(val) > 1 and "усі" not in val.lower() and "основний" not in val.lower():
                return val
    except Exception:
        pass
    return ""

offers_data = []
urls_to_fetch = {}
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
    pics = [(p.text or "").strip() for p in offer.findall("picture") if p.text and p.text.strip()]
    img = pics[0] if pics else ""
    desc_el = offer.find("description_ua") if offer.find("description_ua") is not None else offer.find("description")
    desc = (desc_el.text or "").strip() if desc_el is not None else ""
    url_el = offer.find("url")
    purl = (url_el.text or "").strip() if url_el is not None else ""

    old = old_products.get(oid, {})
    old_wh = old.get("warehouse", "")
    need_fetch = not old_wh or "Основний" in old_wh or "№275" in old_wh
    if need_fetch and purl:
        urls_to_fetch[oid] = purl

    offers_data.append((oid, name, sell_price, cat_name, img, desc, old, old_wh))

fetched_wh = {}
if urls_to_fetch:
    items = list(urls_to_fetch.items())
    with ThreadPoolExecutor(max_workers=20) as ex:
        results = ex.map(lambda kv: (kv[0], fetch_warehouse(kv[1])), items)
        for oid, wh in results:
            if wh:
                fetched_wh[oid] = wh

new_list = []
wh_counts = {}
for oid, name, sell_price, cat_name, img, desc, old, old_wh in offers_data:
    raw_wh = fetched_wh.get(oid) or old_wh
    if not raw_wh or "Основний" in raw_wh:
        warehouse = "Склад: Основний склад"
    else:
        warehouse = raw_wh if raw_wh.lower().startswith("склад") else f"Склад: {raw_wh}"
    wh_counts[warehouse] = wh_counts.get(warehouse, 0) + 1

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

print("Товарів:", len(new_list), "| Склади:", sorted(wh_counts.items(), key=lambda x: -x[1])[:25])
