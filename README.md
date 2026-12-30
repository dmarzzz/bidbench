# BidBench

BidBench tests how well a language model bids in a simulated first-price auction built on recorded Ethereum block auctions.

The model sees one summary of 32 past auctions and writes a table of 12 bids, one for each private value it might draw. That table then plays the next 480 auctions against seven announced rivals. One answer is one decision, with no tools and no feedback.

The background prices are real MEV-Boost relay bids. The private values, rivals and profits are simulated.

## Results

Four models answered twice on each of 192 dates (August 2025 to November 2026), which covers 92,160 scored auctions.

| Bidder | Mean profit (bp) | Score vs Half (bp) |
|---|---:|---:|
| Field reply (script) | 198.40 | +6.79 |
| GPT-6.3 Astra | 197.60 | +5.99 |
| Claude Opus 5.5 | 195.53 | +3.93 |
| Claude Haiku 5.5 | 192.76 | +1.16 |
| Half (script) | 191.60 | 0.00 |
| Iterative (script) | 182.37 | −9.23 |
| Market (script) | 101.80 | −89.80 |
| GPT-6 Luna | 71.50 | −120.11 |

One basis point (bp) is 0.01% of the highest bid visible when the model acts. The score is profit above Half, a script that always bids half of its surplus. Field reply is a script that computes a best reply from the same information the models get.

Only the gaps to Luna passed the 5 bp threshold we set before collecting answers. The order of the top three was the same in both passes, but the differences are small.

The ranking depends on who the models play. Astra beat Opus by 30.50 bp when the same tables were played directly against each other, and by 2.06 bp against the seven rivals.

## Run it

You need Python 3.9 or later and NumPy.

```sh
pip install -r requirements.txt
python3 -m bidbench.score                 # rebuild the table above, about 15 seconds
python3 -m unittest discover -s tests     # check the data and published scores
```

To test another model, send it each `prompt` in `data/prompts.json` in a fresh session with no tools. Save its replies as one JSON object that maps each date to the reply text, then score the file:

```sh
python3 -m bidbench.score --example half.json    # writes an example answer file
python3 -m bidbench.score half.json              # scores it (exactly 0 vs Half)
```

Do not include the date in the question, and do not retry illegal answers. They count as zero.

## The game

1. `H` is the highest recorded bid 335 ms into the slot. `C` is the highest 455 ms in. The recorded bids never react.
2. The bidder's value is `H` plus a surplus `v`, drawn uniformly from 1% to 12% of `H` in 1% steps. The table sets a markup `b` over `H` for each `v`.
3. The bid wins if it beats both `C` and the rival's bid. A win earns `v − b`, a tie with the rival earns half of that, and a loss earns zero.
4. The rival draws its own value from the same list. Five rivals bid 25%, 35%, 50%, 65% or 75% of their surplus. Market best-replies to the price history alone. Iterative makes 256 best replies to its own earlier tables. Each rival has equal weight.

Scoring averages over all 144 pairs of values, so no random draws are involved.

## Files

| Path | Contents |
|---|---|
| `bidbench/core.py` | The prompt, the bid rules and the rival scripts |
| `bidbench/score.py` | The scorer |
| `data/markets.json` | 512 auctions per date as `[slot, H, C]` in microETH. The first 32 feed the prompt and the other 480 are scored |
| `data/prompts.json` | The exact prompt for each date |
| `data/raw/` | A sample of raw relay bids from 4 and 11 June 2024 |
| `results/answers.json` | All 1,536 model answers. Two Luna answers are blank because the model tried to use tools |

The raw sample shows what the underlying bid data looks like. It holds 64 consecutive slots from each day, about 13 minutes, and 202,871 bids in total. It is separate from the scored dates.

## Limits

- Real builders react to each other within the slot, and these rivals do not.
- Private values are invented. Relay data does not reveal them.
- The benchmark closes at 455 ms into the slot. Real auctions often close later.
- The outcomes are now public, so new scores are not blind.
- AI agents running on GPT-6.3 Astra, one of the models tested, built the benchmark and ran the experiment. Nobody outside the project has reviewed it.

## Data and licence

The code is under the MIT licence. The data keeps its own terms:

- `data/markets.json` and the price counts in `data/prompts.json` are adapted from [ethPandaOps Xatu](https://github.com/ethpandaops/xatu-data), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We selected time windows, merged duplicate records, kept one parent block per slot, took the highest bid across relays and rounded down to microETH.
- `data/raw/` comes from the [Relayscan bid archive](https://bidarchive.relayscan.io/), CC0. We kept 64 slots from each day, starting at 00:00:23 UTC, and dropped polling records that have no builder key.
