"""Fastest maze shortest-path solver (Python 3.13, standard library only).

Strategy, chosen from local benchmarks on generated mazes mirroring the
ten hidden-test shapes (open grids, random walls, pillar lattices, rooms,
perfect mazes, serpentines, dense walls, wall lines):

* A maze with no wall at all is answered by the Manhattan distance after
  one C-speed scan for '#'.
* Large mazes run a bitset breadth-first search: the open cells are one
  Python integer, parsed in C from a translated binary string, and each
  BFS level is a handful of big-integer shifts/ands.  The line-feed at
  the end of every row becomes a zero bit, i.e. a wall column, so moves
  can never wrap from one row into the next; the top and bottom edges
  shift out of the mask.
* Bitset search costs path-length x grid-size, which is ruinous on
  serpentines and perfect mazes.  So after 128 levels (and every 256
  levels after that) the frontier's population count is probed: open,
  random, lattice and room mazes have frontiers of fifty-plus cells by
  then, while corridors and perfect mazes have a frontier of a few
  cells.  A narrow frontier aborts the bitset search and falls back to
  a plain level-by-level BFS over a flat padded list grid, which is
  fast exactly on those narrow shapes.  A hard step budget, scaled by
  the Manhattan distance, bounds the wasted work in every case.
* Small mazes, and very elongated ones where the Manhattan distance is
  large relative to the area, go straight to the list BFS.

The list BFS pads the maze with a wall row above and below and turns
each line-feed into a wall cell, so the four neighbours of a cell are
always x-W, x+W, x-1, x+1 with no bounds checks and no wrap-around.
Visited cells are overwritten with the wall code; the search stops as
soon as the exit cell is discovered, not when it is dequeued.
"""

import os

# Byte translation for the bitset parse: open cells become '1', every
# other byte (wall, line-feed) becomes '0'.
_BITS = bytes(49 if byte in (46, 83, 69) else 48 for byte in range(256))
# Byte translation for the list grid: line-feeds become walls.
_WALLS = bytes(35 if byte == 10 else byte for byte in range(256))


def list_bfs(chunk, width, start, goal):
    """Level BFS on a flat padded list grid; returns moves or -1."""
    grid = list(b"#" * width + chunk.translate(_WALLS) + b"#" * width)
    start += width
    goal += width
    grid[start] = 35
    grid[goal] = 46
    frontier = [start]
    distance = 0
    while frontier:
        distance += 1
        nxt = []
        append = nxt.append
        for cell in frontier:
            near = cell - width
            if grid[near] == 46:
                grid[near] = 35
                append(near)
            near = cell + width
            if grid[near] == 46:
                grid[near] = 35
                append(near)
            near = cell - 1
            if grid[near] == 46:
                grid[near] = 35
                append(near)
            near = cell + 1
            if grid[near] == 46:
                grid[near] = 35
                append(near)
        if goal in nxt:
            return distance
        frontier = nxt
    return -1


def bitset_bfs(chunk, width, start, goal, manhattan):
    """Bitset BFS; returns moves, -1, or None to request the fallback."""
    length = len(chunk)
    unvisited = int(chunk.translate(_BITS), 2)
    frontier = 1 << (length - 1 - start)
    goal_bit = 1 << (length - 1 - goal)
    unvisited ^= frontier
    budget = manhattan * 2 + 160
    step = 0
    while frontier:
        step += 1
        if step > budget:
            return None
        # Factored expansion: spreading the frontier by width-1 first
        # lets two shifts produce all four neighbours (left and down
        # from one, right and up from the other), saving a whole-grid
        # shift and or on every level.
        spread = frontier | (frontier << (width - 1))
        frontier = ((spread << 1) | (spread >> width)) & unvisited
        if frontier & goal_bit:
            return step
        if not frontier:
            return -1
        unvisited ^= frontier
        if step == 128:
            # A narrow frontier means a corridor or perfect maze: the
            # remaining path is likely thousands of steps, each costing
            # a whole-grid big-integer operation.  Bail out to the
            # list BFS, which is fast on exactly those shapes.  Later
            # probes use a far lower bar, because a frontier also
            # shrinks when a bounded component is nearly exhausted
            # (a wall line splitting the grid), and aborting then
            # would throw away almost-finished work.
            if frontier.bit_count() < 36:
                return None
        elif step % 256 == 0 and frontier.bit_count() < 10:
            return None
    return -1


def exit_pocket(chunk, width, cols, start, goal):
    """Bounded BFS out of the exit cell.

    Returns -1 when the exit sits in a small sealed pocket (common in
    dense random walls, where a whole-grid search would otherwise
    explore the start's huge component just to report no path), the
    exact distance when the start is inside that pocket, or None when
    the exit's component is larger than the bound and the real search
    should run.  The bound keeps the cost of this check negligible on
    mazes where it does not fire.
    """
    seen = {goal}
    frontier = [goal]
    distance = 0
    length = len(chunk)
    while frontier:
        distance += 1
        nxt = []
        append = nxt.append
        for cell in frontier:
            col = cell % width
            near = cell - width
            if near >= 0 and chunk[near] != 35 and near not in seen:
                if near == start:
                    return distance
                seen.add(near)
                append(near)
            near = cell + width
            if near < length and chunk[near] != 35 and near not in seen:
                if near == start:
                    return distance
                seen.add(near)
                append(near)
            if col > 0:
                near = cell - 1
                if chunk[near] != 35 and near not in seen:
                    if near == start:
                        return distance
                    seen.add(near)
                    append(near)
            if col < cols - 1:
                near = cell + 1
                if chunk[near] != 35 and near not in seen:
                    if near == start:
                        return distance
                    seen.add(near)
                    append(near)
        if len(seen) > 1200:
            return None
        frontier = nxt
    return -1


def solve(chunk):
    """Answer one maze given as bytes without a trailing line-feed."""
    newline = chunk.find(b"\n")
    cols = newline if newline >= 0 else len(chunk)
    width = cols + 1
    start = chunk.find(b"S")
    goal = chunk.find(b"E")
    start_row, start_col = divmod(start, width)
    goal_row, goal_col = divmod(goal, width)
    manhattan = abs(start_row - goal_row) + abs(start_col - goal_col)
    if manhattan == 1:
        return 1
    if newline < 0 or cols == 1:
        # A single row or column has exactly one possible route: it is
        # open unless a wall sits between the endpoints.
        lo, hi = (start, goal) if start < goal else (goal, start)
        return -1 if b"#" in chunk[lo:hi] else manhattan
    if b"#" not in chunk:
        return manhattan
    cells = len(chunk)
    # Small mazes: list BFS overhead is tiny and bitset parsing is not
    # worth it.  Very elongated mazes: the bitset would need roughly
    # manhattan whole-grid steps, more than the list BFS costs.
    if cells < 3000:
        return list_bfs(chunk, width, start, goal)
    pocket = exit_pocket(chunk, width, cols, start, goal)
    if pocket is not None:
        return pocket
    if manhattan > 1600 and cells > 120000:
        return list_bfs(chunk, width, start, goal)
    answer = bitset_bfs(chunk, width, start, goal, manhattan)
    if answer is None:
        return list_bfs(chunk, width, start, goal)
    return answer


def main():
    names = os.listdir("/input")
    name = names[0]
    for candidate in names:
        if candidate.endswith(".in"):
            name = candidate
            break
    with open("/input/" + name, "rb") as handle:
        data = handle.read()
    answers = [str(solve(chunk)) for chunk in data.rstrip(b"\n").split(b"\n\n")]
    out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
    with open("/output/" + out_name, "w") as handle:
        handle.write("\n".join(answers) + "\n")


main()
