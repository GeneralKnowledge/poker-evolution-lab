"""Recorded self-play tournaments: every agent's every decision, replayable.

A record = the tournament history (sng.engine, replays through PokerKit) + one decision entry per action of
every one of the six agents, in table order, each joined to the agent's own receipt (poker.receipts):
  knew      the observation it acted on: own cards, position, stacks, pot, price, stage (situation summary)
  believed  its own explanation: equity, required equity, opponent range widths, ICM numbers, reason
  decided   the action, and what was legal
plus, per entrant, the behavioural ground truth of opponents that have one (traits fired, regime switches,
modes) for scoring only. Receipts are logging only: the history is identical with and without them
(checked in tests/test_selfplay.py and `run(..., verify=k)`).

Agents are seeded exactly like sng.runner (derive("sng-agent/1", seed, t, rotation, entrant)), so a recorded
run plays the same tournaments as `sng.runner.run_sng` with the same lineup and seed.
"""
from __future__ import annotations

import gzip
import io
import json
import multiprocessing as mp
import os
import time

from poker.receipts import _plain
from poker.reference import provenance
from poker.strategy.equity import preflop_percentile_table
from sng.config import PRESETS, SNGConfig
from sng.engine import derive, digest, play_tournament
from sng.runner import check_seed, seating_for, summarise
from sng.situations import history_decisions

from .personas import make
from .populations import resolve

RECORD_VERSION = "p7-record/1"
TRUTH_ATTRS = ("traits", "fired", "state_log", "switch_log", "truth", "mode", "label", "counts", "regime")


def _truth(agent) -> dict:
    inner = getattr(agent, "inner", agent)
    out = {"class": type(inner).__name__}
    for k in TRUTH_ATTRS:
        if k in getattr(inner, "__dict__", {}):
            out[k] = _plain(inner.__dict__[k])
    return out


def play_recorded(lineup: list[str], seed: int, t: int, rotation: int, cfg: SNGConfig,
                  allow_heldout: bool = False, wrap=None) -> dict:
    """wrap(e, agent) -> agent: optional logging-only wrapper around an entrant's receipt agent (it must forward
    every call unchanged and expose `.receipts`); used by investigations that observe alongside an agent."""
    n = cfg.entrants
    agents = [make("receipt:" + spec, derive("sng-agent/1", seed, t, rotation, e) % (2**31), allow_heldout)
              for e, spec in enumerate(lineup)]
    if wrap is not None:
        agents = [wrap(e, a) for e, a in enumerate(agents)]
    hist = play_tournament(agents, seating_for(rotation, n), cfg, seed, t, rotation)
    hist["agents"] = list(lineup)
    hands = {hd["h"]: hd for hd in hist["hands"]}
    used = [0] * n
    decisions = []
    for h, k, e, obs, sit in history_decisions(hist):
        rc = agents[e].receipts[used[e]]
        used[e] += 1
        _street, _seat, kind, amt = hands[h]["actions"][k]
        if rc["action"]["kind"] != kind or (kind == "r" and rc["action"]["amount"] != amt):
            raise AssertionError(f"receipt/history mismatch t={t} r={rotation} h={h} k={k} e={e}")
        decisions.append({
            "h": h, "k": k, "e": e, "seat": sit.seat, "pos": sit.position, "street": sit.street, "stage": sit.stage,
            "stack_bb": round(sit.my_stack_bb, 2), "start_bb": round(obs.start_stacks[sit.seat] / sit.bb, 2),
            "eff_bb": round(sit.eff_largest_bb, 2), "band": sit.band, "pot": sit.pot, "to_call": sit.to_call,
            "pot_odds": round(sit.pot_odds, 4), "n_in_hand": sit.n_in_hand, "facing_allin": sit.facing_allin,
            "raises": sit.raises_this_street, "last_aggressor": sit.last_aggressor,
            "legal": rc["legal"], "action": [kind, amt], "why": rc["why"], "rng": rc["rng_before"]})
    if used != [len(a.receipts) for a in agents]:
        raise AssertionError("receipts left over: an agent decided more often than the history shows")
    return {"version": RECORD_VERSION, "seed": seed, "t": t, "rotation": rotation, "lineup": list(lineup),
            "history": hist, "decisions": decisions, "truth": [_truth(a) for a in agents]}


def plain_digest(lineup, seed, t, rotation, cfg, allow_heldout=False) -> str:
    """History digest of the same tournament without receipts (logging-only check)."""
    agents = [make(spec, derive("sng-agent/1", seed, t, rotation, e) % (2**31), allow_heldout)
              for e, spec in enumerate(lineup)]
    return digest(play_tournament(agents, seating_for(rotation, cfg.entrants), cfg, seed, t, rotation))


def _block(args):
    lineup, seed, t, cfg_d, verify = args
    preflop_percentile_table()
    cfg = SNGConfig.from_dict(cfg_d)
    recs, sums, checked = [], [], 0
    t0 = time.time()
    for r in range(cfg.entrants):
        rec = play_recorded(lineup, seed, t, r, cfg)
        if verify and r < verify:
            if plain_digest(lineup, seed, t, r, cfg) != rec["history"]["digest"]:
                raise AssertionError(f"receipts changed play: t={t} rotation={r}")
            checked += 1
        recs.append(rec)
        sums.append(summarise(rec["history"]))
    return t, recs, sums, checked, time.time() - t0


def run(population: str, seed: int, blocks: int, out_dir: str, candidate: str | None = None,
        preset: str = "standard", workers: int = 4, verify: int = 1, allow_confirm: bool = False,
        progress: bool = True) -> dict:
    """Play `blocks` x 6 rotations of a population with full records. Writes out_dir/records.jsonl.gz and
    out_dir/run.json (population, seeds, provenance, per-block summaries)."""
    pop = resolve(population, candidate)
    purpose = check_seed(seed, allow_confirm=allow_confirm)
    cfg = PRESETS[preset]
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "records.jsonl.gz")
    fh = io.TextIOWrapper(gzip.GzipFile("", "wb", fileobj=open(path, "wb"), mtime=0), encoding="utf-8")
    jobs = [(pop["lineup"], seed, t, cfg.to_dict(), verify) for t in range(blocks)]
    blocks_out: list = [None] * blocks
    pending, nxt, checked, cpu, t0 = {}, 0, 0, 0.0, time.time()
    with mp.get_context("fork").Pool(workers) as pool:
        for done, (t, recs, sums, ck, secs) in enumerate(pool.imap_unordered(_block, jobs), 1):
            blocks_out[t] = sums
            checked += ck
            cpu += secs
            pending[t] = recs
            while nxt in pending:  # tournament order: byte-identical file whatever the worker count
                for rec in pending.pop(nxt):
                    fh.write(json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n")
                nxt += 1
            if progress and (done % max(1, blocks // 5) == 0 or done == blocks):
                print(f"  {population}: {done}/{blocks} blocks {time.time() - t0:.0f}s", flush=True)
    raw = fh.buffer.fileobj
    fh.close()
    raw.close()
    meta = {"population": pop, "seed": seed, "seed_purpose": purpose, "blocks": blocks, "preset": preset,
            "config": cfg.to_dict(), "verified_logging_only": checked, "seconds": round(time.time() - t0, 1),
            "cpu_seconds": round(cpu, 1), "records": "records.jsonl.gz",
            "provenance": {spec: provenance(spec) for spec in sorted(set(pop["lineup"]))},
            "digests": [[s["digest"] for s in b] for b in blocks_out], "_blocks": blocks_out}
    with open(os.path.join(out_dir, "run.json"), "w") as f:
        json.dump({k: v for k, v in meta.items() if k != "_blocks"} | {"block_summaries": blocks_out}, f)
    return meta


def load_records(path: str):
    """Iterate records from a records.jsonl.gz (or a run directory)."""
    if os.path.isdir(path):
        path = os.path.join(path, "records.jsonl.gz")
    with gzip.open(path, "rt") as f:
        for line in f:
            yield json.loads(line)
