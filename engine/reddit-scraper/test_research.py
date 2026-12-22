"""Offline regressions; the fake provider fails on hidden comment reads."""
import asyncio
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import research as N

NOW = 1_800_000_000


class Post:
    def __init__(self, sid='abc', title='Breece Hall limited at practice', age=60,
                 url='https://example.com/report', body='', **extra):
        self.__dict__.update(id=sid, title=title, created_utc=NOW-age, url=url,
                             selftext=body, subreddit='fantasyfootball', score=0,
                             num_comments=0, permalink=f'/comments/{sid}/', **extra)

    @property
    def comments(self):
        raise AssertionError('Discovery must not hydrate comments')


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = NOW
        self.cache = N.ResearchCache(Path(self.temp.name) / 'cache.sqlite3', lambda: self.now)
        self.sub = SimpleNamespace(search=Mock(return_value=[Post()]), new=Mock(return_value=[Post()]))
        self.client = SimpleNamespace(subreddit=Mock(return_value=self.sub))
        self.factory = Mock(return_value=self.client)

    def discover(self, **kwargs):
        return N.discover(self.cache, self.factory, ['nfl', 'fantasyfootball'], 'Breece Hall', **kwargs)

    def test_retained_thread_reads_offline_without_becoming_current(self):
        key = [N.DETAIL_KEY, 'abc', False]
        self.cache.get_or_fetch(key, 'detail', N.DETAIL_TTL,
                                lambda: {'thread': {'id': 'abc'}, 'comments': []})
        self.now += N.DETAIL_TTL + 1
        result = N.read_thread(self.cache, self.factory, 'abc', 0, cache_only=True)
        self.assertTrue(result['retrieval']['stale'])
        self.assertEqual(result['retrieval']['retrieval_operations'], 0)
        self.factory.assert_not_called()
        with self.assertRaises(N.RetrievalStopped):
            N.read_thread(self.cache, self.factory, 'missing', 0, cache_only=True)
        self.factory.assert_not_called()

    def test_refresh_obeys_budget_and_negative_cache(self):
        fetch = Mock(return_value={'thread': {'id': 'abc'}, 'comments': []})
        key = [N.DETAIL_KEY, 'abc', False]
        self.cache.get_or_fetch(key, 'detail', 300, fetch)
        self.cache.get_or_fetch(key, 'detail', 300, fetch, refresh=True)
        self.assertEqual(fetch.call_count, 2)
        for i in range(N.MAX_DETAILS_PER_HOUR - 2):
            self.cache.get_or_fetch(i, 'detail', 300, lambda: {})
        with self.assertRaisesRegex(N.RetrievalStopped, 'budget'):
            self.cache.get_or_fetch(key, 'detail', 300, fetch, refresh=True)
        self.assertTrue(self.cache.get_or_fetch(key, 'detail', 300, fetch)[1]['cache_hit'])
        fail = Mock(side_effect=OSError('private credential'))
        for _ in range(2):
            with self.assertRaises(N.RetrievalStopped):
                self.cache.get_or_fetch('bad', 'discovery', 300, fail, refresh=True)
        fail.assert_called_once()

    def test_retention_limit_removes_old_snapshots(self):
        key = [N.DETAIL_KEY, 'abc', False]
        self.cache.get_or_fetch(key, 'detail', 300, lambda: {})
        self.now += N.RETENTION + 1
        with self.assertRaises(N.RetrievalStopped):
            self.cache.get_or_fetch(key, 'detail', 300, Mock(), cache_only=True)

    def test_failed_refresh_retains_prior_snapshot_for_offline_review(self):
        key = [N.DETAIL_KEY, 'abc', False]
        self.cache.get_or_fetch(key, 'detail', 300,
                                lambda: {'thread': {'id': 'abc'}, 'comments': []})
        self.now += 301
        with self.assertRaises(N.RetrievalStopped):
            self.cache.get_or_fetch(key, 'detail', 300, Mock(side_effect=OSError()), refresh=True)
        result = N.read_thread(self.cache, self.factory, 'abc', 0, cache_only=True)
        self.assertEqual(result['thread']['id'], 'abc')
        self.assertTrue(result['retrieval']['stale'])
        self.factory.assert_not_called()

    def test_local_thread_search_excludes_discovery_and_expired_retention(self):
        detail = {'thread': {'id': 'abc', 'title': 'Breece Hall update', 'posted_at': 'original'},
                  'comments': [{'body': 'Practice report'}]}
        self.cache.get_or_fetch([N.DETAIL_KEY, 'abc', True], 'detail', 300, lambda: detail)
        self.cache.get_or_fetch(['discovery-v1'], 'discovery', 300, lambda: detail)
        self.now += 301
        result = self.cache.saved_threads('breece hall')
        self.assertEqual(len(result['threads']), 1)
        self.assertTrue(result['threads'][0]['stale'])
        self.assertEqual(result['threads'][0]['posted_at'], 'original')
        self.assertEqual(result['retrieval_operations'], 0)
        self.assertEqual(self.cache.saved_threads('not here')['threads'], [])
        self.now += N.RETENTION
        self.assertEqual(self.cache.saved_threads()['threads'], [])
        self.factory.assert_not_called()

    def test_discovery_metadata_only_and_cache_across_instances(self):
        first = self.discover()
        self.cache = N.ResearchCache(self.cache.path, lambda: self.now)
        second = self.discover()
        self.assertEqual(first['retrieval']['retrieval_operations'], 1)
        self.assertEqual(second['retrieval']['retrieval_operations'], 0)
        self.assertTrue(second['retrieval']['cache_hit'])
        self.factory.assert_called_once()
        self.assertEqual(self.sub.search.call_args.kwargs['limit'], 100)
        self.assertEqual(first['posts'][0]['score'], 0)

    def test_empty_results_cached(self):
        self.sub.search.return_value = []
        self.assertEqual(self.discover()['posts'], [])
        self.assertTrue(self.discover()['retrieval']['cache_hit'])
        self.factory.assert_called_once()

    def test_expiration_and_filter_at_read_time(self):
        self.sub.search.return_value = [Post(age=3 * 86400 - 10)]
        self.assertEqual(len(self.discover()['posts']), 1)
        self.now += 20
        self.assertEqual(self.discover()['posts'], [])
        self.factory.assert_called_once()
        self.now += N.DISCOVERY_TTL
        self.discover()
        self.assertEqual(self.factory.call_count, 2)

    def test_invalid_arguments_never_fetch(self):
        for kwargs in ({'days': 0}, {'days': 32}, {'sort': 'bad'}, {'query': ''}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                N.discover(self.cache, self.factory, ['nfl'], **kwargs)
        with self.assertRaises(ValueError):
            N.discover(self.cache, self.factory, [f'room{i}' for i in range(9)], 'Hall')
        self.factory.assert_not_called()

    def test_failure_is_not_empty_news_or_retried(self):
        self.sub.search.side_effect = RuntimeError('private credential value')
        for _ in range(2):
            with self.assertRaises(N.RetrievalStopped) as cm:
                self.discover()
            self.assertNotIn('private credential', str(cm.exception))
            self.assertIn('incomplete', str(cm.exception))
        self.factory.assert_called_once()

    def test_concurrent_cache_miss_reserved(self):
        def fetch():
            other = N.ResearchCache(self.cache.path, lambda: self.now)
            with self.assertRaisesRegex(N.RetrievalStopped, 'already running'):
                other.get_or_fetch('same', 'discovery', 60, Mock(side_effect=AssertionError))
            return {'posts': []}
        self.cache.get_or_fetch('same', 'discovery', 60, fetch)
        self.assertTrue(self.cache.get_or_fetch('same', 'discovery', 60, Mock())[1]['cache_hit'])

    def test_rolling_budget_allows_cached_reads(self):
        for i in range(N.MAX_FETCHES_PER_HOUR):
            self.cache.get_or_fetch(i, 'discovery', 4000, lambda: {})
        with self.assertRaisesRegex(N.RetrievalStopped, 'budget'):
            self.cache.get_or_fetch('extra', 'discovery', 60, Mock(side_effect=AssertionError))
        self.assertTrue(self.cache.get_or_fetch(0, 'discovery', 4000, Mock())[1]['cache_hit'])
        self.now += 3601
        self.assertEqual(self.cache.get_or_fetch('extra', 'discovery', 60, lambda: {})[1]['retrieval_operations'], 1)

    def test_separate_detail_budget(self):
        for i in range(N.MAX_DETAILS_PER_HOUR):
            self.cache.get_or_fetch(i, 'detail', 60, lambda: {})
        with self.assertRaises(N.RetrievalStopped):
            self.cache.get_or_fetch('extra', 'detail', 60, Mock(side_effect=AssertionError))
        self.cache.get_or_fetch('discovery', 'discovery', 60, lambda: {})

    def test_new_listing_combined_bounded_sample(self):
        self.sub.new.return_value = [Post(sid=str(i)) for i in range(100)]
        result = self.discover(mode='new')
        self.sub.new.assert_called_once_with(limit=100)
        self.assertEqual(self.client.subreddit.call_args.args[0], 'fantasyfootball+nfl')
        self.assertTrue(result['scan_limit_reached'])

    def test_selected_detail_reads_whole_tree_chronologically_without_scores(self):
        class Forest(list):
            def replace_more(self, limit):
                if limit != 0:
                    raise AssertionError('Expensive comment expansion')

            def list(self):
                return [c for top in self for c in [top, *getattr(top, 'replies', [])]]
        post = SimpleNamespace(**vars(Post()))
        reply = SimpleNamespace(id='c3', parent_id='t1_c1', body='Reply under the first', score=0,
                                created_utc=NOW - 5, permalink='/comments/abc/c3/')
        post.comments = Forest([
            SimpleNamespace(id='c2', parent_id='t3_abc', body='Later, upvoted', score=900,
                            created_utc=NOW, permalink='/comments/abc/c2/'),
            SimpleNamespace(id='c1', parent_id='t3_abc', body='Earlier, ignored', score=1,
                            created_utc=NOW - 10, permalink='/comments/abc/c1/', replies=[reply])])
        self.client.submission = Mock(return_value=post)
        a = N.read_thread(self.cache, self.factory, 'abc', 5)
        b = N.read_thread(self.cache, self.factory, 'abc', 10)
        self.assertEqual(post.comment_limit, N.COMMENT_LIMIT)
        self.assertEqual(post.comment_sort, 'old')
        # Every comment in the tree, replies included, oldest first, no scores.
        self.assertEqual([c['id'] for c in a['comments']], ['c1', 'c3', 'c2'])
        self.assertTrue(all('score' not in c for c in a['comments']))
        self.assertEqual(a['comments'][0]['parent_id'], 't3_abc')
        self.assertTrue(b['retrieval']['cache_hit'])
        self.client.submission.assert_called_once()

    def test_zero_comment_detail_and_invalid_id(self):
        self.client.submission = Mock(return_value=Post())
        self.assertEqual(N.read_thread(self.cache, self.factory, 'abc', 0)['comments'], [])
        with self.assertRaises(ValueError):
            N.read_thread(self.cache, self.factory, 'https://example.com', 5)

    def test_pasted_permalink_reuses_the_id_cache_without_fetching_the_url(self):
        self.client.submission = Mock(return_value=Post())
        N.read_thread(self.cache, self.factory, 'abc', 0)
        for link in ['https://www.reddit.com/r/nfl/comments/abc/title/?utm_source=x', 'https://redd.it/abc']:
            self.assertTrue(N.read_thread(self.cache, self.factory, link, 0)['retrieval']['cache_hit'])
        self.client.submission.assert_called_once_with(id='abc')
        for link in ['https://reddit.com.evil.test/comments/abc/', 'https://user@reddit.com/comments/abc/',
                     'https://www.reddit.com/r/nfl/s/opaque', 'file:///comments/abc']:
            with self.assertRaises(ValueError):
                N.submission_id(link)

    def test_shortlist_relevance_duplicates_player_coverage(self):
        players = ['Breece Hall', "De'Von Achane"]
        posts = [Post('aaa'), Post('bbb', age=120, url='https://example.com/report?utm_source=reddit'),
                 Post('ccc', 'Breece Hall hype train'), Post('ddd', 'Josh Allen injury report'),
                 # Titled after the player, so eligible on the title signal alone,
                 # but outranked by the posts carrying injury/usage language.
                 Post('eee', 'Breece Hall is my favorite player', url='https://example.com/fav'),
                 Post('fff', 'Breece Hall game thread', body='injury'),
                 Post('ggg', "De'Von Achane gets 70 percent of snaps", url='https://example.com/snaps')]
        result = N.shortlist([N.post_record(p) for p in posts], players,
                             lambda text: {p for p in players if p in text}, limit=2)
        self.assertEqual({p['id'] for p in result['threads']}, {'aaa', 'ggg'})
        self.assertEqual(result['players_without_selected_evidence'], [])
        self.assertEqual(result['filtered']['duplicate_story'], 1)
        self.assertEqual(result['filtered']['generic_or_noise'], 2)
        self.assertEqual(result['filtered']['unrelated_player'], 1)
        self.assertTrue(all(p['evidence_status'] == 'unverified_report' for p in result['threads']))

    def test_focus_and_missing_coverage(self):
        result = N.shortlist([N.post_record(Post(title='Breece Hall gets all the snaps'))],
                             ['Breece Hall'], lambda _: {'Breece Hall'}, focus='injury')
        self.assertEqual(result['threads'], [])
        self.assertEqual(result['players_without_selected_evidence'], ['Breece Hall'])

    def test_story_urls_preserve_article_ids(self):
        self.assertNotEqual(N.story_key(N.post_record(Post(url='https://example.com/article?id=1'))),
                            N.story_key(N.post_record(Post(url='https://example.com/article?id=2'))))

    def test_roundup_does_not_assign_another_players_injury(self):
        post = N.post_record(Post(title='Weekly data roundup', body=(
            'Josh Allen left with a hamstring injury.\n\n' + 'Introduction. ' * 100 +
            '\n\nBreece Hall played 80 percent of snaps.')))
        match = lambda text: {'Breece Hall'} if 'Breece Hall' in text else set()
        injury = N.shortlist([post], ['Breece Hall'], match, focus='injury')
        self.assertEqual(injury['threads'], [])
        usage = N.shortlist([post], ['Breece Hall'], match, focus='usage')
        self.assertEqual(usage['threads'][0]['signals'], ['usage'])
        self.assertIn('Breece Hall played', usage['threads'][0]['excerpt'])
        self.assertNotIn('Josh Allen', usage['threads'][0]['excerpt'])

    def test_latest_update_beats_old_rumor_and_personal_advice(self):
        posts = [Post('old', 'Breece Hall injury could change his usage role after signing',
                      age=3600, url='https://example.com/rumor'),
                 Post('new', 'Breece Hall cleared', age=30),
                 Post('ask', 'Should I drop Breece Hall after his injury?', age=10)]
        result = N.shortlist([N.post_record(p) for p in posts], ['Breece Hall'],
                             lambda _: {'Breece Hall'}, limit=1)
        self.assertEqual(result['threads'][0]['id'], 'new')
        self.assertEqual(result['filtered']['generic_or_noise'], 1)


    def test_usage_title_without_keyword_is_kept_and_drops_are_listed(self):
        # The Perine thread: titled after the player, "touch share" in the
        # title, no body, external source. focus=usage used to drop it silently.
        posts = [Post('ts', "Bengals will 'continually assess' touch share between Perine, Chase Brown",
                      url='https://example.com/touch-share'),
                 Post('hyp', 'Samaje Perine hype train', age=30),
                 Post('fav', 'Samaje Perine is my favourite player', age=20)]
        match = lambda text: {'Samaje Perine'} if 'Perine' in text else set()
        result = N.shortlist([N.post_record(p) for p in posts], ['Samaje Perine'], match, focus='usage')
        self.assertEqual([p['id'] for p in result['threads']], ['ts'])
        self.assertIn('usage', result['threads'][0]['signals'])
        listed = {d['id']: d['reason'] for d in result['filtered_titles']['Samaje Perine']}
        self.assertEqual(listed, {'hyp': 'generic_or_noise', 'fav': 'no_usage_signal'})
        # With the weekly focus a post titled after the player is evidence on its own.
        weekly = N.shortlist([N.post_record(posts[2])], ['Samaje Perine'], match)
        self.assertEqual(weekly['threads'][0]['signals'], ['title'])


class FetchThreadTests(unittest.TestCase):
    """Three real threads failed at once on 2026-12-22 with no reason given; a minute later they read fine."""

    def fetch(self, tmp, answers):
        import mcp_server as S
        comment = SimpleNamespace(id='c1', parent_id='t3_abc', score=1, body='one\u2028two', created_utc=NOW)

        def comments():
            got = answers.pop(0)
            if got:
                raise got
            return SimpleNamespace(replace_more=lambda limit: None, list=lambda: [comment])

        class Thread(Post):
            comments = property(lambda self: comments())
        client = SimpleNamespace(reddit=SimpleNamespace(submission=lambda id: Thread(id)))
        folder = Path(tmp)
        with patch.multiple(S, CORPUS=folder, POSTS=folder / 'p.jsonl', COMMENTS=folder / 'c.jsonl', _reddit=lambda: client), patch.object(S.time, 'sleep') as slept:
            try:
                return S.fetch_thread('abc'), slept.call_count, S._read_jsonl(folder / 'c.jsonl')
            except S.InputError as e:
                return str(e), slept.call_count, S._read_jsonl(folder / 'c.jsonl')

    def test_a_busy_moment_is_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            text, slept, saved = self.fetch(tmp, [OSError('busy'), None, None])
            self.assertIn('1 new comments', text)
            self.assertEqual((slept, [c['body'] for c in saved]), (1, ['one\u2028two']))

    def test_a_lasting_failure_says_why_and_saves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            text, slept, saved = self.fetch(tmp, [OSError('secret detail')] * 3)
            self.assertIn('after 3 tries (OSError)', text)
            self.assertNotIn('secret detail', text)
            self.assertEqual((slept, saved), (2, []))


class ToolIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mcp_server
        cls.server = mcp_server

    def test_tool_schema(self):
        tools = {t.name: t for t in asyncio.run(self.server.mcp.list_tools())}
        self.assertIn('research_brief', tools)
        self.assertIn('read_research_thread', tools)
        self.assertNotIn('_age_str', tools)
        for name in ('gem_candidates', 'log_gem', 'player_gems'):
            self.assertIn(name, tools)
        # Retired 2026-11-30: claim extraction, prose notes, leases, adjudication,
        # nickname mining. None may come back by accident.
        for name in ('distill_thread', 'submit_claims', 'player_claims', 'note_queue', 'write_note',
                     'next_threads', 'thread_shortlist', 'release_thread', 'claims_stats',
                     'next_batch', 'submit_verdicts', 'adjudication_stats',
                     'nickname_candidates', 'add_nickname'):
            self.assertNotIn(name, tools)
        self.assertNotIn('min_score', tools['game_thread_report'].input_schema['properties'])
        self.assertNotIn('prune', tools['thread_digest'].input_schema['properties'])
        self.assertIn('no gem found', self.server.mcp.instructions)
        for name in ['search_reddit', 'latest_threads']:
            self.assertEqual(tools[name].input_schema['properties']['comments_per_thread']['default'], 0)
        self.assertIn('injury', tools['research_brief'].input_schema['properties']['focus']['enum'])
        self.assertIsNotNone(tools['research_brief'].output_schema)

    def test_real_pool_names_and_safe_query(self):
        s = self.server
        data = {'posts': [N.post_record(Post(title="De'Von Achane limited in practice")),
                          N.post_record(Post('xyz', 'Braelon Allen limited in practice', url='https://example.com/2'))],
                'retrieval': {'cache_hit': False}, 'scanned': 2}
        with patch.object(s.NEWS, 'discover', return_value=data) as fetch:
            result = s.research_brief(["De'Von Achane", 'Josh Allen', 'Jordan Love'])
        self.assertEqual(len(result['threads']), 1)
        query = fetch.call_args.args[3]
        self.assertIn('"achane"', query)
        self.assertNotIn('"allen"', query)
        self.assertNotIn('"love"', query)

    def test_unknown_current_player(self):
        data = {'posts': [N.post_record(Post(title='Example Newcomer promoted to starter'))], 'retrieval': {}, 'scanned': 1}
        with patch.object(self.server.NEWS, 'discover', return_value=data):
            self.assertEqual(len(self.server.research_brief(['Example Newcomer'])['threads']), 1)

    def test_failure_returns_gap(self):
        with patch.object(self.server.NEWS, 'discover', side_effect=N.RetrievalStopped('budget')):
            result = self.server.research_brief(['Breece Hall'])
        self.assertEqual(result['status'], 'unavailable')
        self.assertEqual(result['players_without_selected_evidence'], ['Breece Hall'])

    def test_name_validation_before_discovery(self):
        with patch.object(self.server.NEWS, 'discover') as fetch:
            for names in ([], ['Hall'], ['Breece Hall OR title:injury']):
                with self.assertRaises(ValueError):
                    self.server.research_brief(names)
            fetch.assert_not_called()

    def test_protocol_call_returns_structured_content(self):
        with patch.object(self.server.NEWS, 'discover', side_effect=N.RetrievalStopped('budget')):
            result = asyncio.run(self.server.mcp.call_tool('research_brief', {'players': ['Breece Hall']}))
        self.assertEqual(result.structured_content['status'], 'unavailable')

    def test_search_terms_include_nicknames_and_unique_first_names(self):
        s = self.server
        data = {'posts': [], 'retrieval': {'cache_hit': False}, 'scanned': 0}
        with patch.object(s.NEWS, 'discover', return_value=data) as fetch:
            result = s.research_brief(['Jameson Williams', 'Bijan Robinson', 'Josh Allen'])
        query = fetch.call_args.args[3]
        for term in ('"jamo"', '"bijan"', '"Josh Allen"'):
            self.assertIn(term, query)
        for term in ('"williams"', '"allen"', '"jwilliams"', '"brobinson"'):
            self.assertNotIn(term, query)
        self.assertEqual(result['query_terms'], sorted(set(result['query_terms'])))
        self.assertIn('filtered_titles', result)

    def test_nickname_column_is_clean_and_collisions_are_caught(self):
        import copy
        R = self.server.R
        players = self.server.pool()[0]
        self.assertEqual(R.nickname_collisions(players), [])
        trial = [copy.copy(p) for p in players]
        hubbard = next(p for p in trial if p.player_name == 'Chuba Hubbard')
        # Todd Bowles is a registered coach: his surname may not be a nickname.
        self.assertIn('todd bowles', R.NON_PLAYER_NAMES)
        hubbard.player_nickname = 'Bowles|Allen|Bengals|Skat'
        found = {nick: why for nick, who, why in R.nickname_collisions(trial) if who == 'Chuba Hubbard'}
        self.assertEqual(found['Bowles'], 'surname of a registered non-player')
        self.assertTrue(found['Allen'].startswith('name of '))
        self.assertEqual(found['Bengals'], 'team word')
        self.assertEqual(found['Skat'], 'name of Cam Skattebo')

    def test_staff_surname_places_a_shared_surname(self):
        R = self.server.R
        players, aliases, keys, cap, defaults, firsts = self.server.pool()
        self.assertIn('pitcher', R.PEOPLE_CONTEXT.get('CIN', set()))
        # Zac Taylor is CIN staff, but "Taylor" is a player surname: never team evidence.
        self.assertNotIn('taylor', R.PEOPLE_CONTEXT.get('CIN', set()))
        def resolve(text):
            return [(m.player.player_name, m.tier) for m in R.scan(
                text, aliases, keys, cap_required=cap, defaults=defaults, first_names=firsts)
                if m.alias == 'brown']
        self.assertEqual(resolve('Pitcher said Brown keeps the lead role this week.'),
                         [('Chase Brown', 'context')])
        self.assertEqual([t for _, t in resolve('I think Brown keeps the lead role this week.')],
                         ['ambiguous'])

    def test_shared_nickname_has_no_default_and_is_settled_by_context(self):
        s = self.server
        R = s.R
        players, aliases, keys, cap, defaults, firsts = s.pool()
        self.assertEqual({p.player_name for p in aliases['jj']}, {'Justin Jefferson', 'J.J. McCarthy'})
        self.assertNotIn('jj', defaults)
        def tiers(text):
            return [(m.player.player_name, m.tier) for m in R.scan(
                text, aliases, keys, cap_required=cap, defaults=defaults, first_names=firsts)
                if m.alias == 'jj']
        self.assertEqual([t for _, t in tiers('Praying JJ learns the playbook this week')], ['ambiguous'])
        self.assertEqual(tiers('Our QB JJ learns the playbook this week'), [('J.J. McCarthy', 'context')])
        self.assertEqual(tiers('Start JJ at WR this week'), [('Justin Jefferson', 'context')])

    def test_default_only_resolution_is_labelled_not_context(self):
        s = self.server
        R = s.R
        players, aliases, keys, cap, defaults, firsts = s.pool()
        self.assertEqual(defaults.get('allen'), 'Josh Allen')
        [m] = [m for m in R.scan('Allen is a lock this week.', aliases, keys, cap_required=cap,
                                 defaults=defaults, first_names=firsts) if m.alias == 'allen']
        self.assertEqual((m.player.player_name, m.tier), ('Josh Allen', 'default'))
        self.assertNotIn('Josh Allen', s._names_in('Allen is a lock this week.'))

    def test_staff_context_needs_a_capital(self):
        s = self.server
        R = s.R
        players, aliases, keys, cap, defaults, firsts = s.pool()
        def brown(text):
            return [(m.player.player_name, m.tier) for m in R.scan(
                text, aliases, keys, cap_required=cap, defaults=defaults, first_names=firsts)
                if m.alias == 'brown']
        self.assertEqual(brown('Coach Pitcher trusts Brown in the red zone.'), [('Chase Brown', 'context')])
        self.assertEqual([t for _, t in brown('What a pitcher; anyway Brown in the red zone.')], ['ambiguous'])

    def test_search_aliases_skip_team_words_and_dictionary_nicknames(self):
        s = self.server
        _, aliases, _, cap, _, _ = s.pool()
        self.assertNotIn('dallas', s._search_aliases('Dallas Goedert', aliases, cap))
        self.assertIn('goedert', s._search_aliases('Dallas Goedert', aliases, cap))
        self.assertNotIn('hock', s._search_aliases('T.J. Hockenson', aliases, cap))
        self.assertIn('hockenson', s._search_aliases('T.J. Hockenson', aliases, cap))
        self.assertIn('perine', s._search_aliases('Samaje Perine', aliases, cap))

    def test_ambiguous_surname_posts_are_listed_not_dropped(self):
        s = self.server
        data = {'posts': [N.post_record(Post('amb', 'Brown struggles against the Ravens secondary', url='https://example.com/b')),
                          N.post_record(Post('sure', 'Chase Brown gets 62% of the carries', url='https://example.com/c'))],
                'retrieval': {'cache_hit': False}, 'scanned': 2}
        with patch.object(s.NEWS, 'discover', return_value=data):
            result = s.research_brief(['Chase Brown'], focus='usage')
        self.assertEqual([t['id'] for t in result['threads']], ['sure'])
        [lead] = result['ambiguous_titles']['Chase Brown']
        self.assertEqual((lead['id'], lead['token']), ('amb', 'Brown'))
        self.assertIn('Chase Brown', lead['candidates'])
        self.assertGreater(len(lead['candidates']), 1)
        self.assertIn('never attribute', result['next_step'])

    def test_window_full_triggers_bounded_per_player_followups(self):
        s = self.server
        first = {'posts': [N.post_record(Post('a', 'Jameson Williams scores twice', url='https://example.com/a'))],
                 'retrieval': {'cache_hit': False}, 'scanned': 100, 'scan_limit_reached': True}
        second = {'posts': [N.post_record(Post('b', 'Perine takes over the Bengals backfield', url='https://example.com/b'))],
                  'retrieval': {'cache_hit': False}, 'scanned': 3, 'scan_limit_reached': False}
        with patch.object(s.NEWS, 'discover', side_effect=[first, second, N.RetrievalStopped('budget')]) as fetch:
            result = s.research_brief(['Jameson Williams', 'Samaje Perine', 'Bijan Robinson'])
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(result['extra_queries'], 1)
        self.assertEqual({t['id'] for t in result['threads']}, {'a', 'b'})
        self.assertEqual(result['players_without_selected_evidence'], ['Bijan Robinson'])
        self.assertIn('stopped: budget', result['next_step'])
        # The follow-up query is the quiet player's own terms only.
        q = fetch.call_args_list[1].args[3]
        self.assertIn('"perine"', q)
        self.assertNotIn('Jameson', q)
        # No follow-up when the window did not fill.
        with patch.object(s.NEWS, 'discover', return_value=dict(first, scan_limit_reached=False)) as fetch:
            result = s.research_brief(['Jameson Williams', 'Samaje Perine'])
        self.assertEqual((fetch.call_count, result['extra_queries']), (1, 0))

    # Name rules (mcp_server._name_key / _search_forms): sources write the same
    # player differently ("Ollie Gordon II" on ESPN, "Ollie Gordon" in the
    # FantasyPros pool). On 2026-12-01 the brief searched only the literal
    # "Ollie Gordon II" and missed "Ollie Gordon is headed to the blue medical
    # tent"; 22 ESPN depth-chart names failed the same way.

    def test_espn_suffix_name_finds_the_pool_player_and_searches_without_it(self):
        s = self.server
        data = {'posts': [N.post_record(Post('og', 'Ollie Gordon walks to the medical tent',
                                             url='https://example.com/og'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(s.NEWS, 'discover', return_value=data) as fetch:
            result = s.research_brief(['Ollie Gordon II'], focus='injury')
        query = fetch.call_args.args[3]
        self.assertIn('"Ollie Gordon"', query)
        self.assertEqual(result['players'], ['Ollie Gordon'])
        self.assertEqual([t['id'] for t in result['threads']], ['og'])

    def test_every_written_form_of_every_pool_name_looks_up_the_same_player(self):
        s = self.server
        for p in s.pool()[0]:
            name = p.player_name
            if 'DST' in name:
                continue
            plain = s._drop_suffix(name)
            forms = {name, plain, name.lower(), plain.upper(),
                     re.sub(r"[.'’]", "", name), name.replace('-', ' '),
                     re.sub(r"[.'’\-]", "", plain)}
            for form in forms:
                self.assertEqual(s._canon_name(form), name, form)
            self.assertIn(plain, s._search_forms(name), name)

    def test_every_espn_depth_chart_name_looks_up_its_pool_player(self):
        s, R = self.server, self.server.R
        path = R.ROOT / R.DEPTH_TEMPLATE.format(season=R.current_season())
        if not path.exists():
            self.skipTest(f'{path} missing')
        by_key = {}
        for p in s.pool()[0]:
            by_key.setdefault(s._name_key(p.player_name), set()).add(p.player_name)
        shared = {k: v for k, v in by_key.items() if len(v) > 1}
        self.assertEqual(shared, {}, 'two pool players share a name key; lookups for them refuse')
        import csv
        with open(path, encoding='utf-8', newline='') as fh:
            espn = {' '.join(r['player_name'].split()) for r in csv.DictReader(fh) if r.get('player_name')}
        for n in espn:
            want = by_key.get(s._name_key(n))
            if want:
                self.assertEqual(s._canon_name(n), next(iter(want)), n)

    def test_name_rules_never_guess(self):
        s = self.server
        self.assertIsNone(s._canon_name('Marvin Harrison Sr.'))   # the father, not the receiver
        self.assertIsNone(s._canon_name('Hall'))
        self.assertEqual(s._canon_name('Marvin Harrison Jr.'), 'Marvin Harrison')

    def test_six_longest_names_fit_the_search_limit(self):
        s = self.server
        players, aliases, _, cap, _, _ = s.pool()
        cost = sorted((sum(len(t) + 6 for t in s._search_forms(p.player_name)
                           | s._search_aliases(p.player_name, aliases, cap)))
                      for p in players if 'DST' not in p.player_name)
        self.assertLess(sum(cost[-6:]), 800)

    def test_misspelled_title_still_matches_a_unique_surname(self):
        s = self.server
        data = {'posts': [N.post_record(Post('m', 'Cam Skatebo tweaks hamstring in OT', url='https://example.com/m'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(s.NEWS, 'discover', return_value=data):
            result = s.research_brief(['Cam Skattebo'], focus='injury')
        self.assertEqual([t['id'] for t in result['threads']], ['m'])

    def test_live_mentions_lists_shared_names_as_unsettled(self):
        s = self.server
        now = __import__('time').time()
        comments = [SimpleNamespace(created_utc=now - 60, link_id='t3_x1', link_title='WDIS', score=3,
                                    body='Brown is a lock this week'),
                    SimpleNamespace(created_utc=now - 30, link_id='t3_x2', link_title='WDIS', score=1,
                                    body='Chase Brown gets the Titans, start him')]
        sub = SimpleNamespace(comments=lambda limit: comments)
        fake = SimpleNamespace(reddit=SimpleNamespace(subreddit=lambda name: sub))
        with patch.object(s, '_reddit', return_value=fake):
            text = s.live_mentions('Chase Brown', hours=1)
        self.assertIn('Chase Brown  x1', text)
        self.assertIn('unsettled', text)
        self.assertIn("'Brown'", text)
        self.assertIn('NOT attributed', text)

    def test_latest_threads_labels_ambiguous_posts_for_a_player_filter(self):
        s = self.server
        data = {'posts': [N.post_record(Post('p1', 'Brown struggles against the Ravens secondary', age=10)),
                          N.post_record(Post('p2', 'Chase Brown gets 62% of the carries', age=20)),
                          N.post_record(Post('p3', 'Bijan Robinson is fine', age=30))],
                'retrieval': {'cache_hit': False, 'fetched_at': 'now', 'remaining_hourly_operations': 9},
                'scanned': 3, 'scan_limit': 100, 'sources': ['fantasyfootball'], 'coverage_note': ''}
        with patch.object(s.NEWS, 'discover', return_value=data), \
                patch.object(s.time, 'time', return_value=NOW):
            text = s.latest_threads(player='Chase Brown', hours=24)
        self.assertIn('[ambiguous:', text)
        self.assertIn('Chase Brown gets 62%', text)
        self.assertNotIn('Bijan', text)

    def _hermetic(self):
        """Point the server's corpus, research cache and gems log at a temp dir."""
        import shutil
        temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp)
        s = self.server
        patches =[patch.object(s, 'CORPUS', temp), patch.object(s, 'POSTS', temp / 'posts.jsonl'),
                   patch.object(s, 'COMMENTS', temp / 'comments.jsonl'),
                   # else a fixture replaces the real index and the next corpus call takes minutes
                   patch.object(s, 'INDEX_CACHE', temp / 'index_cache.json'),
                   patch.object(s.G, 'GEMS_DIR', temp / 'gems'),
                   patch.object(s.G, 'QUOTES_DIR', temp / 'quotes'), patch.object(s.G, 'LOCK_DIR', temp / 'locks')]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return temp

    def _corpus(self, temp, comments, title='Bengals backfield notes', sub='bengals', pid='tt1'):
        import json
        (temp / 'posts.jsonl').write_text(json.dumps({
            'id': pid, 'title': title, 'selftext': '', 'score': 5, 'num_comments': len(comments),
            'created_utc': NOW - 86400, 'permalink': f'/r/{sub}/comments/{pid}/x/'}) + '\n')
        (temp / 'comments.jsonl').write_text(''.join(json.dumps(
            {'id': cid, 'post_id': pid, 'parent_id': parent, 'score': score, 'body': body,
             'created_utc': NOW - 3600 + i}) + '\n' for i, (cid, parent, score, body) in enumerate(comments)))

    def test_research_brief_says_no_gem_found_without_candidates(self):
        self._hermetic()
        data = {'posts': [N.post_record(Post('a1', 'Chase Brown limited in practice', url='https://example.com/a'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(self.server.NEWS, 'discover', return_value=data):
            result = self.server.research_brief(['Chase Brown'])
        self.assertEqual(result['gems'], 'no gem found')
        self.assertEqual(result['gem_candidates'], [])
        self.assertEqual(result['logged_gems'], {})

    def test_research_brief_returns_gem_candidates_with_a_draft_check(self):
        self._hermetic()
        data = {'posts': [N.post_record(Post('g1', 'Chase Brown gets 62% of the carries in camp',
                                             url='https://example.com/g'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(self.server.NEWS, 'discover', return_value=data):
            result = self.server.research_brief(['Chase Brown'], focus='usage')
        [cand] = result['gem_candidates']
        self.assertTrue(cand['draft_check'].startswith('position_rush_share >= 0.62'))
        self.assertIn('Chase Brown', [p['name'] for p in cand['players']])
        self.assertNotIn('score', cand)
        self.assertIn('1 candidate(s)', result['gems'])
        self.assertNotIn('no gem found', result['gems'])
        self.assertIn('READING STEP', result['reading_brief'])

    def test_read_research_thread_returns_prefilter_survivors_not_top_votes(self):
        self._hermetic()
        detail = {'thread': {'id': 'abc', 'title': 'Bengals RB room', 'subreddit': 'bengals'},
                  'comments': [
                      {'id': 'c1', 'parent_id': 't3_abc', 'body': 'lol this sub is cooked, see you all next week',
                       'posted_at': '2026-09-01T00:00:00+00:00', 'permalink': 'https://www.reddit.com/c1'},
                      {'id': 'c2', 'parent_id': 't3_abc', 'permalink': 'https://www.reddit.com/c2',
                       'body': 'Beat writer says Chase Brown sits atop the depth chart and took the first-team reps.',
                       'posted_at': '2026-09-01T01:00:00+00:00'}],
                  'retrieval': {'stale': False, 'fetched_at': 'now'}}
        with patch.object(self.server.NEWS, 'read_thread', return_value=detail):
            result = self.server.read_research_thread('abc', max_comments=5)
        self.assertEqual([c['id'] for c in result['comments']], ['c2'])
        self.assertEqual((result['comments_read'], result['comments_passing_prefilter']), (2, 1))
        self.assertEqual(result['gem_candidates'][0]['comment_id'], 'c2')
        self.assertIsNotNone(result['gem_candidates'][0]['draft_check'])
        detail['comments'] = detail['comments'][:1]
        with patch.object(self.server.NEWS, 'read_thread', return_value=detail):
            self.assertEqual(self.server.read_research_thread('abc')['gems'], 'no gem found')

    def test_gem_candidates_read_comments_of_any_score(self):
        temp = self._hermetic()
        self._corpus(temp, [
            ('kk1', 't3_tt1', -4, 'Chase Brown should handle 55-65% of the touches, the beat writer says, no committee.'),
            ('kk2', 't3_tt1', 950, 'Who dey!!! Best fans in the league, see you Sunday everyone.'),
            ('kk3', 't1_kk1', 0, 'Agreed, he looked like the lead back in every camp practice I watched.')])
        out = self.server.gem_candidates(thread_id='tt1')
        self.assertEqual(out['status'], 'candidates')
        self.assertEqual([c['comment_id'] for c in out['candidates']], ['kk1', 'kk3'])
        self.assertTrue(all('score' not in c for c in out['candidates']))
        self.assertIn('55-65%', out['candidates'][1]['replying_to'])
        by_player = self.server.gem_candidates(player='Chase Brown')
        self.assertEqual([c['comment_id'] for c in by_player['candidates']], ['kk1'])
        self._corpus(temp, [('kk9', 't3_tt1', 2, 'Who dey!!! Best fans in the league, see you Sunday everyone.')])
        self.assertEqual(self.server.gem_candidates(thread_id='tt1')['status'], 'no gem found')
        with self.assertRaises(ValueError):
            self.server.gem_candidates()

    def test_log_gem_validates_appends_and_player_gems_reads_back(self):
        temp = self._hermetic()
        s = self.server
        good = dict(player='Chase Brown', claim='Chase Brown gets at least 60% of the Bengals running-back touches in weeks 1-4.',
                    mechanism='The beat writer has him atop the depth chart with first-team reps.',
                    quote='Chase Brown should handle 55-65% of the touches, the beat writer says',
                    permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', source_type='commenter',
                    against='market', check='position_touch_share>=0.60 wk1-4', source_date='2026-08-30', season=2026)
        bad = s.log_gem(**{**good, 'check': 'snap_share>=70 wk1-4'})
        self.assertEqual(bad['status'], 'rejected')
        self.assertTrue(any('0-1 share' in p for p in bad['problems']))
        named = s.log_gem(**{**good, 'quote': 'as u/someone said, Chase Brown gets the work'})
        self.assertEqual(named['status'], 'rejected')
        two = s.log_gem(**{**good, 'claim': 'Brown gets the work. He scores a lot.'})
        self.assertTrue(any('one sentence' in p for p in two['problems']))
        ok = s.log_gem(**good)
        self.assertEqual(ok['status'], 'logged')
        self.assertEqual(ok['gem']['status'], 'open')
        self.assertEqual(ok['gem']['comment_id'], 'kk1')
        self.assertEqual(s.log_gem(**good)['status'], 'rejected')          # duplicate id
        rows = (temp / 'gems' / 'gems_2026.jsonl').read_text().splitlines()
        self.assertEqual(len(rows), 1)
        self.assertNotIn('author', rows[0])
        back = s.player_gems('Chase Brown')
        self.assertEqual(back['gems'][0]['check'], 'position_touch_share >= 0.6 wk1-4')
        self.assertEqual(s.player_gems('Bijan Robinson')['summary'], 'no gem found for Bijan Robinson in the gems log.')

    def test_log_gem_in_a_season_without_prices_is_rejected_unless_roster_pct(self):
        self._hermetic()
        s = self.server
        gem = dict(player='Chase Brown', claim='Chase Brown leads Cincinnati running backs in carries in weeks 1-4.',
                   mechanism='Atop the depth chart.', quote='Chase Brown sits atop the depth chart',
                   permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', source_type='commenter',
                   against='market', check='room_rank_rush_att<=1 wk1-4', source_date='2026-11-01', season=2027)
        empty = self._hermetic()
        (empty / 'scraper').mkdir()
        pool_2027 = {'pool_season': 2027, 'current_season': 2027, 'source': 'x', 'built_at': None,
                     'stale': False, 'message': ''}
        with patch.object(s.G, 'RANKS', empty / 'ranks'), patch.object(s.G, 'HERE', empty / 'scraper'), \
                patch.object(s.R, 'pool_status', return_value=pool_2027):
            bad = s.log_gem(**gem)
            self.assertEqual(bad['status'], 'rejected')
            self.assertIn('no 2027 price file', bad['problems'][0])
            ok = s.log_gem(**gem, roster_pct=41.0, roster_source='ESPN roster %')
        self.assertEqual(ok['status'], 'logged')
        self.assertEqual(ok['gem']['market_at_log']['roster_pct'], 41.0)
        self.assertRegex(ok['gem']['market_at_log']['source'], r'ESPN roster %, \d{4}-\d{2}-\d{2}')

    def test_research_brief_reads_search_titles_with_the_title_rule(self):
        self._hermetic()
        s = self.server
        # Not Title Case, so only the explicit title marking applies the rule:
        # "Boston college" is a place, not Denzel Boston.
        data = {'posts': [N.post_record(Post('bc1', 'Boston college product shines in camp, per the beat',
                                             url='https://example.com/bc'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(s.NEWS, 'discover', return_value=data):
            result = s.research_brief(['Denzel Boston'])
        self.assertEqual(result['threads'], [])
        self.assertEqual(result['players_without_selected_evidence'], ['Denzel Boston'])
        # A body paragraph is not a title: a bare surname there still counts.
        data = {'posts': [N.post_record(Post('cn1', 'Camp notes from the weekend', url='https://example.com/cn',
                                             body='London caught everything in camp today and took first-team snaps.'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(s.NEWS, 'discover', return_value=data):
            result = s.research_brief(['Drake London'])
        self.assertEqual([t['id'] for t in result['threads']], ['cn1'])

    def test_report_non_player_uses_the_resolvers_suffix_aware_conflict_check(self):
        s = self.server
        with patch.object(s.pathlib.Path, 'write_text', side_effect=AssertionError('must not write')):
            for name in ('Marvin Harrison Jr.', 'Marvin Harrison', 'marvin  harrison'):
                self.assertIn('not registering', s.report_non_player(name, 'retired'), name)
            # The father is a different person: the exact-suffix rule depends on
            # being able to register him (he already is, so nothing is written).
            sr = s.report_non_player('Marvin Harrison Sr.', 'retired')
            self.assertNotIn('not registering', sr)
            self.assertIn('already registered', sr)
            self.assertIn('full name', s.report_non_player('Harrison'))
        with patch.object(s.R, 'non_player_conflict', return_value='a test reason') as check:
            self.assertEqual(s.report_non_player('Someone Else'), 'not registering: a test reason.')
        check.assert_called_once_with('Someone Else')
        self.assertNotIn('first name stops resolving', s.report_non_player.__doc__)

    def test_mention_index_treats_alias_defaults_as_uncertain(self):
        temp = self._hermetic()
        s = self.server
        self._corpus(temp, [('aa1', 't3_tt1', 1, 'Allen is a lock this week.'),
                            ('aa2', 't3_tt1', 1, 'Josh Allen is a lock this week.')],
                     title='Quarterback chat', sub='fantasyfootball')
        with patch.object(s, 'INDEX_CACHE', temp / 'index.json'):
            index, _ = s._mention_index(rebuild=True)
        counts, _adp = index['tt1']
        self.assertEqual(counts.get('Josh Allen'), 1)       # the full name only, not the bare default

    def test_brief_says_no_gem_found_only_without_candidates_and_logged_gems(self):
        temp = self._hermetic()
        s = self.server
        data = {'posts': [N.post_record(Post('a1', 'Chase Brown limited in practice', url='https://example.com/a'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        gem = s.G.new_entry(season=2026, player='Chase Brown', team='CIN', position='RB', source_date='2026-08-30',
                            permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', source_type='commenter',
                            claim='Chase Brown leads Cincinnati backs in carries in weeks 1-4.', mechanism='Depth chart.',
                            quote='atop the depth chart', against='market',
                            market_at_log={'adp_rank': 30, 'source': 't'}, check='room_rank_rush_att<=1 wk1-4',
                            logged_at='2026-08-31T00:00:00+00:00')
        s.G.append(gem, s.G.gems_path(2026))
        with patch.object(s.NEWS, 'discover', return_value=data):
            result = s.research_brief(['Chase Brown'])
        self.assertEqual(result['gem_candidates'], [])
        self.assertNotEqual(result['gems'], 'no gem found')
        self.assertIn('1 logged gem', result['gems'])
        self.assertEqual(result['logged_gems']['Chase Brown'][0]['quote'], 'atop the depth chart')  # from the sidecar
        self.assertIsNone(s.G.load(s.G.gems_path(2026))[0]['quote'])                                   # not committed
        with patch.object(s.NEWS, 'discover', side_effect=N.RetrievalStopped('budget')):
            self.assertIn('1 logged gem', s.research_brief(['Chase Brown'])['gems'])

    def test_old_top_voted_cache_samples_never_feed_gem_candidates(self):
        temp = self._hermetic()
        s = self.server
        cache = N.ResearchCache(temp / 'research.sqlite3')
        role = 'Chase Brown sits atop the depth chart and took every first-team rep.'
        old = {'thread': {'id': 'old111', 'title': 'Bengals RB notes', 'subreddit': 'bengals'},
               'comments': [{'id': 'oc1', 'body': role, 'score': 900, 'posted_at': '2026-09-01T00:00:00+00:00'}]}
        new = {'thread': {'id': 'new111', 'title': 'Bengals RB notes', 'subreddit': 'bengals'},
               'comments': [{'id': 'nc1', 'body': role, 'posted_at': '2026-09-01T00:00:00+00:00'}]}
        cache.get_or_fetch(['detail-v1', 'old111', True], 'detail', 300, lambda: old)
        cache.get_or_fetch([N.DETAIL_KEY, 'new111', True], 'detail', 300, lambda: new)
        self.assertEqual([t['id'] for t, _ in s._cached_details()], ['new111'])
        self.assertEqual([t['id'] for t in cache.saved_threads('Chase Brown')['threads']], ['new111'])
        found = s.gem_candidates(player='Chase Brown')
        self.assertEqual({c['thread_id'] for c in found['candidates']}, {'new111'})

    def test_select_comments_orders_by_time_never_by_score(self):
        self._hermetic()
        body = 'Chase Brown sits atop the depth chart and took every first-team rep, {}.'
        detail = {'thread': {'id': 'abc', 'title': 'Bengals RB room', 'subreddit': 'bengals'},
                  'comments': [{'id': 'c3', 'body': body.format('late'), 'score': 999, 'posted_at': '2026-09-03T00:00:00+00:00'},
                               {'id': 'c1', 'body': body.format('early'), 'score': 1, 'posted_at': '2026-09-01T00:00:00+00:00'},
                               {'id': 'c2', 'body': body.format('middle'), 'score': 50, 'posted_at': '2026-09-02T00:00:00+00:00'}]}
        kept, n = self.server._select_comments(detail, 2)
        self.assertEqual(([c['id'] for c, _ in kept], n), (['c1', 'c2'], 3))

    def test_log_gem_needs_exactly_one_pool_player_and_strips_the_query(self):
        self._hermetic()
        s = self.server
        gem = dict(claim='He leads the backfield in carries in weeks 1-4.', mechanism='Depth chart.',
                   quote='atop the depth chart', source_type='commenter', against='market',
                   permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/?context=3',
                   check='room_rank_rush_att<=1 wk1-4', source_date='2026-08-30', season=2026)
        for name in ('Jammar Chaise', 'Brown'):
            out = s.log_gem(player=name, **gem)
            self.assertEqual(out['status'], 'rejected', name)
            self.assertIn('exactly one pool player', out['problems'][0])
        ok = s.log_gem(player='Chase Brown', **gem)
        self.assertEqual(ok['status'], 'logged')
        self.assertEqual(ok['gem']['permalink'], 'https://www.reddit.com/r/bengals/comments/tt1/_/kk1/')
        self.assertEqual(ok['gem']['team'], 'CIN')
        self.assertNotIn('team', s.log_gem.__code__.co_varnames[:s.log_gem.__code__.co_argcount])

    def test_a_stale_pool_is_named_at_the_top_of_pool_dependent_output(self):
        temp = self._hermetic()
        s = self.server
        self._corpus(temp, [('st1', 't3_tt1', 1, 'Chase Brown sits atop the depth chart and took every first-team rep.')])
        data = {'posts': [N.post_record(Post('a1', 'Chase Brown limited in practice', url='https://example.com/a'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        self.assertEqual(s.pool_warning(), '')                         # the 2026 pool in 2026
        self.assertFalse(s.roster_context(name_contains='Chase Brown').startswith('POOL WARNING'))
        with patch.object(s.R, 'current_season', return_value=2027):     # August 2027, pool not rebuilt
            warn = s.pool_warning()
            self.assertIn('from 2026, not 2027', warn)
            self.assertIn('build_pool.py --season 2027', warn)
            for text in (s.roster_context(name_contains='Chase Brown'), s.resolve_text('Chase Brown starts'),
                         s.player_threads('Chase Brown')):
                self.assertTrue(text.startswith('POOL WARNING'), text[:80])
            with patch.object(s.NEWS, 'discover', return_value=data):
                brief = s.research_brief(['Chase Brown'])
            self.assertEqual(next(iter(brief)), 'pool_warning')
            self.assertEqual(next(iter(s.gem_candidates(thread_id='tt1'))), 'pool_warning')
            gem = dict(player='Chase Brown', claim='Chase Brown leads Cincinnati backs in carries in weeks 1-4.',
                       mechanism='Depth chart.', quote='atop the depth chart', source_type='commenter',
                       against='market', check='room_rank_rush_att<=1 wk1-4', source_date='2026-11-01',
                       permalink='https://www.reddit.com/r/bengals/comments/tt1/_/st1/', season=2026)
            bad = s.log_gem(**gem)
            self.assertEqual(bad['status'], 'rejected')
            self.assertIn('build_pool.py --season 2027', bad['problems'][0])
            ok = s.log_gem(**gem, roster_pct=40.0, roster_source='ESPN roster %')
            self.assertEqual(ok['status'], 'logged')
        tools = {t.name: t for t in asyncio.run(s.mcp.list_tools())}
        self.assertIn('players', tools['research_brief'].input_schema['properties'])   # wrapper kept the schema

    def test_a_clock_only_season_mismatch_is_also_named(self):
        """Spring 2027: SOURCES.json and the pool still say 2026, the calendar
        says 2027. Not stale (nothing to rebuild from yet), but still warned."""
        from datetime import date
        self._hermetic()
        s = self.server
        real = s.R.pool_status
        with patch.object(s.R, 'pool_status', side_effect=lambda *a, **k: real(today=date(2027, 4, 10))):
            st = s.R.pool_status()
            self.assertFalse(st['stale'])
            self.assertTrue(st['warning'])
            warn = s.pool_warning()
            self.assertTrue(warn.startswith('POOL WARNING'), warn)
            self.assertIn('2027', warn)
            self.assertTrue(s.roster_context(name_contains='Chase Brown').startswith('POOL WARNING'))

    def test_gem_candidates_verdict_counts_logged_gems(self):
        temp = self._hermetic()
        s = self.server
        self._corpus(temp, [('vv1', 't3_tt1', 1, 'Who dey!!! Best fans in the league, see you Sunday everyone.')])
        self.assertEqual(s.gem_candidates(player='Chase Brown')['gems'], 'no gem found')
        self.assertEqual(s.player_gems('Chase Brown')['verdict'], 'no gem found')
        gem = s.G.new_entry(season=2026, player='Chase Brown', team='CIN', position='RB', source_date='2026-08-30',
                            permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', source_type='commenter',
                            claim='Chase Brown leads Cincinnati backs in carries in weeks 1-4.', mechanism='Depth chart.',
                            quote='atop the depth chart', against='market',
                            market_at_log={'adp_rank': 30, 'source': 't'}, check='room_rank_rush_att<=1 wk1-4',
                            logged_at='2026-08-31T00:00:00+00:00')
        s.G.append(gem, s.G.gems_path(2026))
        out = s.gem_candidates(player='Chase Brown')
        self.assertEqual((out['candidates'], len(out['logged_gems'])), ([], 1))
        self.assertNotIn('no gem found', out['gems'])
        self.assertNotIn('no gem found', out['brief'])
        self.assertEqual(out['status'], 'logged gems only')
        self.assertIn('1 logged gem', s.player_gems('Chase Brown')['verdict'])

    def test_no_tool_says_no_gem_found_while_listing_a_logged_gem(self):
        import json as _json
        temp = self._hermetic()
        s = self.server
        self._corpus(temp, [('rb1', 't3_tt1', 1, 'Chase Brown sits atop the depth chart and took every first-team rep.')])
        gem = s.G.new_entry(season=2026, player='Chase Brown', team='CIN', position='RB', source_date='2026-08-30',
                            permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', source_type='commenter',
                            claim='Chase Brown leads Cincinnati backs in carries in weeks 1-4.', mechanism='Depth chart.',
                            quote='atop the depth chart', against='market',
                            market_at_log={'adp_rank': 30, 'source': 't'}, check='room_rank_rush_att<=1 wk1-4',
                            logged_at='2026-08-31T00:00:00+00:00')
        s.G.append(gem, s.G.gems_path(2026))
        out = s.gem_candidates(player='Chase Brown')
        self.assertTrue(out['candidates'] and out['logged_gems'])
        self.assertNotIn('no gem found', _json.dumps(out))
        self.assertIn('no new gem found', out['brief'])
        self.assertIn('quote them', out['brief'])
        data = {'posts': [N.post_record(Post('g1', 'Chase Brown gets 62% of the carries in camp',
                                             url='https://example.com/g'))],
                'retrieval': {'cache_hit': False}, 'scanned': 1}
        with patch.object(s.NEWS, 'discover', return_value=data):
            brief = s.research_brief(['Chase Brown'], focus='usage')
        self.assertTrue(brief['gem_candidates'] and brief['logged_gems'])
        self.assertNotIn('no gem found', _json.dumps(brief))
        self.assertIn('no new gem found', brief['reading_brief'])
        self.assertNotIn('no gem found', _json.dumps(s.player_gems('Chase Brown')))
        # With nothing logged the plain instruction stays.
        self.assertIn('say exactly: no gem found', s.G.reading_brief(0))

    def test_log_gem_refuses_a_season_the_pool_was_not_built_for(self):
        temp = self._hermetic()
        s = self.server
        gem = dict(player='Chase Brown', claim='Chase Brown leads Cincinnati backs in carries in weeks 1-4.',
                   mechanism='Depth chart.', quote='atop the depth chart', source_type='commenter',
                   against='market', check='room_rank_rush_att<=1 wk1-4', source_date='2026-11-01',
                   permalink='https://www.reddit.com/r/bengals/comments/tt1/_/kk1/', roster_pct=40.0)
        # The clock says 2027; data/ranks/SOURCES.json and the pool still say 2026.
        with patch.object(s.G, 'current_season', return_value=2027):
            out = s.log_gem(**gem)
        self.assertEqual(out['status'], 'rejected')
        self.assertIn('this gem is for 2027 but the player pool', out['problems'][0])
        self.assertIn('build_pool.py --season 2027', out['problems'][0])
        self.assertFalse((temp / 'gems' / 'gems_2027.jsonl').exists())
        self.assertEqual(s.log_gem(**gem, season=2026)['status'], 'logged')

    def test_team_spellings_go_through_the_resolvers_alias_table(self):
        s = self.server
        for code, want in (('JAX', 'JAC'), ('LA', 'LAR'), ('WSH', 'WAS'), ('LVR', 'LV')):
            self.assertEqual(s.SRC.team_code(code), want, code)
        written = []
        with patch.object(s.pathlib.Path, 'write_text', side_effect=lambda *a, **k: written.append(a)):
            for code in ('JAX', 'LA', 'WSH', 'LVR'):
                out = s.report_non_player('Testy Coachman', 'coach', team=code)
                self.assertNotIn('unknown team code', out, code)
            self.assertIn('unknown team code', s.report_non_player('Testy Coachman', 'coach', team='ZZZ'))
        self.assertEqual(len(written), 4)
        self.assertIn('"team": "JAC"', written[0][0])
        s._pool = None

    def test_thread_digest_keeps_every_comment_and_marks_candidates(self):
        temp = self._hermetic()
        self._corpus(temp, [
            ('dd1', 't3_tt1', -2, 'Chase Brown sits atop the depth chart and took every first-team rep today.'),
            ('dd2', 't1_dd1', 0, 'ok')])
        text = self.server.thread_digest('tt1')
        self.assertIn('[dd1 · [candidate]]', text)
        self.assertIn('[dd2]', text)                # a score-0 leaf is still shown
        self.assertNotIn('pts]', text)

    def test_game_thread_report_orders_by_time_not_votes(self):
        temp = self._hermetic()
        self._corpus(temp, [
            ('mm1', 't3_tt1', 999, 'Chase Brown with another catch, what a game today'),
            ('mm2', 't3_tt1', 1, 'Chase Brown limping to the blue tent, not good')],
            title='OFFICIAL Game Thread', sub='fantasyfootball')
        text = self.server.game_thread_report('tt1', refresh=False)
        section = text.split('PLAYERS BY MENTIONS')[1]
        self.assertLess(section.index('limping'), section.index('another catch'))
        self.assertNotIn('999', text)

    def test_draft_window_follows_the_source_date(self):
        from datetime import datetime, timezone
        w = self.server._draft_window
        ts = lambda y, m, d: datetime(y, m, d, tzinfo=timezone.utc).timestamp()
        self.assertEqual(w(ts(2026, 8, 26)), [1, 7])                  # preseason
        self.assertEqual(w(ts(2026, 9, 22)), [3, 5])                  # kickoff 2026-09-10, week 2
        self.assertEqual(w(ts(2027, 1, 3)), [18, 18])                 # capped at week 18
        self.assertEqual(w(weeks="5-7"), [5, 7])
        with self.assertRaises(ValueError):
            w(weeks="7-5")

    def test_expand_pool_adds_only_missing_skill_players(self):
        import expand_pool as X
        pool = [{'Player': 'Marvin Harrison', 'Team': 'HOU', 'Bye': '14', 'POS': 'WR34', 'Average_ADP': '84.0',
                 'Depth': 'WR2', 'Depth_Rank': '2', 'Nickname': 'MHJ', 'espn_id': ''}]
        depth = [{'player_name': 'Marvin Harrison Jr.', 'team': 'HOU', 'pos_abb': 'WR', 'pos_rank': '1', 'espn_id': '1'},
                 {'player_name': 'Kendrick Bourne', 'team': 'HOU', 'pos_abb': 'WR', 'pos_rank': '3', 'espn_id': '2'},
                 {'player_name': '', 'team': 'NYG', 'pos_abb': 'TE', 'pos_rank': '3', 'espn_id': '3'},
                 {'player_name': 'Some Lineman', 'team': 'NYG', 'pos_abb': 'OT', 'pos_rank': '1', 'espn_id': '4'}]
        new, skipped = X.expand(pool, depth)
        self.assertEqual([r['Player'] for r in new], ['Kendrick Bourne'])
        self.assertEqual((new[0]['Average_ADP'], new[0]['Depth'], new[0]['Bye'], new[0]['espn_id']),
                         ('999', 'WR3', '14', '2'))
        self.assertEqual(dict(skipped), {'already in pool': 1, 'blank name': 1, 'position OT': 1})


if __name__ == '__main__':
    unittest.main()
