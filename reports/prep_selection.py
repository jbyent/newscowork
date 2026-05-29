import json, sys

selected_urls = [
    "https://biz.chosun.com/industry/car/2026/05/28/2HJQHKPXFFBHDNO3FXQZTJOWJU/",
    "https://biz.chosun.com/international/international_general/2026/05/27/KRWX7HTLUBEFBB3VKXNM2YOSGE/",
    "https://www.edaily.co.kr/news/newspath.asp?newsid=03995046645453512",
    "https://www.financialpost.co.kr/news/articleView.html?idxno=260747",
    "https://ilyo.co.kr/?ac=article_view&entry_id=511103",
    "https://www.news1.kr/world/usa-canada/6180254",
    "https://www.theguru.co.kr/news/article.html?no=102347",
    "https://www.theguru.co.kr/news/article.html?no=102352",
    "https://www.electimes.com/news/articleView.html?idxno=368538",
    "https://www.ekn.kr/web/view.php?key=20260528028208668",
    "https://www.digitaltoday.co.kr/news/articleView.html?idxno=669846",
    "http://mbnmoney.mbn.co.kr/news/view?news_no=MM1005845677",
    "https://zdnet.co.kr/view/?no=20260526172701",
    "https://www.ichannela.com/news/main/news_detailPage.do?publishId=000000531466",
    "http://www.rightknow.co.kr/news/articleView.html?idxno=34132",
    "http://www.newsworker.co.kr/news/articleView.html?idxno=428846",
    "https://news.skbroadband.com/news/articleView.html?idxno=228076",
    "http://www.fnnews.com/news/202605281109253646",
    "https://www.vietnam.vn/ko/san-xuat-o-to-dong-nam-a-buoc-vao-giai-doan-canh-tranh-moi",
    "http://www.bizwnews.com/news/articleView.html?idxno=137544",
    "https://www.iea.org/reports/global-ev-outlook-2026/trends-in-electric-cars",
    "https://www.scmp.com/economy/china-economy/article/3355063/china-unveils-auto-industry-blueprint-set-ev-ai-vehicle-and-semiconductor-standards",
    "https://autonews.gasgoo.com/articles/news/ponyai-q1-robotaxi-revenue-surges-nearly-fourfold-autonomous-driving-starts-generating-its-own-cash-flow-2059603802884468737",
    "https://www.cnbc.com/2026/05/28/nio-surges-9percent-after-releasing-first-flagship-ev-in-more-than-two-years.html",
    "https://www.nytimes.com/2026/05/27/business/ferrari-luce-electric-ev-backlash.html",
    "https://www.abc10.com/video/news/nation-world/waymo-pulls-self-driving-taxis-from-us-freeways-after-safety-concerns/103-5684e77e-6567-4b4d-8431-b679e0253a4a",
    "https://www.bbc.com/news/articles/c4g8vg72z43o",
    "https://theicct.org/publication/european-car-market-monitor-apr-2026/",
    "https://www.freep.com/story/money/cars/stellantis/2026/05/27/stellantis-software-strategy-applied-intuition-silicon-valley/90267896007/",
    "https://www.aljazeera.com/economy/2026/5/27/chinas-ev-exports-surge-40-percent-in-april"
]

with open("reports/2026-05-28-1359-auto-ko_slim.json", encoding="utf-8") as f:
    slim = json.load(f)

url_to_slim = {a["url"]: a for a in slim}
# Also try candidates
with open("reports/2026-05-28-1359-auto-ko_candidates.json", encoding="utf-8") as f:
    cands = json.load(f)
url_to_cand = {a["url"]: a for a in cands["articles"]}

with open("reports/2026-05-28-1359-auto-ko.bodies.json", encoding="utf-8") as f:
    bodies = json.load(f)

results = []
for url in selected_urls:
    slim_a = url_to_slim.get(url) or url_to_cand.get(url)
    body_info = bodies.get(url, {})
    results.append({
        "url": url,
        "title": slim_a["title"] if slim_a else "",
        "domain": slim_a["domain"] if slim_a else "",
        "published_at": slim_a["published_at"] if slim_a else "",
        "rss_summary": slim_a["summary"] if slim_a else "",
        "body": body_info.get("body", ""),
        "body_length": body_info.get("body_length", 0),
        "fetch_status": body_info.get("fetch_status", "unknown")
    })

with open("reports/selection_data.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print(f"Done: {len(results)} articles")
for r in results:
    print(f"  [{r['fetch_status']}] len={r['body_length']} | {r['title'][:50]}")
