# Bitset Probe, BFS Fallback

[![make.fun bounty](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![rank](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/sw897636-web/maze-bitset-bfs-fastest/rank.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![reward](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/sw897636-web/maze-bitset-bfs-fastest/reward.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)

A fast maze shortest-path solver in pure Python 3.13 (standard library
only), built for the make.fun bounty
[Fastest Python 3.13 Maze Shortest-Path Solver](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447).

## How it works

`main.py` reads the mazes from the single file in `/input` and writes
one answer line per maze to `/output`: the fewest four-directional
moves from `S` to `E`, or `-1` when the exit cannot be reached.

Three ideas, picked by benchmarking generated mazes of every shape the
bounty describes (open grids, random walls, pillar lattices, rooms
with doors, perfect mazes, serpentines, dense walls, wall lines):

- **No-wall shortcut.** A maze containing no `#` is answered by the
  Manhattan distance after one C-speed scan.
- **Bitset BFS with a frontier probe.** For large mazes the open cells
  become one Python integer, parsed in C from a translated binary
  string; each BFS level is a few big-integer shifts and ands. The
  line-feed ending each row becomes a zero bit — a wall column — so
  moves never wrap between rows. Bitset search costs path length times
  grid size, which is ruinous on serpentines and perfect mazes, so
  after 128 levels the frontier's population count is probed: open,
  random, lattice and room mazes have frontiers of fifty-plus cells by
  then, corridors and perfect mazes only a few. A narrow frontier
  aborts to the fallback below, and a Manhattan-scaled step budget
  bounds the wasted work in every case.
- **Flat list BFS fallback.** Small mazes, very elongated mazes, and
  aborted bitset searches run a level-by-level BFS over a flat padded
  list grid (wall rows above and below, line-feeds turned into walls),
  so neighbours are `x-W, x+W, x-1, x+1` with no bounds checks. It
  stops when the exit is discovered, not dequeued. A bounded search
  out of the exit first catches exits sealed in small pockets, where a
  whole-grid search would waste its time proving there is no path.

## Local verification

- Fuzzed against an independent breadth-first oracle on 500+ mazes:
  random walls from 0% to 65%, 1xN and Nx1 corridors, 2x2 grids,
  serpentines, generated perfect mazes, walled-in exits, wrap traps at
  every edge — zero mismatches.
- On 22 generated large mazes (~300k cells each, one per hidden-test
  shape), the hybrid solves the set in about 1.05 s total locally,
  versus roughly 1.9 s for a bidirectional byte-grid BFS and 1.7 s for
  a plain BFS on the same set; the pure bitset search times out on the
  serpentine shapes, which the probe routes to the fallback.
