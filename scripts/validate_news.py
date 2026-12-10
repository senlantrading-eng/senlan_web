#!/usr/bin/env python3
"""Validate canonical recent news links on the bilingual news landing page."""
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import re
from pathlib import Path
from urllib.parse import urljoin
from generate_sitemaps import ROOT, SITE, Metadata, collect, lastmod
from check_seo import Tags

SCHEMA_BLOCK = re.compile(r'(?m)^[ \t]*<script type="application/ld\+json"(?: id="news-collection")?>\s*(.*?)</script>\n?', re.S)
NEWS_URL = SITE + '/daily.html'


def card_links(tags):
    return [urljoin(NEWS_URL, attrs['href']) for tag, attrs in tags
            if tag == 'a' and 'news-card' in attrs.get('class', '').split()]


def collection(pages, cards, modified):
    urls = [url for url in dict.fromkeys(cards) if pages.get(url, {}).get('headline')]
    return {
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        '@id': NEWS_URL + '#collection',
        'url': NEWS_URL,
        'name': 'SENLAN TRADING News',
        'description': 'Market briefs on cement, clinker, GBFS, GGBFS and dry bulk freight.',
        'inLanguage': ['en', 'zh-CN'],
        'dateModified': modified,
        'publisher': {'@id': SITE + '/#organization'},
        'isPartOf': {'@id': SITE + '/#website'},
        'mainEntity': {
            '@type': 'ItemList',
            'itemListElement': [
                {'@type': 'ListItem', 'position': position, 'url': url, 'name': pages[url]['headline']}
                for position, url in enumerate(urls, 1)
            ],
        },
    }


def render_collection(root, modified):
    path = root / 'daily.html'
    source = path.read_text(encoding='utf-8')
    data = collection(collect(root), card_links(Tags(source).tags), modified)
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    block = f'<script type="application/ld+json" id="news-collection">{payload}</script>'
    source = SCHEMA_BLOCK.sub(
        lambda match: '' if json.loads(match[1]).get('@type') == 'CollectionPage' else match[0],
        source,
    )
    return source.replace('</head>', f'  {block}\n</head>')


def validate(root=ROOT, count=4, source=None):
    pages=collect(root)
    articles=sorted((url for url,data in pages.items() if data.get('headline') and re.search(r'/20\d\d-\d\d-\d\d-',url)),key=lambda u:u.rsplit('/',1)[-1],reverse=True)[:count]
    if not articles: raise ValueError('No canonical articles found')
    if source is None:
        source = (root/'daily.html').read_text(encoding='utf-8')
    tags = Tags(source).tags
    cards=card_links(tags)
    payload=Metadata(source).schemas
    schemas=[obj for obj in payload if obj.get('@type') == 'CollectionPage']
    if cards[:len(articles)]!=articles: raise ValueError('Recent canonical news cards are missing or out of order')
    if (len(schemas) != 1 or not lastmod(schemas[0], datetime.now(ZoneInfo('Asia/Shanghai')))
            or schemas[0] != collection(pages, cards, schemas[0]['dateModified'])):
        raise ValueError('News collection must match the visible canonical article cards')
    latest=[urljoin(SITE+'/',a['href']) for tag,a in tags if tag=='a' and 'btn--primary' in a.get('class','').split()]
    if articles[0] not in latest:raise ValueError('Latest article button is stale')
    langs={a.get('data-lang') for _,a in tags}
    if not {'en','zh'}<=langs:raise ValueError('Bilingual controls missing')
    print(f'PASS: {len(articles)} latest canonical news cards, synchronized collection and language controls')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--site-root',type=Path,default=ROOT);parser.add_argument('--recent-count',type=int,default=4)
    parser.add_argument('--sync', metavar='YYYY-MM-DD', help='Record a substantive news page update and rebuild its schema')
    args = parser.parse_args()
    source = render_collection(args.site_root, args.sync) if args.sync else None
    validate(args.site_root, args.recent_count, source)
    if source is not None:
        (args.site_root / 'daily.html').write_text(source, encoding='utf-8')
