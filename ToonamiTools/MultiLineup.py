"""Order multi-show bumps so TOM's announcements chain into each other.

A bump is a directed edge between shows: its *now* show (for "next from"
bumps, the *from* show) points at the show it promises last. Ordering bumps
is walking that graph, and the objective is the fewest chains that cover
every bump -- not the longest single chain. Every chain boundary is a broken
connection, so fewest chains and fewest broken connections are the same thing.

Both modes are one construction. Every bump must be walked once. A vertex
with more entrances than exits strands the walk, so a *break* vertex is added
that any show may leave into and any show may resume from; each pass through
it is one broken connection. Min-cost flow decides how many passes are needed
and, in loop mode, whether repeating a bump is cheaper than breaking:

``open``  — every bump exactly once. The number of passes is forced: per
            connected piece, the sum over shows of (exits - entrances) where
            positive, or one chain if the piece is balanced. Default for
            DizqueTV and Tunarr.
``loop``  — bumps may repeat. A copy of a bump costs 1, a break costs more than
            any chain of copies, so breaks are minimised first and repeats
            second. With ``allow_breaks`` every bump plays; without it only the
            largest strongly-connected core plays, as one closed loop with no
            breaks at all (Chinese Postman). Default for ComBreakDirect, whose
            infinite channels replay the table anyway.

The result is one Eulerian circuit over the augmented graph. At each step the
walk prefers the show it saw longest ago (never a dead-end choice -- Fleury
reachability is checked), so parallel bumps spread out, and because the break
vertex is a vertex like any other, the walk also decides *where* the broken
connections fall: a bump with no way back is taken when its show is due, not
piled up at the end.

A *broken connection* is a show TOM promised as "later" that plays without a
menu leading out of it -- the next menu starts fresh. Every show is always
announced; a break only changes whether you know what is after it.
"""
from API.utils import get_db_manager
from API.utils.ErrorManager import get_error_manager

MODE_OPEN = 'open'
MODE_LOOP = 'loop'
VALID_MODES = (MODE_OPEN, MODE_LOOP)
SEAM_CONTEXT_ROWS = 3


def default_mode_for_platform(platform_type):
    """ComBreakDirect channels are infinite and replay bumps anyway, so they
    loop; DizqueTV/Tunarr get a finite lineup with each bump once."""
    return MODE_LOOP if (platform_type or '').lower() == 'combreakdirect' else MODE_OPEN

_INF = 10 ** 9


# ---------------------------------------------------------------------------
# Row semantics (module-level so UIs and tests can share them)
# ---------------------------------------------------------------------------

def bump_src(row):
    """Show this bump plays first: 'now' for triples, 'from' for doubles."""
    placement = row.get('PLACEMENT_2') or ''
    if placement == 'next':
        return row.get('SHOW_NAME_1')
    if placement in ('next from', 'from'):
        return row.get('SHOW_NAME_2')
    return None


def bump_dst(row):
    """Show this bump promises last; the next bump must start from it."""
    if row.get('PLACEMENT_2') == 'next':
        return row.get('SHOW_NAME_3')
    return row.get('SHOW_NAME_1')


def is_legal_edge(prev, curr):
    """True if curr picks up where prev left off."""
    expected = bump_dst(prev)
    return bool(expected) and bump_src(curr) == expected


def bump_text(row):
    """One line the way TOM would read it."""
    if row.get('PLACEMENT_2') == 'next':
        return (f"Now {row.get('SHOW_NAME_1')} / Next {row.get('SHOW_NAME_2')} "
                f"/ Later {row.get('SHOW_NAME_3')}")
    return f"{row.get('SHOW_NAME_1')} {row.get('PLACEMENT_2')} {row.get('SHOW_NAME_2')}"


def played_shows(rows):
    """Shows in the order the Merger will play them under these bumps.

    Mirrors ShowScheduler: a triple plays now/next/later, but defers 'later'
    when the following triple starts with it; a double plays 'from' (unless it
    is already on) then the announced show.
    """
    out = []

    def emit(show):
        if show and (not out or out[-1] != show):
            out.append(show)

    for i, row in enumerate(rows):
        if row.get('PLACEMENT_2') == 'next':
            emit(row.get('SHOW_NAME_1'))
            emit(row.get('SHOW_NAME_2'))
            nxt = rows[i + 1] if i + 1 < len(rows) else None
            defer = (nxt is not None and nxt.get('PLACEMENT_2') == 'next'
                     and nxt.get('SHOW_NAME_1') == row.get('SHOW_NAME_3'))
            if not defer:
                emit(row.get('SHOW_NAME_3'))
        else:
            emit(row.get('SHOW_NAME_2'))
            emit(row.get('SHOW_NAME_1'))
    return out


def walk_lengths(rows):
    """Lengths of the legal-edge walks an ordered bump list splits into."""
    if not rows:
        return []
    lengths = []
    current = 1
    for i in range(1, len(rows)):
        if is_legal_edge(rows[i - 1], rows[i]):
            current += 1
        else:
            lengths.append(current)
            current = 1
    lengths.append(current)
    return lengths


def excluded_shows(loop_rows, leftover_rows):
    """Shows that would play under `leftover_rows` but never under `loop_rows`."""
    in_loop = set(played_shows(loop_rows))
    return sorted(s for s in set(played_shows(leftover_rows)) if s not in in_loop)


def seams(rows):
    """Indices of rows that start a fresh walk (broken connections before them)."""
    return [i for i in range(1, len(rows)) if not is_legal_edge(rows[i - 1], rows[i])]


# ---------------------------------------------------------------------------
# Graph machinery
# ---------------------------------------------------------------------------

class _MinCostFlow:
    """Successive shortest paths with SPFA. Graphs here have < 50 nodes."""

    def __init__(self, n):
        self.n = n
        self.g = [[] for _ in range(n)]

    def add(self, u, v, cap, cost):
        # For a self-loop (u == v) the forward edge lands first, so the
        # reverse edge sits one slot later than len(g[v]) says right now.
        fwd_idx = len(self.g[u])
        rev_idx = len(self.g[v]) + (1 if u == v else 0)
        fwd = [v, rev_idx, cap, cost, cap]   # to, rev, cap, cost, cap0
        rev = [u, fwd_idx, 0, -cost, 0]
        self.g[u].append(fwd)
        self.g[v].append(rev)
        return fwd

    @staticmethod
    def flow_on(edge):
        return edge[4] - edge[2]

    def run(self, s, t, need):
        """Push up to `need` units; return units pushed."""
        pushed = 0
        while pushed < need:
            dist = [_INF] * self.n
            inq = [False] * self.n
            pv = [-1] * self.n
            pe = [-1] * self.n
            dist[s] = 0
            queue = [s]
            inq[s] = True
            while queue:
                u = queue.pop(0)
                inq[u] = False
                for ei, e in enumerate(self.g[u]):
                    if e[2] <= 0:
                        continue
                    nd = dist[u] + e[3]
                    if nd < dist[e[0]]:
                        dist[e[0]] = nd
                        pv[e[0]] = u
                        pe[e[0]] = ei
                        if not inq[e[0]]:
                            inq[e[0]] = True
                            queue.append(e[0])
            if dist[t] >= _INF:
                break
            delta = need - pushed
            v = t
            while v != s:
                e = self.g[pv[v]][pe[v]]
                delta = min(delta, e[2])
                v = pv[v]
            v = t
            while v != s:
                e = self.g[pv[v]][pe[v]]
                e[2] -= delta
                self.g[v][e[1]][2] += delta
                v = pv[v]
            pushed += delta
        return pushed


class _BumpGraph:
    """Shows as vertices, bumps as parallel directed edges."""

    def __init__(self, rows):
        self.rows = list(rows)
        self.srcs = [bump_src(r) for r in self.rows]
        self.dsts = [bump_dst(r) for r in self.rows]
        names = sorted({s for s in self.srcs + self.dsts if s})
        self.names = names
        self.id_of = {name: i for i, name in enumerate(names)}
        V = len(names)
        self.V = V
        self.pool = [[[] for _ in range(V)] for _ in range(V)]
        self.mult = [[0] * V for _ in range(V)]
        self.outd = [0] * V
        self.ind = [0] * V
        self.malformed = []
        for i, (a, b) in enumerate(zip(self.srcs, self.dsts)):
            if not a or not b:
                self.malformed.append(i)
                continue
            u, v = self.id_of[a], self.id_of[b]
            self.pool[u][v].append(i)
            self.mult[u][v] += 1
            self.outd[u] += 1
            self.ind[v] += 1

    # -- structure ---------------------------------------------------------

    def weak_components(self, rem=None):
        """Vertex sets of the weakly connected pieces of `rem` (default: all
        bumps), ignoring isolated vertices. A trail never leaves its piece."""
        V = self.V
        rem = rem if rem is not None else self.mult
        parent = list(range(V))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        touched = set()
        for u in range(V):
            for v in range(V):
                if rem[u][v]:
                    touched.update((u, v))
                    parent[find(u)] = find(v)
        groups = {}
        for v in touched:
            groups.setdefault(find(v), set()).add(v)
        return list(groups.values())

    def largest_scc(self):
        """Vertex set of the strongly connected component holding the most bumps."""
        V = self.V
        index = [-1] * V
        low = [0] * V
        onstack = [False] * V
        stack = []
        comps = []
        counter = [0]

        def strong(v):
            index[v] = low[v] = counter[0]
            counter[0] += 1
            stack.append(v)
            onstack[v] = True
            for w in range(V):
                if not self.mult[v][w]:
                    continue
                if index[w] == -1:
                    strong(w)
                    low[v] = min(low[v], low[w])
                elif onstack[w]:
                    low[v] = min(low[v], index[w])
            if low[v] == index[v]:
                comp = set()
                while True:
                    w = stack.pop()
                    onstack[w] = False
                    comp.add(w)
                    if w == v:
                        break
                comps.append(comp)

        for v in range(V):
            if index[v] == -1:
                strong(v)
        if not comps:
            return set()

        def bumps_inside(comp):
            return sum(self.mult[u][v] for u in comp for v in comp)

        best = max(comps, key=lambda c: (bumps_inside(c), len(c)))
        return best if bumps_inside(best) else set()

    # -- walking -----------------------------------------------------------

    def _all_reachable(self, start, rem):
        """True if every remaining edge can be reached from `start`."""
        V = len(rem)
        total = sum(sum(r) for r in rem)
        if total == 0:
            return True
        seen = [False] * V
        seen[start] = True
        todo = [start]
        reached = 0
        while todo:
            x = todo.pop()
            reached += sum(rem[x])
            for w in range(V):
                if rem[x][w] and not seen[w]:
                    seen[w] = True
                    todo.append(w)
        return reached == total

    def trail(self, rem, start):
        """Fleury's walk over `rem` from `start`. `rem` must be Eulerian
        (circuit or start→t path) and may be one row/column larger than the
        graph: that vertex is the break.

        Tiebreak is stride scheduling: prefer the show that is most *due*,
        i.e. seen longest ago weighted by how many visits it is still owed.
        Pure least-recently-seen spends the rare shows early and leaves the
        heavily-bumped ones for the end, which airs as a several-hour block of
        three shows; weighting by visits owed consumes them in proportion
        throughout the walk instead.
        """
        V = len(rem)
        pack = [row[:] for row in rem]
        owed = [sum(pack[u][v] for u in range(V)) for v in range(V)]
        last_seen = [-1] * V
        edges = []
        u = start
        step = 0
        last_seen[u] = step
        while True:
            cands = [v for v in range(V) if pack[u][v] > 0]
            if not cands:
                break
            cands.sort(key=lambda v: (-(step - last_seen[v]) * owed[v], last_seen[v], v))
            chosen = None
            for v in cands:
                pack[u][v] -= 1
                ok = self._all_reachable(v, pack)
                pack[u][v] += 1
                if ok:
                    chosen = v
                    break
            if chosen is None:
                # Remainder is not connected from here; taking any edge would
                # strand the rest. Stop rather than emit a bogus walk.
                break
            pack[u][chosen] -= 1
            owed[chosen] -= 1
            edges.append((u, chosen))
            step += 1
            u = chosen
            last_seen[u] = step
        return edges

    def rows_for(self, edges):
        """Map (u, v) steps back to bump rows, spreading repeats across the
        parallel bump files for that transition."""
        V = self.V
        used = [[0] * V for _ in range(V)]
        out = []
        for u, v in edges:
            bucket = self.pool[u][v]
            out.append(self.rows[bucket[used[u][v] % len(bucket)]])
            used[u][v] += 1
        return out

    # -- fewest chains: min-cost flow through a break vertex ----------------

    def cover(self, repeats):
        """Rows ordered as the fewest chains that use every bump.

        `repeats=False` uses each bump exactly once (open mode). `repeats=True`
        may play a bump again when that saves a broken connection (loop mode).
        Each weakly connected piece is solved on its own, heaviest first; rows
        that form no edge are appended untouched.
        """
        V = self.V
        if not V:
            return [self.rows[i] for i in self.malformed]
        H = V                                   # the break vertex
        pieces = sorted(self.weak_components(),
                        key=lambda pc: -sum(self.mult[u][v] for u in pc for v in pc))
        out = []
        for comp in pieces:
            src, snk = V + 1, V + 2
            mcf = _MinCostFlow(V + 3)
            # A break costs more than the longest chain of copies could, so
            # flow only breaks when no run of repeats can rescue the walk.
            break_cost = V + 1
            copies = []
            if repeats:
                for u in comp:
                    for v in comp:
                        if self.mult[u][v]:
                            copies.append((u, v, mcf.add(u, v, _INF, 1)))
            leave = {v: mcf.add(v, H, _INF, break_cost) for v in comp}
            resume = {v: mcf.add(H, v, _INF, 0) for v in comp}
            supply = 0
            for v in comp:
                d = self.ind[v] - self.outd[v]      # entered more than left: needs exits
                if d > 0:
                    mcf.add(src, v, d, 0)
                    supply += d
                elif d < 0:
                    mcf.add(v, snk, -d, 0)
            if mcf.run(src, snk, supply) < supply:
                raise RuntimeError("Multilineup: could not balance the bump graph; the bump table is inconsistent")
            rem = [[self.mult[u][v] if (u in comp and v in comp) else 0 for v in range(V + 1)]
                   for u in range(V + 1)]
            for u, v, e in copies:
                rem[u][v] += _MinCostFlow.flow_on(e)
            breaks = 0
            for v in comp:
                rem[v][H] = _MinCostFlow.flow_on(leave[v])
                rem[H][v] = _MinCostFlow.flow_on(resume[v])
                breaks += rem[v][H]
            # Start on the break vertex so the piece's first chain starts fresh
            # and its last chain ends on a break, never mid-chain.
            start = H if breaks else next(u for u in comp if sum(rem[u]))
            edges = self.trail(rem, start)
            out.extend(self.rows_for([(u, v) for u, v in edges if u != H and v != H]))
        out.extend(self.rows[i] for i in self.malformed)
        return out

    # -- loop mode: duplicate the fewest bumps -----------------------------

    def postman_loop(self):
        """(loop_rows, leftover_row_indices). The loop is closed: its last row's
        promised show is its first row's starting show."""
        V = self.V
        core = self.largest_scc()
        if not core:
            return [], list(range(len(self.rows)))
        rem = [[self.mult[u][v] if (u in core and v in core) else 0 for v in range(V)]
               for u in range(V)]
        outd = [sum(rem[u]) for u in range(V)]
        ind = [sum(rem[v][u] for v in range(V)) for u in range(V)]
        src, snk = V, V + 1
        mcf = _MinCostFlow(V + 2)
        dup = []
        for u in core:
            for v in core:
                if rem[u][v]:
                    dup.append((u, v, mcf.add(u, v, _INF, 1)))
        supply = 0
        for v in core:
            d = ind[v] - outd[v]          # entered more than left: needs exits
            if d > 0:
                mcf.add(src, v, d, 0)
                supply += d
            elif d < 0:
                mcf.add(v, snk, -d, 0)
        pushed = mcf.run(src, snk, supply)
        if pushed < supply:
            raise RuntimeError("Multilineup: could not close the bump loop; the bump table is inconsistent")
        for u, v, e in dup:
            rem[u][v] += _MinCostFlow.flow_on(e)
        start = next(u for u in core if sum(rem[u]))
        edges = self.trail(rem, start)
        loop_rows = self.rows_for(edges)
        in_core = set()
        for u in core:
            for v in core:
                in_core.update(self.pool[u][v])
        leftover = [i for i in range(len(self.rows)) if i not in in_core]
        return loop_rows, leftover


# ---------------------------------------------------------------------------
# The tool
# ---------------------------------------------------------------------------

class Multilineup:
    def __init__(self, post_cut: bool = False, mode: str = MODE_OPEN, allow_breaks=None):
        if mode not in VALID_MODES:
            raise ValueError(f"Multilineup: unknown bump chain mode {mode!r}; expected one of {VALID_MODES}")
        self.db_manager = get_db_manager()
        self.error_manager = get_error_manager()
        self.post_cut = post_cut
        self.mode = mode
        # Loop mode only: append open walks for shows the loop cannot reach.
        # None means "not decided" — reorder_table treats it as False.
        self.allow_breaks = allow_breaks
        self.source_suffix = '_postcut' if post_cut else ''
        self.reordered_suffix = '_reordered_postcut' if post_cut else '_reordered'
        # Filled per table by reorder_table / preview_choice.
        self.last_excluded_shows = []

    # -- solving -----------------------------------------------------------

    def _solve(self, rows):
        """Ordered rows for this mode plus the shows that will not play."""
        rows = list(rows)
        graph = _BumpGraph(rows)
        if self.mode == MODE_OPEN:
            return graph.cover(repeats=False), []
        if self.allow_breaks:
            return graph.cover(repeats=True), []
        loop_rows, leftover_idx = graph.postman_loop()
        if not loop_rows:
            # No cycle anywhere: there is nothing to loop and "keep every
            # connection" would mean keeping nothing. Play everything instead.
            return graph.cover(repeats=True), []
        return loop_rows, excluded_shows(loop_rows, [rows[i] for i in leftover_idx])

    # -- preview for the user prompt ---------------------------------------

    @staticmethod
    def _window(rows, centre, closed=False, mark=True):
        """SEAM_CONTEXT_ROWS rows either side of `centre` (index of the first
        row after the seam). closed=True wraps around the end of a loop.
        mark=False centres on `centre` without flagging it as a seam."""
        k = SEAM_CONTEXT_ROWS
        if not rows:
            return {'rows': [], 'seam': None, 'played': []}
        if closed:
            picked = rows[-k:] + rows[:k] if len(rows) > k else rows[:]
            seam = min(k, len(rows)) if (mark and len(rows) > 1) else None
        else:
            lo, hi = max(0, centre - k), min(len(rows), centre + k)
            picked = rows[lo:hi]
            seam = centre - lo if (mark and 0 < centre < len(rows)) else None
        return {
            'rows': [{'text': bump_text(r), 'now': bump_src(r), 'later': bump_dst(r),
                      'placement': r.get('PLACEMENT_2')} for r in picked],
            'seam': seam,
            'played': played_shows(picked),
        }

    def preview_choice_rows(self, rows):
        """Both answers to "allow broken connections?" rendered around the seam.

        Returns None when the loop already covers every show (nothing to ask).
        """
        rows = list(rows)
        graph = _BumpGraph(rows)
        loop_rows, leftover_idx = graph.postman_loop()
        if not loop_rows:
            return None        # no loop at all: _solve plays everything
        leftover = [rows[i] for i in leftover_idx]
        excluded = excluded_shows(loop_rows, leftover)
        if not excluded:
            return None
        play_all = graph.cover(repeats=True)
        breaks = seams(play_all)
        if breaks:
            play_window = self._window(play_all, breaks[0])
        else:
            # One chain: the only broken connection is where the table replays.
            wraps = not is_legal_edge(play_all[-1], play_all[0])
            play_window = self._window(play_all, None, closed=True, mark=wraps)
        return {
            'excluded_shows': excluded,
            'loop_bumps': len(loop_rows),
            'total_bumps': len(rows),
            'keep': self._window(loop_rows, None, closed=True, mark=False),
            'play_all': play_window,
        }

    def preview_choice(self, base_table_name):
        source = base_table_name + self.source_suffix
        if not self.db_manager.table_exists(source):
            return None
        rows = self.db_manager.fetchall_as_dicts(f"SELECT rowid, * FROM {source}")
        preview = self.preview_choice_rows(rows)
        if preview is not None:
            preview['table'] = source
        return preview

    def preview_choice_any(self, base_table_names=None):
        """First table (largest first) whose loop would leave shows out."""
        names = base_table_names or [f'multibumps_v{i}_data' for i in range(10)]
        sized = []
        for name in names:
            source = name + self.source_suffix
            if self.db_manager.table_exists(source):
                n = self.db_manager.fetchall_as_dicts(f"SELECT COUNT(*) AS c FROM {source}")[0]['c']
                sized.append((n, name))
        for _, name in sorted(sized, reverse=True):
            preview = self.preview_choice(name)
            if preview is not None:
                return preview
        return None

    # -- tables ------------------------------------------------------------

    def reorder_table(self, base_table_name):
        """Write <table>_reordered from <table> in the configured mode."""
        source_table_name = base_table_name + self.source_suffix
        reordered_table_name = base_table_name + self.reordered_suffix
        self.last_excluded_shows = []

        if not self.db_manager.table_exists(source_table_name):
            print(f"Table {source_table_name} does not exist. Moving to the next table.")
            if self.db_manager.table_exists(reordered_table_name):
                self.db_manager.drop_table(reordered_table_name)
            return

        print(f"Starting reordering for {source_table_name} (mode={self.mode}, allow_breaks={self.allow_breaks})")
        rows = self.db_manager.fetchall_as_dicts(f"SELECT rowid, * FROM {source_table_name}")
        collected_rows, excluded = self._solve(rows)
        self.last_excluded_shows = excluded

        if excluded:
            print(f"  {source_table_name}: loop cannot reach {excluded}; left out")

        if collected_rows:
            walks = walk_lengths(collected_rows)
            closed = self.mode == MODE_LOOP and is_legal_edge(collected_rows[-1], collected_rows[0])
            print(
                f"Walks for {source_table_name}: max {max(walks)}, n={len(walks)}, "
                f"total {sum(walks)} of {len(rows)} bumps, closed={closed}"
            )
            rows_to_save = [
                {k: v for k, v in row.items() if k != 'rowid'}
                for row in collected_rows
            ]
            try:
                self.db_manager.replace_table_data(reordered_table_name, rows_to_save)
            except Exception as e:
                self.error_manager.send_error_level(
                    source="Multilineup",
                    operation="reorder_table",
                    message=f"Failed to save reordered bumps to {reordered_table_name}",
                    details=str(e),
                    suggestion="Bulk save to database failed; verify database is accessible."
                )
                raise
        elif self.db_manager.table_exists(reordered_table_name):
            self.db_manager.drop_table(reordered_table_name)

        print(f"Finished reordering for {source_table_name}")

    def reorder_all_tables(self):
        """Reorder all multibumps tables (v0 through v9)"""
        for i in range(10):
            table_name = 'multibumps_v' + str(i) + '_data'
            try:
                self.reorder_table(table_name)
            except Exception as e:
                print(f"Error reordering {table_name}: {e}. Moving to the next table.")
