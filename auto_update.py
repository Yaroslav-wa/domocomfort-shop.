import urllib.request, xml.etree.ElementTree as ET, json, re, html as html_lib, time, os

XML_URL = os.environ["XML_URL"]
req = urllib.request.Request(XML_URL, headers={"User-Agent": "Mozilla/5.0"})
root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())

cats = {}
for c in root.findall(".//category"):
    cid = c.get("id")
    if cid and c.text:
        cats[cid] = c.text.strip()

def clean_html_text(raw):
    if not raw:
        return ""
    txt = html_lib.unescape(raw)
    txt = re.sub(r"<(br|p|div|li|tr|h[1-6])[^>]*>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.splitlines()]
    return "\n".join([ln for ln in lines if ln])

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

    sell_price = int(round(max(drop_price * 1.45, drop_price + 100)))
    cat_el = offer.find("categoryId")
    cat_name = cats.get((cat_el.text or "").strip(), "Інше") if cat_el is not None else "Інше"
    pics = [(p.text or "").strip() for p in offer.findall("picture") if p.text and p.text.strip()]

    desc_el = offer.find("description_ua") if offer.find("description_ua") is not None else offer.find("description")
    raw_desc = (desc_el.text or "").strip() if desc_el is not None else ""
    extra_imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html_lib.unescape(raw_desc), flags=re.I)
    for u in extra_imgs:
        if u not in pics:
            pics.append(u)
    img = pics[0] if pics else ""
    desc = clean_html_text(raw_desc)

    code_src = vcode or oid
    m = re.match(r"^([А-ЯІЇЄҐA-Za-z]{1,6})[\-\s_\/]?\d+", code_src)
    if m:
        prefix = m.group(1).upper()
        warehouse = f"Склад «{prefix}»"
    else:
        warehouse = "Склад: Основний склад"

    old = old_products.get(oid, {})
    final_name = old.get("name") if old.get("name") and re.search(r"[іїєґІЇЄҐ]", old.get("name", "")) else name
    old_desc = clean_html_text(old.get("description", ""))
    final_desc = old_desc if old_desc and re.search(r"[іїєґІЇЄҐ]", old_desc) else desc

    new_list.append({
        "id": oid,
        "code": vcode,
        "name": final_name,
        "price": sell_price,
        "category": cat_name,
        "image": img,
        "images": pics,
        "description": final_desc,
        "warehouse": warehouse,
         "status": "promo" if ("акці" in cat_name.lower() or "розпродаж" in cat_name.lower() or offer.find("promo") is not None) else "in"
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

print("Оновлено товарів з фото та чистим описом:", len(new_list))
