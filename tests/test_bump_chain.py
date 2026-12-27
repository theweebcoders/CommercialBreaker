"""Bump chain solver — pure-function tests on hand-built graphs.

No database, no fixture tree. Rows are dicts shaped like multibumps_vN_data.
The corpus-scale feel guard lives in test_sara_automatic (CB_RUN_E2E=1).
"""
import unittest

from ToonamiTools import MultiLineup as M


def triple(now, nxt, later):
    return {'PLACEMENT_2': 'next', 'SHOW_NAME_1': now, 'SHOW_NAME_2': nxt, 'SHOW_NAME_3': later}


def double(show, frm):
    return {'PLACEMENT_2': 'next from', 'SHOW_NAME_1': show, 'SHOW_NAME_2': frm}


def edges(rows):
    return [(M.bump_src(r), M.bump_dst(r)) for r in rows]


def open_floor(rows):
    """Fewest chains using each bump once: per weakly connected piece, the
    sum of (exits - entrances) where positive, or 1 if the piece is balanced."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    out, inn = {}, {}
    for a, b in edges(rows):
        parent[find(a)] = find(b)
        out[a] = out.get(a, 0) + 1
        inn[b] = inn.get(b, 0) + 1
    surplus = {}
    for v in set(out) | set(inn):
        surplus[find(v)] = surplus.get(find(v), 0) + max(0, out.get(v, 0) - inn.get(v, 0))
    return sum(max(1, k) for k in surplus.values())


def chains(rows):
    """Split an ordered row list into its legal-edge chains."""
    out, pos = [], 0
    for length in M.walk_lengths(rows):
        out.append(rows[pos:pos + length])
        pos += length
    return out


def solve(rows, mode, allow_breaks=None):
    ml = M.Multilineup.__new__(M.Multilineup)
    ml.mode = mode
    ml.allow_breaks = allow_breaks
    return ml._solve(rows)


# A: cycle A->B->C->A, plus a second lobe A->D->A, plus a spur C->X (X is a dead end)
CORE = [triple('A', 'z', 'B'), triple('B', 'z', 'C'), double('A', 'C'), triple('A', 'z', 'D'), double('A', 'D')]
SPUR = [triple('C', 'z', 'X')]
# extra parallel copies so a walk must pass A more than once
PARALLEL = [triple('A', 'q', 'B'), triple('B', 'q', 'C'), double('A', 'C')]


class RowSemantics(unittest.TestCase):
    def test_src_dst(self):
        self.assertEqual(M.bump_src(triple('A', 'B', 'C')), 'A')
        self.assertEqual(M.bump_dst(triple('A', 'B', 'C')), 'C')
        self.assertEqual(M.bump_src(double('B', 'A')), 'A')
        self.assertEqual(M.bump_dst(double('B', 'A')), 'B')

    def test_legal_edge_and_walks(self):
        rows = [triple('A', 'B', 'C'), double('D', 'C'), triple('Q', 'R', 'S')]
        self.assertTrue(M.is_legal_edge(rows[0], rows[1]))
        self.assertFalse(M.is_legal_edge(rows[1], rows[2]))
        self.assertEqual(M.walk_lengths(rows), [2, 1])
        self.assertEqual(M.seams(rows), [2])

    def test_played_shows_defers_later_when_next_triple_starts_with_it(self):
        rows = [triple('A', 'B', 'C'), triple('C', 'D', 'E')]
        self.assertEqual(M.played_shows(rows), ['A', 'B', 'C', 'D', 'E'])
        rows = [triple('A', 'B', 'C'), double('D', 'C')]
        self.assertEqual(M.played_shows(rows), ['A', 'B', 'C', 'D'])


class OpenMode(unittest.TestCase):
    def test_chain_count_is_the_floor(self):
        rows = CORE + SPUR + PARALLEL
        ordered, excluded = solve(rows, M.MODE_OPEN)
        self.assertEqual(len(ordered), len(rows))
        self.assertEqual(len(M.walk_lengths(ordered)), open_floor(rows))
        self.assertEqual(excluded, [])

    def test_disconnected_pieces_take_the_cycle_first(self):
        # cycle A->B->C->A plus a disjoint X->Y: the 3-bump cycle must lead.
        rows = [triple('A', 'z', 'B'), triple('B', 'z', 'C'), double('A', 'C'), triple('X', 'z', 'Y')]
        ordered, _ = solve(rows, M.MODE_OPEN)
        self.assertEqual(M.walk_lengths(ordered), [3, 1])

    def test_every_row_used_exactly_once(self):
        rows = CORE + SPUR + PARALLEL
        ordered, _ = solve(rows, M.MODE_OPEN)
        self.assertEqual(sorted(map(id, ordered)), sorted(map(id, rows)))

    def test_orphans_are_woven_in_not_piled_at_the_end(self):
        # Three copies of the cycle A->B->C->A and three dead-end bumps A->X.
        # Each A->X costs one broken connection wherever it sits (three
        # chains is the floor); none of them may sit next to another.
        cycle = [triple('A', 'z', 'B'), triple('B', 'z', 'C'), double('A', 'C')]
        orphans = [triple('A', 'z', 'X')] * 3
        rows = cycle * 3 + orphans
        ordered, _ = solve(rows, M.MODE_OPEN)
        parts = chains(ordered)
        self.assertEqual(len(parts), open_floor(rows))
        self.assertEqual(len(parts), 3)
        for part in parts:
            self.assertGreater(len(part), 1, 'an orphan was emitted as a bare chain of one')
        self.assertEqual([M.bump_dst(p[-1]) for p in parts], ['X', 'X', 'X'])

    def test_malformed_rows_are_kept_at_the_end(self):
        junk = {'PLACEMENT_2': 'weird', 'SHOW_NAME_1': None, 'SHOW_NAME_2': None}
        rows = [triple('A', 'z', 'B'), junk, double('A', 'B')]
        ordered, _ = solve(rows, M.MODE_OPEN)
        self.assertEqual(len(ordered), 3)
        self.assertIs(ordered[-1], junk)

    def test_random_graphs_hit_the_floor(self):
        import random
        rng = random.Random(1)
        for _ in range(200):
            names = [chr(65 + i) for i in range(rng.randint(2, 8))]
            rows = [triple(rng.choice(names), 'z', rng.choice(names)) for _ in range(rng.randint(1, 16))]
            ordered, _ = solve(rows, M.MODE_OPEN)
            self.assertEqual(sorted(map(id, ordered)), sorted(map(id, rows)))
            self.assertEqual(len(M.walk_lengths(ordered)), open_floor(rows), edges(rows))


class LoopMode(unittest.TestCase):
    def _loop(self, rows):
        return M._BumpGraph(rows).postman_loop()

    def test_loop_is_closed_and_covers_core(self):
        loop, leftover = self._loop(CORE + SPUR)
        self.assertTrue(loop)
        self.assertEqual(M.walk_lengths(loop), [len(loop)])
        self.assertTrue(M.is_legal_edge(loop[-1], loop[0]))
        self.assertEqual(leftover, [len(CORE)])          # only the spur is outside the core
        used = {id(r) for r in loop}
        self.assertTrue(all(id(r) in used for r in CORE))

    def test_loop_duplicates_the_fewest_bumps(self):
        loop, _ = self._loop(CORE)
        self.assertEqual(len(loop), len(CORE))            # balanced: nothing duplicated
        # One extra A->B: A has a surplus exit, B a surplus entrance. The
        # cheapest way back from B to A is B->C->A, so exactly two duplicates.
        rows = CORE + [triple('A', 'q', 'B')]
        loop, _ = self._loop(rows)
        self.assertEqual(len(loop), len(rows) + 2)
        self.assertTrue(M.is_legal_edge(loop[-1], loop[0]))

    def test_keep_every_connection_leaves_unreachable_shows_out(self):
        ordered, excluded = solve(CORE + SPUR, M.MODE_LOOP, allow_breaks=False)
        self.assertEqual(excluded, ['X'])
        self.assertNotIn('X', M.played_shows(ordered))
        self.assertTrue(M.is_legal_edge(ordered[-1], ordered[0]))

    def test_allow_breaks_plays_every_show_in_one_chain(self):
        ordered, excluded = solve(CORE + SPUR, M.MODE_LOOP, allow_breaks=True)
        self.assertEqual(excluded, [])
        self.assertIn('X', M.played_shows(ordered))
        # C->X is the only way out and X has no way back: one chain that
        # ends on X, with the replay boundary as its only broken connection.
        self.assertEqual(len(M.walk_lengths(ordered)), 1)
        self.assertEqual(M.bump_dst(ordered[-1]), 'X')

    def test_bump_into_the_core_and_bump_out_of_it_share_one_chain(self):
        # The corpus shape that used to come out as walks [307, 1, 1]: a bump
        # leading into the core and a bump leading out of it, plus a small
        # second core that needs a repeat. With repeats allowed it is one walk.
        small = [triple('P', 'z', 'Q'), triple('Q', 'z', 'P'), triple('Q', 'z', 'P'), triple('Q', 'z', 'P')]
        bridge = [triple('P', 'z', 'A')]
        big = [triple('A', 'z', 'B'), triple('B', 'z', 'A')] * 3
        rows = small + bridge + big
        ordered, excluded = solve(rows, M.MODE_LOOP, allow_breaks=True)
        self.assertEqual(excluded, [])
        self.assertEqual(len(M.walk_lengths(ordered)), 1)
        self.assertEqual({id(r) for r in ordered}, {id(r) for r in rows})
        # and without breaks only the heaviest core plays
        ordered, excluded = solve(rows, M.MODE_LOOP, allow_breaks=False)
        self.assertEqual(excluded, ['P', 'Q'])

    def test_repeating_a_bump_beats_breaking(self):
        # Two bumps into core 1, one bridge to core 2, two bumps out of core 2.
        # Once each: three chains. Replaying the bridge once: two chains.
        c1 = [triple('A', 'z', 'B'), triple('B', 'z', 'A')]
        c2 = [triple('C', 'z', 'D'), triple('D', 'z', 'C')]
        rows = [triple('X1', 'z', 'A'), triple('X2', 'z', 'A')] + c1 + [triple('A', 'z', 'C')] + c2 \
            + [triple('C', 'z', 'Y1'), triple('C', 'z', 'Y2')]
        ordered, _ = solve(rows, M.MODE_OPEN)
        self.assertEqual(len(M.walk_lengths(ordered)), 3)
        ordered, _ = solve(rows, M.MODE_LOOP, allow_breaks=True)
        self.assertEqual(len(M.walk_lengths(ordered)), 2)
        self.assertEqual(len(ordered), len(rows) + 1)

    def test_loop_mode_without_a_cycle_plays_everything(self):
        rows = [triple('A', 'z', 'B'), triple('B', 'z', 'C')]
        ml = M.Multilineup.__new__(M.Multilineup)
        ml.mode = M.MODE_LOOP
        ml.allow_breaks = False
        ordered, excluded = ml._solve(rows)
        self.assertEqual(len(ordered), 2)
        self.assertEqual(excluded, [])
        self.assertIsNone(ml.preview_choice_rows(rows))

    def test_self_loop_bumps_survive_min_cost_flow(self):
        rows = [triple('A', 'z', 'A'), triple('A', 'z', 'A'), triple('A', 'z', 'B'), double('A', 'B')]
        loop, _ = self._loop(rows)
        self.assertEqual(len(loop), 4)
        self.assertTrue(M.is_legal_edge(loop[-1], loop[0]))
        ordered, _ = solve(rows, M.MODE_OPEN)
        self.assertEqual(M.walk_lengths(ordered), [4])

    def test_no_cycle_means_empty_loop(self):
        rows = [triple('A', 'z', 'B'), triple('B', 'z', 'C')]
        loop, leftover = self._loop(rows)
        self.assertEqual(loop, [])
        self.assertEqual(leftover, [0, 1])


class Tiebreak(unittest.TestCase):
    def test_alternates_between_equally_due_shows(self):
        # From A: two cycles A->B->A (x3) and A->C->A (x3). Alphabetical would
        # ride B three times first; due-ness alternates.
        rows = []
        for _ in range(3):
            rows += [triple('A', 'z', 'B'), double('A', 'B'), triple('A', 'z', 'C'), double('A', 'C')]
        loop, _ = M._BumpGraph(rows).postman_loop()
        laters = [M.bump_dst(r) for r in loop if M.bump_src(r) == 'A']
        self.assertEqual(laters, ['B', 'C', 'B', 'C', 'B', 'C'])

    def test_heavy_show_is_spread_not_left_for_last(self):
        # A->B->A six times, A->C->A twice. Least-recently-seen would ride
        # B C B C and then B B B B; due-ness keeps the B run short.
        rows = [triple('A', 'z', 'B'), double('A', 'B')] * 6 + [triple('A', 'z', 'C'), double('A', 'C')] * 2
        loop, _ = M._BumpGraph(rows).postman_loop()
        laters = [M.bump_dst(r) for r in loop if M.bump_src(r) == 'A']
        self.assertEqual(sorted(laters), ['B'] * 6 + ['C'] * 2)
        longest_b_run = max(len(run) for run in ''.join(laters).split('C'))
        self.assertLessEqual(longest_b_run, 3, laters)


class Preview(unittest.TestCase):
    def test_preview_none_when_loop_covers_everything(self):
        ml = M.Multilineup.__new__(M.Multilineup)
        ml.mode = M.MODE_LOOP
        self.assertIsNone(ml.preview_choice_rows(CORE))

    def test_preview_windows_and_seam(self):
        ml = M.Multilineup.__new__(M.Multilineup)
        ml.mode = M.MODE_LOOP
        pv = ml.preview_choice_rows(CORE + SPUR)
        self.assertEqual(pv['excluded_shows'], ['X'])
        self.assertIsNone(pv['keep']['seam'])
        self.assertLessEqual(len(pv['keep']['rows']), 2 * M.SEAM_CONTEXT_ROWS)
        self.assertLessEqual(len(pv['play_all']['rows']), 2 * M.SEAM_CONTEXT_ROWS)
        # play_all is one chain ending on X; its only broken connection is
        # where the table replays, and the window is centred on that.
        self.assertIsNotNone(pv['play_all']['seam'])
        self.assertIn('X', pv['play_all']['played'])
        self.assertNotIn('X', pv['keep']['played'])
        for col in ('keep', 'play_all'):
            for row in pv[col]['rows']:
                self.assertIn('text', row)


if __name__ == '__main__':
    unittest.main()
