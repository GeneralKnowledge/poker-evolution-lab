"""Every agent a tournament can seat, by name.

  random, station, tight, aggressive, balanced   the five E1 development opponents (frozen)
  mathematical                                   E1-A (frozen baseline)
  mathematical:value_hu=0.55,cbet=0.4            E1-A with parameter overrides (tuning only)
  icm0, icm0_chips [:push_bb=10,...]             SNG-ICM0 (tournament equity) and its chip-EV twin
  style:<name>                                   a starting style of the M2 genome (poker/agents/genome.py)
  genome:looseness=1.2,aggression=0.5,...        any genome (missing genes default to 'mathematical')
  sngnet:<path.npz>                              a trained tournament policy (SNG-T1, greedy)
  neural:<path.npz>[,samples=N]                  a trained neural policy (greedy), e.g. a checkpoint;
                                                 N only for old checkpoints that don't record it
  heldout:<name>                                 a held-out benchmark opponent; only allowed when the
                                                 caller passes allow_heldout=True (benchmark runs)
"""
from poker.agents.genome import STARTING_STYLES, GenomeAgent
from poker.agents.mathematical import MathematicalAgent
from poker.agents.opponents import OPPONENTS

REGISTRY = dict(OPPONENTS)
REGISTRY["mathematical"] = MathematicalAgent
REGISTRY["mathematical_frozen"] = lambda seed=0: MathematicalAgent(seed, adapt=False)


def _icm0(seed=0, utility="icm", params=None):
    from poker.agents.icm0 import ICM0Agent
    return ICM0Agent(seed, utility=utility, params=params)


REGISTRY["icm0"] = _icm0  # SNG-ICM0: E1-A + ICM push/fold and commitment calls (tournaments only)
REGISTRY["icm0_chips"] = lambda seed=0: _icm0(seed, "chips")  # the same agent deciding by chips (control)


class HeldoutAccessError(RuntimeError):
    pass


def _kv(args: str) -> dict:
    return {k: float(v) for k, v in (kv.split("=") for kv in args.split(","))}


def make(name: str, seed: int, allow_heldout: bool = False):
    base, _, args = name.partition(":")
    if base == "heldout":
        if not allow_heldout:
            raise HeldoutAccessError(f"{name}: held-out opponents are for benchmark runs only")
        from benchmark.heldout import HELDOUT
        return HELDOUT[args](seed)
    if base == "neural":
        from poker.agents.neural import NeuralAgent, load
        path, _, opt = args.partition(",samples=")
        return NeuralAgent(seed, load(path), greedy=True, equity_samples=int(opt) if opt else None)
    if base == "sngnet":
        from poker.agents.neural import load
        from poker.agents.sng_neural import SNGNeuralAgent
        return SNGNeuralAgent(seed, load(args), greedy=True)
    if base == "sharingan":  # "sharingan:<local port>[,search]" -> frozen external blueprint (local server)
        from poker.agents.sharingan import SharinganAgent
        port, _, opt = args.partition(",")
        return SharinganAgent(seed, f"http://127.0.0.1:{port}", search=(opt == "search"))
    if base == "fallback":  # "fallback:<port>,<e1a|thresh|router>,<param or router.json>"
        from poker.agents.fallback import FallbackAgent
        port, mode, param = args.split(",")
        if mode == "router":
            import json as _j
            import numpy as _np
            r = _j.load(open(param))
            return FallbackAgent(seed, int(port), mode, router={"w": _np.asarray(r["w"], dtype=_np.float32),
                                                               "b": float(r["b"])})
        return FallbackAgent(seed, int(port), mode, float(param))
    if base == "hybrid":  # "hybrid:<port>,<fixed|conf>,<lam_max>"
        from poker.agents.hybrid import HybridAgent
        port, mode, lam = args.split(",")
        return HybridAgent(seed, int(port), mode, float(lam))
    if base in ("baitswitch", "showbluffer"):  # dev-pool adversaries for adaptive agents
        from poker.agents.adversaries import BaitSwitch, ShowBluffer
        return {"baitswitch": BaitSwitch, "showbluffer": ShowBluffer}[base](seed)
    if base == "profile":  # "profile:<value|bluffer|aggbal|station|switch>" E1-B attack-test opponents
        from poker.agents.profiles import PROFILES, ProfileAgent, SwitchProfile
        if args.startswith("switch"):
            return SwitchProfile(seed, int(args.partition(",")[2] or 100))
        return ProfileAgent(seed, **PROFILES[args])
    if base in ("x1", "x2", "x3"):  # adversarial gate layer 2: frozen targeted exploiters (poker/agents/exploiters.py)
        from poker.agents.exploiters import EXPLOITERS
        return EXPLOITERS[base](seed, **_kv(args)) if args else EXPLOITERS[base](seed)
    if base == "weak":  # "weak:<station|passive|lag|fitfold|beginner>" Weak Player League profiles
        from poker.agents.weak_league import make_weak
        return make_weak(args, seed)
    if base == "receipt":  # "receipt:<spec>" -> the same agent with logging-only decision receipts (poker/receipts.py)
        from poker.receipts import ReceiptAgent
        return ReceiptAgent(make(args, seed, allow_heldout))
    if base == "ev":  # M4 basic EV candidate on weighted ranges, "ev[:min_hands]"
        from poker.agents.ev_agent import EVAgent
        return EVAgent(seed, min_hands=int(args) if args else 20)
    if base == "adv":  # M5 adversarial population member, "adv:<mistake|tilt|switcher|sizer|randomiser|adapter>"
        from poker.agents.adversarial_pop import make_adv
        return make_adv(args, seed)
    if base == "evr":  # M4 regime-aware EV candidate (shove reads + sizing interpretation), "evr[:min_hands]"
        from poker.agents.regime_agent import RegimeEVAgent
        return RegimeEVAgent(seed, min_hands=int(args) if args else 20)
    if base == "arch":  # behavioural archetype (Human Behaviour Layer), "arch:<profile>[,shift=<profile>@<hand>]"
        from poker.agents.archetypes import make_arch
        return make_arch(args, seed)
    if base == "scn":  # M3/M4/M5 named behaviour scenario, "scn:<kind>[,gradual][,fixed]" (scenario_pop.py)
        from poker.agents.scenario_pop import make_scn
        return make_scn(args, seed)
    if base == "human":  # M7 human-like opponent fitted on real hand histories, "human[:<model.json>]"
        from poker.agents.humanlike import HumanLikeAgent
        return HumanLikeAgent(seed, args or "results/humanlike_pluribus_pros.json")
    if base == "w2":  # W2 targeted attacker, "w2:<barrel>[:k=v,...]" (poker/agents/w2_attackers.py)
        from poker.agents.w2_attackers import ATTACKERS
        kind, _, kv = args.partition(":")
        return ATTACKERS[kind](seed, **_kv(kv)) if kv else ATTACKERS[kind](seed)
    if base == "w4guard":  # W4 guarded broad learned table (poker/agents/w4_learned.py), "w4guard[:<session>]"
        from poker.agents.w4_learned import GuardedBroadAgent
        return GuardedBroadAgent(seed, session=args or "default")
    if base == "w4fair2":  # W4 fair oracle from the opponent's pre-hand state (poker/agents/w4_bank.py)
        from poker.agents.w4_bank import FairOracleV2
        return FairOracleV2(seed)
    if base == "w4pop2":  # population oracle averaging start-of-hand draws, "w4pop2:<field>"
        from poker.agents.w4_bank import PopulationOracleV2
        return PopulationOracleV2(seed, population=args)
    if base == "w4bank":  # W4 bank-selected oracle, "w4bank[:k=v,...]" (poker/agents/w4_bank.py)
        from poker.agents.w4_bank import BankOracleAgent
        return BankOracleAgent(seed, **{k: (float(v) if k == "floor" else int(v)) for k, v in _kv(args).items()}) if args \
            else BankOracleAgent(seed)
    if base == "w4pop":  # W4 population-known oracle, "w4pop:<field>" (field from research/w1_play.W1_FIELDS)
        from poker.agents.w4_fair import PopulationOracleAgent
        return PopulationOracleAgent(seed, population=args)
    if base == "w4fair":  # W4 fair information oracle: posterior from exact opponent programs, no hidden cards
        from poker.agents.w4_fair import FairOracleAgent
        node, _, kv = args.partition(":")
        return FairOracleAgent(seed, node=node or "post_facing", **{k: (int(v) if k in ("reps", "joint") else v) for k, v in _kv(kv).items()}) if kv \
            else FairOracleAgent(seed, node=node or "post_facing")
    if base == "w3info":  # W3 information oracle: L1.1's rules with equity vs true opponent cards (diagnostic only)
        from poker.agents.w3_oracle import InfoOracleAgent
        return InfoOracleAgent(seed, node=args)
    if base == "w3swap":  # W3 policy-swap oracle: L1.1 with SNG-T1-icm at one node (diagnostic only)
        from poker.agents.w3_swap import SwapAgent
        return SwapAgent(seed, node=args)
    if base == "t1swap":  # T1 attribution: SNG-T1-icm with L1.1 at one node (diagnostic only)
        from poker.agents.t1_swap import T1SwapAgent
        return T1SwapAgent(seed, node=args)
    if base == "e1b_hu_sc":  # candidate C3: stack-aware response to a pre-flop shove (ICM, push/fold range prior)
        from poker.agents.l1_shovecall import ShoveCallAgent
        return ShoveCallAgent(seed, scale=float(args) if args else 1.0)
    if base == "e1b_hu_ar":  # candidate P1: opponent-conditioned post-flop shove ranges on top of L1.1
        from poker.agents.l1_allinrange import AllinRangeAgent
        return AllinRangeAgent(seed, min_size=float(args) if args else 0.0)
    if base == "e1b_hu_f1":  # candidate F1 (milestone 5): short-stack first-in shove-or-fold on top of L1.1
        from poker.agents.l1_firstin import DEFAULT_MAX_BB, DEFAULT_SCALE, FirstInShoveAgent
        xs = args.split(":") if args else []
        return FirstInShoveAgent(seed, max_bb=float(xs[0]) if xs else DEFAULT_MAX_BB,
                                 scale=float(xs[1]) if len(xs) > 1 else DEFAULT_SCALE)
    if base == "e1b_hu_mix":  # sizing policy 2: two sizes, fixed hand-independent mix
        from poker.agents.l1_sizing import MixedSizingAgent
        return MixedSizingAgent(seed)
    if base == "e1b_hu_opp":  # sizing policy 3: reference sizes only vs read non-observant opponents
        from poker.agents.l1_sizing import OpponentSizingAgent
        return OpponentSizingAgent(seed)
    if base == "e1b_hu_bal":  # balanced-sizing candidate: the reference with one bet size for value and bluffs
        from poker.agents.l1_sizing import BalancedSizingAgent
        return BalancedSizingAgent(seed, size=float(args) if args else 0.75)
    if base in ("e1a_hu", "e1b_hu"):  # Level 1 reference (E1-B + heads-up seat fix) and the fix alone
        from poker.agents.e1b_hu import E1BHUAgent, HUFixAgent
        return {"e1a_hu": HUFixAgent, "e1b_hu": E1BHUAgent}[base](seed)
    if base == "e1b_hu_sit":  # Level 1 step 2A: the reference reading the situation object
        from poker.agents.situated import SituatedE1BHUAgent
        return SituatedE1BHUAgent(seed, on_error=args or "fallback")
    if base == "e1b":  # "e1b:<uniform|conf>,<delta>" E1-B post-flop calling diagnostic arms
        from poker.agents.e1b import E1BAgent
        mode, _, delta = args.partition(",")
        return E1BAgent(seed, mode=mode or "conf", delta=float(delta or 0.10))
    if base == "fullhouse":  # Fullhouse Bot v17 (external MIT checkout, FULLHOUSE_DIR); F0 reproduction
        from poker.agents.fullhouse import FullhouseAgent
        return FullhouseAgent(seed)
    if base == "style":
        return GenomeAgent(seed, STARTING_STYLES[args])
    if base == "genome":
        return GenomeAgent(seed, {**STARTING_STYLES["mathematical"], **_kv(args)})
    if args:
        if base == "mathematical":
            return MathematicalAgent(seed, params=_kv(args))
        if base in ("icm0", "icm0_chips"):
            return _icm0(seed, "icm" if base == "icm0" else "chips", _kv(args))
        if base == "mathematical_frozen":
            return MathematicalAgent(seed, adapt=False, params=_kv(args))
        raise ValueError(f"{base} takes no parameters")
    return REGISTRY[base](seed)
