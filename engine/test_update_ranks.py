"""Regression coverage for stale main ranks, source gaps and bad feeds."""
import copy
from datetime import date
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import update_ranks as ranks


class RankRefreshTests(unittest.TestCase):
    def test_refresh_reorders_main_board_and_does_not_reuse_missing_values(self):
        previous = [
            dict(Rank='24', Player='Josh Jacobs', Team='GB', Bye='11', POS='RB', ESPN_Rank='68', Sleeper_Rank='22'),
            dict(Rank='55', Player='RJ Harvey', Team='DEN', Bye='10', POS='RB', ESPN_Rank='122', Sleeper_Rank='59'),
            dict(Rank='3', Player='Outside sample', Team='NYJ', Bye='13', POS='WR', ESPN_Rank='3', Sleeper_Rank='3'),
        ]
        fresh = [
            dict(name='A new player', position='WR', team='BUF', bye=7, adp=3.5),
            dict(name='Josh Jacobs', position='RB', team='GB', bye=11, adp=54.1),
            dict(name='Denver Defense', position='DEF', team='DEN', bye=10, adp=100),
            dict(name='RJ Harvey', position='RB', team='DEN', bye=10, adp=121.4),
        ]
        rows = ranks.build_board(previous, fresh, {'rj harvey': 123}, {}, 'adp_std')
        self.assertEqual([r['Player'] for r in rows], ['A new player', 'Josh Jacobs', 'RJ Harvey', 'Outside sample'])
        self.assertEqual([r['Rank'] for r in rows], ['1', '2', '4', ''])
        self.assertEqual(rows[1]['ADP'], '54.1')
        self.assertEqual(rows[2]['ESPN_Rank'], '123')
        self.assertEqual(rows[1]['ESPN_Rank'], '')
        self.assertEqual(rows[-1]['Sleeper_Rank'], '')
        self.assertEqual(previous[0]['Rank'], '24')

    def test_unranked_rows_take_todays_team_not_the_old_boards(self):
        """Draft day 2026: Najee Harris was outside FFC's standard sample, so
        his row kept the old board's LAC while the PPR feed had him NYG."""
        previous = [dict(Rank='', Player='Najee Harris', Team='LAC', Bye='7', POS='RB',
                         ESPN_Rank='', Sleeper_Rank='190'),
                    dict(Rank='', Player='Jaydon Blue', Team='DAL', Bye='10', POS='RB',
                         ESPN_Rank='', Sleeper_Rank='209'),
                    dict(Rank='', Player='Nobody Knows', Team='KC', Bye='5', POS='RB',
                         ESPN_Rank='', Sleeper_Rank='', Team_Asof='2026-08-01')]
        feeds = ranks.ffc_team_feeds({'ppr': [dict(name='Najee Harris', position='RB',
                                                   team='NYG', bye=8, adp=145.5)]})
        meta = {'jaydon blue': {'display': 'Jaydon Blue', 'team': 'PHI', 'pos': 'RB'}}
        rows = {r['Player']: r for r in ranks.build_board(
            previous, [], {}, {'najee harris': {'adp_std': 190, 'adp_std_value': 171.4}},
            'adp_std', feeds, meta, '2026-09-06')}
        najee = rows['Najee Harris']
        self.assertEqual((najee['Team'], najee['Bye'], najee['Team_Src'], najee['Team_Asof']),
                         ('NYG', '8', 'ffc_ppr', '2026-09-06'))
        self.assertEqual(najee['Sleeper_ADP'], '171.4')
        self.assertEqual(najee['Sleeper_Rank'], '190')
        blue = rows['Jaydon Blue']
        self.assertEqual((blue['Team'], blue['Bye'], blue['Team_Src']), ('PHI', '', 'sleeper'))
        stale = rows['Nobody Knows']
        self.assertEqual((stale['Team'], stale['Team_Src'], stale['Team_Asof']),
                         ('KC', 'previous', '2026-08-01'))

    def test_ranked_rows_record_ffc_as_team_source_and_flag_sleeper_disagreement(self):
        rows = ranks.build_board([], [dict(name='Josh Downs', position='WR', team='IND',
                                           bye=11, adp=120.0)], {}, {}, 'adp_std',
                                 fetched='2026-09-06')
        self.assertEqual((rows[0]['Team_Src'], rows[0]['Team_Asof']), ('ffc', '2026-09-06'))
        meta = {'josh downs': {'team': 'KC', 'pos': 'WR'}}
        self.assertEqual(ranks.team_disagreements(rows, meta),
                         [('Josh Downs', 'IND', 'ffc', 'KC')])
        # LA and LAR are one team, not a disagreement.
        rows[0]['Team'] = 'LAR'
        self.assertEqual(ranks.team_disagreements(rows, {'josh downs': {'team': 'LA', 'pos': 'WR'}}), [])

    def fixture(self):
        return {'status': 'Success', 'meta': {'type': 'Non-PPR', 'teams': 12,
                'start_date': '2026-08-29', 'end_date': '2026-09-05', 'total_drafts': 1606},
                'players': [dict(name=f'Player {i}', position='RB', adp=i + 1)
                            for i in range(110)]}

    def test_rejects_stale_wrong_format_partial_and_invalid_feeds(self):
        good = self.fixture()
        self.assertEqual(len(ranks.validate_ffc(good, 'standard', date(2026, 9, 6))), 110)
        mutations = [lambda d: d['meta'].update(end_date='2026-08-20'),
                     lambda d: d['meta'].update(type='PPR'),
                     lambda d: d['meta'].update(teams=10),
                     lambda d: d.update(players=d['players'][:5]),
                     lambda d: d['players'][0].update(adp=float('nan')),
                     lambda d: d['players'][1].update(name='Player 0')]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                bad = copy.deepcopy(good)
                mutate(bad)
                with self.assertRaises(ValueError):
                    ranks.validate_ffc(bad, 'standard', date(2026, 9, 6))

    def test_season_comes_from_today_not_a_hardcoded_year(self):
        """A 2027 draft: the 2027 FFC sample is valid, the fetch asks for
        2027, and SOURCES.json records 2027 (no network)."""
        self.assertEqual(ranks.current_season(date(2027, 8, 30)), 2027)
        nxt = self.fixture()
        nxt['meta'].update(start_date='2027-08-22', end_date='2027-08-29')
        self.assertEqual(len(ranks.validate_ffc(nxt, 'standard', date(2027, 8, 30))), 110)
        with self.assertRaises(ValueError):          # last season's sample is stale
            ranks.validate_ffc(self.fixture(), 'standard', date(2027, 8, 30))
        urls = []

        def fake_get(url, headers=None):
            urls.append(url)
            d = copy.deepcopy(nxt)
            fmt = url.split('/adp/')[1].split('?')[0]
            d['meta']['type'] = {'standard': 'Non-PPR', 'half-ppr': 'Half-PPR', 'ppr': 'PPR'}[fmt]
            return d
        with patch.object(ranks, 'get_json', fake_get), \
                patch.object(ranks, 'date') as fake_date:      # validate_ffc's "today"
            fake_date.today.return_value = date(2027, 8, 30)
            fake_date.fromisoformat = date.fromisoformat
            ranks.fetch_ffc(2027)
        self.assertTrue(urls and all('year=2027' in u for u in urls), urls)
        with tempfile.TemporaryDirectory() as tmp, patch.object(ranks, 'RANKS', Path(tmp)), \
                patch.object(ranks, 'current_season', return_value=2031):
            for fname in ranks.FORMATS:
                (Path(tmp) / fname).write_text('Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank\n')
            ranks.update_csvs({}, {}, {f: [] for f in ranks.FFC_FORMATS.values()}, {})
            import json
            self.assertEqual(json.loads((Path(tmp) / 'SOURCES.json').read_text())['season'], 2031)
        self.assertEqual(ranks.snapshot_path(2027).name, 'adp_2027.csv')

    def test_failed_primary_fetch_never_writes_boards(self):
        with patch.object(ranks, 'fetch_ffc', side_effect=ValueError('partial feed')), \
             patch.object(ranks, 'update_csvs') as write:
            with self.assertRaises(ValueError):
                ranks.main()
            write.assert_not_called()

    def test_each_format_uses_its_own_feed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ranks, 'RANKS', Path(tmp)):
            for fname in ranks.FORMATS:
                (Path(tmp) / fname).write_text('Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank\n24,Josh Jacobs,GB,11,RB,68,22\n')
            feeds = {fmt: [dict(name='Josh Jacobs', position='RB', team='GB', bye=11, adp=adp)]
                     for fmt, adp in [('standard', 54.1), ('half-ppr', 75), ('ppr', 77)]}
            ranks.update_csvs({}, {}, feeds, {})
            import csv
            actual = [next(csv.DictReader((Path(tmp) / f).read_text().splitlines()))['ADP']
                      for f in ranks.FORMATS]
            self.assertEqual(actual, ['54.1', '75', '77'])


if __name__ == '__main__':
    unittest.main()


class SeasonRolloverTests(unittest.TestCase):
    """The refresh workflow runs year-round. The board's season rolls over
    only once FFC has a fresh, complete sample for the new season; until
    then nothing is written and the run says which season it stayed on."""

    def ffc(self, start, end, players=110, status='Success', drafts=500):
        return lambda fmt: {'status': status, 'meta': {
            'type': {'standard': 'Non-PPR', 'half-ppr': 'Half-PPR', 'ppr': 'PPR'}[fmt], 'teams': 12,
            'start_date': start, 'end_date': end, 'total_drafts': drafts},
            'players': [dict(name=f'Player {i}', position='RB', team='DET', bye=6, adp=i + 1.0) for i in range(players)]}

    def run_main(self, today, answer, http_error=None):
        import io
        import json
        from contextlib import redirect_stdout
        urls = []

        def fake_get(url, headers=None):
            urls.append(url)
            if 'fantasyfootballcalculator' not in url:
                return ({'players': [{'player': {'fullName': 'Player 0', 'ownership': {'averageDraftPosition': 1.5}}}]}
                        if 'espn' in url else [])
            if http_error:
                import urllib.error
                raise urllib.error.HTTPError(url, http_error, 'x', {}, None)
            return answer(url.split('/adp/')[1].split('?')[0])
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, patch.object(ranks, 'RANKS', Path(tmp)), \
                patch.object(ranks, 'MARKET', Path(tmp)), patch.object(ranks, 'ROOT', Path(tmp).parent), \
                patch.object(ranks, 'get_json', fake_get), redirect_stdout(out):
            (Path(tmp) / 'SOURCES.json').write_text(json.dumps({'season': 2026, 'fetched_at': '2026-09-11T14:40:13+00:00'}))
            for fname in ranks.FORMATS:
                (Path(tmp) / fname).write_text('Rank,Player,Team,Bye,POS,ESPN_Rank,Sleeper_Rank\n')
            code = ranks.main(['--today', today])
            sources = json.loads((Path(tmp) / 'SOURCES.json').read_text())
            board = (Path(tmp) / 'std_with_depth.csv').read_text()
            snaps = sorted(p.name for p in Path(tmp).glob('adp_*.csv'))
        return code, sources, board, snaps, out.getvalue(), urls

    def test_february_2027_keeps_the_2026_board_and_says_so(self):
        # FFC's answer for 2027 in February: last season's sample, or an
        # error status, or a 404 — never fresh 2027 prices.
        for label, kw in [('old sample', dict(answer=self.ffc('2026-09-04', '2026-09-11'))),
                          ('error status', dict(answer=self.ffc('', '', status='Error'))),
                          ('thin sample', dict(answer=self.ffc('2027-02-01', '2027-02-10', players=20))),
                          ('404', dict(answer=None, http_error=404))]:
            with self.subTest(label):
                code, sources, board, snaps, out, urls = self.run_main('2027-02-15', **kw)
                self.assertEqual(code, 0)
                self.assertEqual(sources['season'], 2026, 'nothing written')
                self.assertNotIn('Player 0', board)
                self.assertEqual(snaps, [])
                self.assertIn('year=2027', urls[0])
                self.assertIn('NO FRESH PRICES', out)
                self.assertIn('the board stays on season 2026', out)

    def test_november_2026_stale_sample_writes_nothing_and_exits_0(self):
        code, sources, _, snaps, out, _ = self.run_main('2026-11-30', self.ffc('2026-09-04', '2026-09-11'))
        self.assertEqual((code, sources['season'], snaps), (0, 2026, []))
        self.assertIn('no fresh 2026 sample', out)

    def test_august_2027_fresh_sample_rolls_the_board_over_and_records_2027(self):
        code, sources, board, snaps, out, urls = self.run_main('2027-08-30', self.ffc('2027-08-22', '2027-08-29'))
        self.assertEqual(code, 0)
        self.assertEqual(sources['season'], 2027)
        self.assertIn('Player 0', board)
        self.assertEqual(snaps, ['adp_2027.csv'])
        self.assertIn('board season 2027 (rolled over from 2026)', out)
        self.assertTrue(all('2027' in u for u in urls if 'fantasyfootballcalculator' in u))

    def test_a_malformed_answer_is_still_an_error(self):
        bad = self.ffc('2027-08-22', '2027-08-29')
        wrong = lambda fmt: dict(bad(fmt), meta=dict(bad(fmt)['meta'], teams=10))
        with self.assertRaises(ValueError) as cm:
            self.run_main('2027-08-30', wrong)
        self.assertNotIsInstance(cm.exception, ranks.NotReady)
        with self.assertRaises(Exception):                      # a 404 for the board's own season is not "not ready"
            self.run_main('2026-08-30', None, http_error=404)
