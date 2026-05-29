import json, sys, argparse

parser = argparse.ArgumentParser(description='Merge 4-language fetch results into slim file')
parser.add_argument('--field', required=True, choices=['auto', 'battery', 'robot', 'semi'],
                    help='Industry field')
parser.add_argument('--run-id', required=True,
                    help='Run ID (e.g., 2026-05-15-0700-auto)')
args = parser.parse_args()

field = args.field
run_id = args.run_id

langs = ['ko', 'en', 'zh', 'ja']
all_articles = []
stats = {}

for lang in langs:
    path = f'reports/{field}_{lang}.json'
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = json.load(f)
        arts = data.get('articles', [])
        for a in arts:
            a['lang'] = lang
        all_articles.extend(arts)
        stats[lang] = len(arts)
    except Exception as e:
        print(f'Warning: {path} 로드 실패: {e}', file=sys.stderr)
        stats[lang] = 0

slim = []
for a in all_articles:
    slim.append({
        'lang': a.get('lang'),
        'title': a.get('title', ''),
        'url': a.get('url', ''),
        'domain': a.get('domain', ''),
        'published_at': a.get('published_at', ''),
        'body_length': a.get('body_length', 0),
        'fetch_status': a.get('fetch_status', ''),
        'summary': a.get('summary_or_description', ''),
        'body_preview': (a.get('body') or '')[:200],
    })

out = f'reports/{run_id}_slim.json'
with open(out, 'w', encoding='utf-8') as f:
    json.dump(slim, f, ensure_ascii=False, indent=4)

total = sum(stats.values())
lang_stats = ', '.join(f'{l}={stats[l]}' for l in langs)
print(f'Total: {total}, {lang_stats}')
print(f'Written: {out}')
