"""P7 follow-up diagnostics (user, 22 Dec 12:41): explain the first batch's findings well enough to design clean
experiments. Diagnostics only: nothing here changes L1.1 or feeds anything into decisions.

    equity.py       stated equity vs precise equity on the agent's OWN modelled ranges vs equity against the
                    opponents' ACTUAL holdings; separates Monte Carlo error, model (range) error and threshold error
    openfold.py     short-stack open-then-fold: frequency, realised EV of the open line, shove / fold counterfactuals
    sizing.py       bluff share across ALL post-flop bets per size bucket, beside the showdown-only sample
    instability.py  the real agent re-decides identical information states many times: flip rate, own-model regret
    adaptation.py   same opponent, same tournament clock and cards: changing opponent vs its fixed twin (DiD)

    python -m selfplay investigate {equity,openfold,sizing,instability,adaptation} RUN_DIR [...]
"""
