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
    if base == "cold":  # "cold[:<delta>]" E2-A cold-start agent (table-shrunk model + bluff-evidence calls)
        from poker.agents.coldstart import ColdStartAgent
        d, _, mode = args.partition(",")
        return ColdStartAgent(seed, delta=float(d or 0.4), asym=(mode == "asym"))
    if base == "weak":  # "weak:<station|passive|lag|fitfold|beginner>" Weak Player League profiles
        from poker.agents.weak_league import make_weak
        return make_weak(args, seed)
    if base in ("e1a_hu", "icm0_hu", "e1b_hu", "e1c"):  # E1-C and its parts (heads-up seat fix, ICM0, E1-B)
        from poker.agents.e1c import E1BHUAgent, E1CAgent, HUFixAgent, _ICM0HU
        if base == "icm0_hu" and args:  # "icm0_hu:push_bb=0,commit=9" ICM0 ablations (diagnostics only)
            return _ICM0HU(seed, params=_kv(args))
        return {"e1a_hu": HUFixAgent, "icm0_hu": _ICM0HU, "e1b_hu": E1BHUAgent, "e1c": E1CAgent}[base](seed)
    if base == "cfr_hu":  # "cfr_hu:<pushfold|limp|minraise|reshove>[,max_bb]" heads-up short-stack CFR preflop
        from poker.agents.cfr_hu import CFRHUAgent
        stage, _, mx = (args or "pushfold").partition(",")
        return CFRHUAgent(seed, stage=stage, max_bb=float(mx or 20))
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
