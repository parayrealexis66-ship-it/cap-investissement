import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from io import BytesIO
from PIL import Image
import rss_to_discord as rss
from editorial import classify
from briefing import select, publish_briefing, publish_close, execution_summary
from carousel import render

class BriefingTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,11,12,tzinfo=timezone.utc)
        self.feed={'name':'Source test','url':'https://example.org/rss'}
        self.state={'version':2,'feeds':{}}
        self.watch=[('Entreprise Exemple','Example Inc')]
    def item(self,title,key='a'):
        return {'title':title,'id':key,'link':'https://example.org/'+key,'source':'Source test','published':self.now-timedelta(hours=1)}
    def test_private_follow_and_removal_update_search_and_selection(self):
        from editorial import watchlist_from_env
        from urllib.parse import parse_qs, urlsplit
        feed = {'name': 'Recherche', 'url': 'https://news.google.com/rss/search?q=public&hl=fr'}
        item = self.item('Essai Média annonce ses résultats')
        for active in (True, False):
            extra = 'Essai Média|Exemple Inc' if active else ''
            with patch.dict('os.environ', {'WATCHLIST': 'Exemple Durable', 'WATCHLIST_EXTRA': extra}):
                queries = rss.tracked_searches(feed)
                terms = [parse_qs(urlsplit(query['url']).query)['q'][0] for query in queries]
                self.assertEqual('"Essai Média"' in terms, active)
                self.assertIn('"Exemple Durable"', terms)
                self.assertTrue(all(' OR ' not in term for term in terms))
                hits = select([(query, [item]) for query in queries], self.state, self.now, watchlist_from_env())
                self.assertEqual(bool(hits), active)
                self.assertEqual(set(self.state['feeds']), {feed['url']})
                if active:
                    self.assertEqual(hits[0]['feed_url'], feed['url'])

    def test_shared_feed_keeps_first_run_window_for_each_company(self):
        search = {**self.feed, 'state_key': self.feed['url']}
        old = dict(self.item('Example Inc annonce ses résultats'), published=self.now-timedelta(hours=30))
        self.assertEqual(select([(search, []), (search, [old])], self.state, self.now, self.watch), [])

    def test_overlap_leaves_space_for_other_companies(self):
        watch = [('Exemple Alpha',), ('Exemple Beta',), ('Exemple Gamma',)]
        items = [self.item('Exemple Alpha et Exemple Beta annoncent leurs résultats', 'a'),
                 self.item('Exemple Alpha annonce son acquisition', 'b'),
                 self.item('Exemple Gamma annonce ses résultats', 'c')]
        self.assertEqual([item['id'] for item in select([(self.feed, items)], self.state, self.now, watch)], ['a', 'c'])

    def test_company_is_selected_and_unrelated_items_are_rejected(self):
        self.assertEqual(classify(self.item('Example Inc annonce ses résultats'),self.watch)['kind'],'company')
        self.assertIsNone(classify(self.item('Les voitures électriques coûtent cher à assurer'),self.watch))
        self.assertIsNone(classify(self.item('Crise familiale dans une série télévisée'),self.watch))
        self.assertIsNone(classify(self.item('Les taux des assurances augmentent'),self.watch))
    def test_macro_risk_is_not_stated_as_confirmed_crash(self):
        self.assertEqual(classify(self.item('Une bulle sur les marchés ?'),[])['topic'],'RISQUE ÉVOQUÉ')
        self.assertEqual(classify(self.item('La BCE maintient ses taux directeurs'),[])['topic'],'TAUX · ANALYSE / ANTICIPATIONS')
    def test_tradingview_never_consumes_slot_or_blocks_replacement(self):
        bad=dict(self.item("Example Inc publie ses résultats","a"), source="TradingView",
                 link="https://news.google.com/rss/articles/a")
        good=self.item("Example Inc publie ses résultats","b")
        selected=select([(self.feed,[bad,good])],self.state,self.now,self.watch)
        self.assertEqual([x["id"] for x in selected],["b"])

    def test_company_priority_and_one_macro_per_brief(self):
        items=[self.item('Crise bancaire en vue','a'),self.item('La BCE baisse ses taux','b'),self.item('Example Inc publie ses résultats','c')]
        selected=select([(self.feed,items)],self.state,self.now,self.watch)
        self.assertEqual([x['id'] for x in selected],['c','b'])
    def test_no_update_of_delivered_queue_when_upload_fails(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(rss,'STATE_PATH',Path(tmp)/'state.json'),patch('briefing.watchlist_from_env',return_value=self.watch),patch('briefing.render',return_value=[]),patch.object(rss,'discord_post',side_effect=rss.PublishError('failed')):
            with self.assertRaises(rss.PublishError):publish_briefing([(self.feed,[self.item('Example Inc résultats')])],self.state,'endpoint',self.now)
            self.assertEqual(self.state['daily']['count'],0)
            self.assertNotIn('a',self.state['feeds'][self.feed['url']]['seen'])
    def test_pngs_and_daily_cap(self):
        item=self.item('Example Inc publie ses résultats');item['editorial']=classify(item,self.watch)
        cards=render([item],self.now)
        self.assertEqual(len(cards),1)
        for name,data,alt in cards:
            with Image.open(BytesIO(data)) as im:self.assertEqual(im.size,(1080,1080))
        self.state['daily']={'date':'2026-11-11','count':8}
        self.assertEqual(select([(self.feed,[item])],self.state,self.now,self.watch),[])
    def test_daily_company_limit_and_macro_reservation(self):
        watch = [('Example Inc',), ('Essai Média',), ('Fictif SA',)]
        items = [
            self.item('Example Inc publie ses résultats', 'a'),
            self.item('Example Inc annonce un partenariat', 'b'),
            self.item('Essai Média publie ses résultats', 'c'),
            self.item('Fictif SA annonce une acquisition', 'd'),
            self.item('Incendie sur un pétrolier dans le détroit', 'e'),
        ]
        with patch('briefing.watchlist_from_env', return_value=watch), patch('briefing.render', return_value=[]), patch.object(rss, 'save_state'), patch.object(rss, 'discord_post', return_value={'id': '123'}) as post:
            self.assertEqual(publish_briefing([(self.feed, items)], self.state, 'endpoint', self.now), 3)
            self.assertIn('pétrolier', post.call_args.args[1])
            self.assertEqual(publish_briefing([(self.feed, items)], self.state, 'endpoint', self.now), 1)
            self.assertIn('Fictif SA', post.call_args.args[1])
            self.assertNotIn('Example Inc', str(self.state['daily']))

    def test_company_mention_in_excerpt_is_not_company_news(self):
        item = dict(self.item('Un baromètre de popularité'), summary='Example Inc est mentionnée.')
        self.assertIsNone(classify(item, self.watch))
        self.assertIsNone(classify(self.item('Example Inc : revue de popularité'), self.watch))

    def test_secret_accepts_common_separators(self):
        from editorial import watchlist_from_env
        with patch.dict('os.environ', {'WATCHLIST': 'Exemple Alpha; Exemple Beta|EXB', 'WATCHLIST_EXTRA': 'Exemple Gamma, Exemple Delta'}):
            self.assertIn(('Exemple Beta', 'EXB'), watchlist_from_env())
            self.assertIn(('Exemple Delta',), watchlist_from_env())

    def test_searches_alternate_language_and_prioritize_close(self):
        base = 'https://news.google.com/rss/search?q=public'
        feeds = [
            {'url': base + '&hl=fr', 'language': 'fr'},
            {'url': base + '&hl=en-US', 'language': 'en'},
            {'url': base, 'language': 'fr', 'fixed_query': True, 'kind': 'close'},
        ]
        with patch('editorial.watchlist_from_env', return_value=[('Exemple SA',)]):
            noon = list(rss.search_plan(feeds, self.now))
            late = list(rss.search_plan(feeds, self.now.replace(hour=22, minute=45)))
        self.assertEqual([feed['language'] for feed in noon], ['fr'])
        self.assertEqual(late[0]['kind'], 'close')
        self.assertEqual(late[1]['language'], 'en')

    def test_thanksgiving_and_short_session(self):
        holiday = self.now.replace(day=26, hour=22)
        close = self.now.replace(day=27, hour=18)
        self.assertIsNone(rss.completed_us_close(holiday))
        self.assertIsNone(rss.completed_us_close(close - timedelta(seconds=1)))
        self.assertEqual(rss.completed_us_close(close), close)
        self.assertEqual(rss.completed_us_close(close - timedelta(days=2) + timedelta(hours=3)),
                         close - timedelta(days=2) + timedelta(hours=3))

    def test_close_requires_a_current_confirmed_session_report_and_posts_once(self):
        now = self.now.replace(hour=22)
        report = dict(self.item('Wall Street termine en hausse'), published=now-timedelta(minutes=20))
        preview = dict(report, title='Comment Wall Street va terminer en hausse demain')
        old = dict(report, published=report['published']-timedelta(days=1))
        close = dict(self.feed, kind='close')
        with patch.object(rss, 'save_state'), patch.object(rss, 'discord_post') as post:
            publish_close([(close, [preview, old])], self.state, 'endpoint', now)
            post.assert_not_called()
            publish_close([(close, [report])], self.state, 'endpoint', now)
            publish_close([(close, [report])], self.state, 'endpoint', now)
            post.assert_called_once()
            self.assertIn('11/11/2026', post.call_args.args[1])
            self.assertIn('https://example.org/a', post.call_args.args[1])

    def test_close_uses_other_publisher_instead_of_tradingview(self):
        now = self.now.replace(hour=22)
        other = dict(self.item("Wall Street termine en hausse","good"),
                     published=now-timedelta(minutes=20))
        tv = dict(other, source="TradingView", id="bad", link="https://news.google.com/rss/articles/bad",
                  published=now-timedelta(minutes=5))
        with patch.object(rss,"save_state"), patch.object(rss,"discord_post") as post:
            publish_close([(dict(self.feed,kind="close"),[tv,other])],self.state,"endpoint",now)
            post.assert_called_once()
            self.assertIn("https://example.org/good",post.call_args.args[1])
            self.assertNotIn("TradingView", post.call_args.args[1])

    def test_same_headline_across_sources_deduplicated(self):
        a=self.item('Example Inc annonce ses résultats','a');b=self.item(a['title'],'b')
        self.assertEqual(len(select([(self.feed,[a,b])],self.state,self.now,self.watch)),1)

    def test_summary_does_not_expose_private_watchlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary=Path(tmp)/'summary.md'
            with patch.dict('os.environ',{'GITHUB_STEP_SUMMARY':str(summary)}):
                execution_summary([(self.feed,[self.item('Example Inc')])],self.watch,self.state,'Publication confirmée.',1,2)
            text=summary.read_text()
            self.assertIn('Images confirmées pendant ce passage : 2',text)
            self.assertNotIn('Example Inc',text)
            self.assertNotIn('Entreprise Exemple',text)

    def test_daily_limit_is_distinguished_from_no_news(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary=Path(tmp)/'summary.md'
            with patch.dict('os.environ',{'GITHUB_STEP_SUMMARY':str(summary)}),patch.object(rss,'STATE_PATH',Path(tmp)/'state.json'),patch('briefing.watchlist_from_env',return_value=[]),patch.object(rss,'discord_post') as post:
                publish_briefing([(self.feed,[])],self.state,'endpoint',self.now)
                self.assertIn('Aucune nouvelle information ciblée éligible.',summary.read_text())
                self.state['daily']['count']=8
                publish_briefing([(self.feed,[])],self.state,'endpoint',self.now)
                self.assertIn('Plafond quotidien atteint.',summary.read_text())
                post.assert_not_called()

    def test_multipart_contains_image_and_disabled_mentions(self):
        import json
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return b'{"id":"123","channel_id":"456"}'
        class Opener:
            def open(self,request,timeout):
                self.request=request
                return Response()
        opener=Opener()
        with patch.object(rss.urllib.request,'build_opener',return_value=opener):
            result=rss.discord_post('https://discord.com/api/webhooks/123/example?wait=true','Briefing',files=[('01.png',b'PNG-CONTENT','Description')])
        self.assertEqual(result['id'],'123')
        self.assertIn(b'name="files[0]"; filename="01.png"',opener.request.data)
        self.assertIn(b'PNG-CONTENT',opener.request.data)
        self.assertIn(b'"allowed_mentions": {"parse": []}',opener.request.data)

    def test_only_official_host_gets_official_label(self):
        item=self.item('La BCE maintient ses taux directeurs')
        item['link']='https://www.ecb.europa.eu/press/example'
        self.assertEqual(classify(item,[])['topic'],'TAUX · SOURCE OFFICIELLE')
        item['link']='https://www.ecb.europa.eu.example.org/press/example'
        self.assertEqual(classify(item,[])['topic'],'TAUX · ANALYSE / ANTICIPATIONS')

    def test_compact_message_preserves_link_and_title(self):
        item=self.item('Example Inc publie ses résultats')
        with tempfile.TemporaryDirectory() as tmp,patch.object(rss,'STATE_PATH',Path(tmp)/'state.json'),patch('briefing.watchlist_from_env',return_value=self.watch),patch('briefing.render',return_value=[('a.png',b'PNG','alt')]),patch.object(rss,'discord_post',return_value={'id':'123','channel_id':'456'}) as post:
            self.assertEqual(publish_briefing([(self.feed,[item])],self.state,'endpoint',self.now),1)
            content=post.call_args.args[1]
            self.assertIn(item['title'],content)
            self.assertIn('[Lire la source](<https://example.org/a>)',content)
            self.assertNotIn('Ouvre les images',content)

class PortfolioTest(unittest.TestCase):
    def test_purchase_sale_and_no_private_fallback(self):
        import editorial
        def snapshot(positions):
            rows = ''.join(f'<tr><th scope="row"><i></i>{name}<small>Suivi</small></th><td>{weight} %</td></tr>' for name, weight in positions)
            return editorial.portfolio_groups('<section id="portefeuille-cap"><table class="capfolioTable"><th scope="col">Poids</th><tbody>'+rows+'</tbody></table></section>')
        first = snapshot([('Exemple Durable','100')])
        next_day = snapshot([('Exemple Durable','0,00'),('Autre Groupe','100')])
        item = {'title':'Exemple Durable publie ses résultats'}
        self.assertTrue(classify(item, first))
        self.assertIsNone(classify(item, next_day))
        self.assertTrue(classify({'title':'Autre Groupe annonce un contrat'}, next_day))
        self.assertTrue(classify({'title':'La BCE maintient ses taux'}, []))
        with patch.dict('os.environ',{'CAP_PORTFOLIO':'1','WATCHLIST':'Exemple Durable'}), patch('editorial.live_groups',return_value=[]):
            self.assertEqual(editorial.watchlist_from_env(),[])
