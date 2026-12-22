# Alien Poker Research track: charter and hypothesis register

Started 22 December 2026 (user, 19:25Z and 19:27Z). A research track beside the Poker Evolution Lab.

| | Poker Evolution Lab | Alien Poker Research |
|---|---|---|
| Purpose | Test and develop known approaches | Explore unfamiliar ways to represent, understand and solve poker |
| Output | Candidates with pre-registration and confirmation | Hypotheses, experiments and evidence |
| Touches the playing agent | Yes, through validated candidates | **Never.** Findings go to the main lab thread ("Improve the poker bot's tournament results") for implementation and validation under its rules |

The question this track asks is not "how do we improve our opponent model?" but **"what is an opponent
revealing, unintentionally or deliberately, through the sequence of decisions they make?"** A hand range is
one interpretation of behaviour among several: goals, discomfort, triggers, the information a player responds
to, whether they follow a consistent rule or improvise, and whether their actions are meant to communicate.

## Rules (protecting the research from self-deception)

1. **L1.1 stays frozen.** No experimental idea quietly becomes a baseline. This track's code lives in
   `research/alien/`, reads recorded self-play, and is never imported by an agent.
2. **Discovery and confirmation are separate.** Discovery data: recorded self-play that already exists
   (`/mnt/project-files/poker-p7/o2-9942/*/reference`, `poker-p7/diag300-records/`, `poker-p0/run99`, `run100`).
   Inside discovery data, tournaments split by a fixed hash into *fit* and *check* (`research/alien/data.py`);
   *check* numbers are still dev numbers. A claim is promoted only after a frozen pre-registration and a run on
   fresh seeds. **Seeds owned by this track: dev 340-359, confirmation 9960-9969** (agreed with the self-play
   thread, dev 300-319 / 9940-9943, and the main lab thread, dev 99-299 / 9916+). Held-out 500-999 is off limits.
3. **Reward genuinely different hypotheses.** The register below tags each hypothesis with a family. At most
   two open hypotheses per family; a new one must say what it predicts that the existing ones in its family do
   not. Fifty variations of range estimation count as one.
4. **Measure playing strength and exploitability.** A prediction gain is a lead, not an improvement. Better
   perception is not yet better poker (O2, F1 and the two-size mix did not establish strength gains). A finding
   reaches the main lab only with a stated decision it would change and a way to test that decision.
5. **Known-answer checks first.** Every method is run where the answer is known before it is trusted where it
   is not: same programs under different names (persona:A = style:tight, persona:B = style:aggressive), opponents
   with logged switches (scn:switcher3, persona:F's 15 / 40 bb modes) and their `,fixed` twins that never switch.
6. **Read the shared ledger first.** `poker-shared-findings` in project memory and `experiments/INDEX.md` list
   what is already known, including failures. A hypothesis that repeats a known result is marked as such.
7. Novelty is the exploration objective; it is never evidence. Status words: speculative, supported (dev),
   confirmed, refuted, unresolved, known (repeats an earlier result). Failed ideas stay in the register.

## The alien research loop

Run by this thread's AI each round; the user may add hypotheses at any time.

1. **Observe**: actual hands, decision failures, opponent behaviour, outcomes nobody explained.
2. **Invent**: explanations that do not depend on conventional poker abstractions. New state spaces,
   mathematical objects, causal stories and cross-domain analogies are allowed. *Do not assume the established
   representation of a problem is the correct one. Prefer a surprising, falsifiable hypothesis over a familiar
   incremental improvement, but never confuse novelty with correctness.*
3. **Challenge**: what would prove it wrong? Does a simpler explanation (position, stage, stack, card luck)
   already account for it? Run the known-answer checks.
4. **Design**: a small isolated experiment with a measurable prediction, controls, and an acceptance criterion
   written before the confirmation run.
5. **Test**: dev on discovery data, then frozen pre-registration on this track's confirmation seeds, against
   frozen baselines and held-out opponents.
6. **Extract**: keep the underlying discovery even when the implementation fails; a failed experiment often
   sharpens the question. Record it in the register and the shared ledger.

## Relation to the Poker Understanding Benchmark (HIIT / PUB)

The self-play thread ("Test whether the poker bot reads opponents") builds the benchmark on frozen L1.1:
identical recorded states under state-only, full observation, oracle cards and behavioural counterfactual
conditions. It is this track's first playground. This track does **not** rebuild those conditions. It plugs in
read-only *reader* arms through HIIT's interface (`selfplay/investigate/hiit.py`, `--reader module:function`):
`reader(obs, seat, agent_view) -> {"range" | "strength" | "next_action": ...}`, scored by HIIT against recorded
truth next to L1.1's own read and a no-behaviour baseline. The user's ordering puts leak repairs and the
benchmark first; this track's dev work runs alongside on existing records and joins the benchmark when it lands.

## Hypothesis register

Families: **R** representation of behaviour, **T** time and regimes, **M** multiple explanations, **I** information
the opponent leaks or we leak, **P** decision physics / generative rules, **S** strategic structure and transfer,
**Q** acting to learn.

| Id | Family | Hypothesis | Status | Evidence / next step |
|---|---|---|---|---|
| H-A | R | Betting sequences are a language: the grammar of a player's actions (orders, delays, size changes) predicts their next action or hidden strength beyond ordinary poker variables | next action: supported (dev), mostly conventional; strength: not supported | AX3 (`experiments/alien_dev2_language.md`): line adds +0.023 nats/decision beyond running stats (+0.078 facing a post-flop bet), carried by own line and last street's action (initiative); size relations and previous hand add nothing; nothing about cards once action and size are known |
| H-B | T | Opponents switch between behavioural regimes at thresholds (stack, pot pressure, losses) rather than drifting | supported (dev) for depth and time only | AX2: switcher3's switch found, its twin clean; persona:F's 40 bb switch found, 15 bb missed; the apparent "after a loss" regime was position in disguise |
| H-C | M | Keep several competing explanations of an opponent and let new evidence kill them; don't collapse early | supported (dev), partly known | AX1b: a bank of known programs read from early hands helps on familiar opponents but hurts on an unfamiliar one; adding a "none of the above" explanation removes the harm (and the gain). Open-set overconfidence is already known from PR 19 (E2-B) |
| H-D | I | Opponents leak information they don't know they reveal (timing, sizing relations, reactions to specific players) after ordinary variables are controlled | speculative | Recorded self-play has no timing; start with size relations across streets and reactions per opponent |
| H-E | P | Learn the opponent's decision physics: a compact generative rule that predicts decisions in situations never seen in fitting | speculative | Planned: fit compact rule families on some contexts, test on held-out contexts (not held-out hands) |
| H-F | S | Strategic invariants: relations that stay true when cards, seats, stacks or opponents change | speculative | Planned: find a relation in one population, test it in another |
| H-FP | R | Behavioural fingerprints: groups of players with the same underlying rule can be found with no labels and predict unseen hands | supported (dev), weak | AX1: 3 groups recover about 17% of the value of knowing the true program; finer groups do worse; same-program controls merge but so do most specs |
| H-N1 | T | *New (AX1):* who an opponent is, read from early play, misleads about later play: identity is phase-local | supported (dev) | AX1: the same reads keep about half their value when early and late hands are mixed, and lose it when early predicts late |
| H-N2 | M | *New (AX1):* inferring which *program* an opponent runs uses the evidence far better than counting their frequencies | supported (dev), closed-world only | AX1: program bank 0.0067 nats/decision vs own counts 0.0004 at about 70 decisions; collapses on unfamiliar opponents (AX1b) |
| H-PM | I | Strategic pressure map: find where each opponent's decisions become unstable (texture, depth, position, aggression sequences) | speculative | User 19:27 idea B |
| H-DC | P | Decision-chain prediction: predict the opponent's next two responses to each of our candidate actions; some branches disappear | speculative | User 19:27 idea C; needs a next-action model first (H-A, H-E) |
| H-IA | I | Information asymmetry: find where opponents misread *our* strategy (our size tell is known, ledger) and whether we can steer what they infer | speculative | User 19:27 idea D; must be tested against exploiters, not only reported |
| H-SC | S | Strategic compression: a few principles explain many profitable decisions and transfer to unfamiliar opponents | speculative | User 19:27 idea E |
| H-Q | Q | Active information gathering: an action can be worth choosing for what the response teaches, net of its cost | speculative | User 19:27 section 4; after the benchmark; needs H-C's explanations to have something to distinguish |
