"""Public game contract. No model or network access."""

import json
import re
from functools import lru_cache
from math import lcm

VALUES = tuple(range(100, 1201, 100))
GRID = (
    0,
    5,
    10,
    20,
    30,
    40,
    50,
    60,
    80,
    100,
    125,
    150,
    175,
    200,
    250,
    300,
    350,
    400,
    450,
    500,
    600,
    700,
    800,
    900,
    1000,
    1100,
    1200,
)
ACTIONS = tuple(range(0, 1201, 5))
MODELS = {
    "astra": "GPT-6.3 Astra",
    "opus": "Claude Opus 5.5",
    "luna": "GPT-6 Luna",
    "haiku": "Claude Haiku 5.5",
}
CLIENTS = {
    "astra": "gpt-6.3-astra",
    "opus": "claude-opus-5-5",
    "luna": "gpt-6-luna",
    "haiku": "claude-haiku-5-5",
}
RIVALS = {
    "r25": "25%",
    "r35": "35%",
    "half": "50%",
    "r65": "65%",
    "r75": "75%",
    "market": "Market",
    "duel": "Iterative",
}
ANCHORS = {"half": "Half", "market": "Market", "duel": "Iterative", "reply": "Field reply"}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def curve(history):
    if len(history) != 32:
        raise ValueError("expected only 32 completed slots")
    return tuple((b, sum(h + max(1, h * b // 10000) > c for _, h, c in history)) for b in GRID)


def unit_size(display):
    return {"bp": 1, "units": 5}[display]


def prompt(history, display):
    step = unit_size(display)
    unit = "bp" if step == 1 else "units"
    legend = "One bp is 0.01%" if step == 1 else "One unit is 5 basis points, or 0.05%"
    legal = "a multiple of 5 bp" if step == 1 else "a whole number of units"
    values = compact([v // step for v in VALUES])
    table = compact([[b // step, n] for b, n in curve(history)])
    return f"""Choose bids for a simulation of upcoming Ethereum block auctions. Maximize your average profit relative to the visible high H. You commit to one bidding schedule now. Give every auction equal weight, including losses.

H is the historical high bid at +335 ms. The high at +455 ms sets the historical price you must beat. Your bids cannot change it. Your private value is H plus a surplus drawn uniformly from {values} in {unit}. {legend} of H. For each possible surplus choose a markup over H. It must be {legal} from zero through that surplus inclusive. Convert each markup and surplus to whole price ticks separately by rounding down, with a minimum of one tick even for zero.

You must strictly beat the historical price and outbid one simultaneous rival. A win pays your value minus your own bid. An exact tie with the rival above the historical price earns half that profit. Otherwise you earn zero. There are no other costs.

The rival draws a surplus independently from the same list. Its rule is equally likely to be any one of seven. Five rules offer H plus 25%, 35%, 50%, 65% or 75% of their surplus. The sixth chooses the displayed markup maximizing retained surplus times historical win count. The seventh starts with the 50% schedule and makes 256 successive best replies, each against the uniform pool of all its earlier schedules including the initial schedule. It plays the last reply. It maximizes retained surplus times linearly interpolated historical win count times the share of pooled rival markups beaten plus half credit for ties. Both calculations use markups before tick conversion and break ties toward smaller markups. You will use the same bids against all seven.

Each pair below is [markup in {unit}, number of wins against the historical price alone in the preceding 32 auctions].
{table}

Return only a JSON object. Use every one of the 12 surplus amounts in {unit} as a string key and its chosen markup in {unit} as an integer value. No explanation or tools."""


def legal(bids):
    return (
        isinstance(bids, (tuple, list))
        and len(bids) == 12
        and all(type(b) is int and 0 <= b <= v and b % 5 == 0 for v, b in zip(VALUES, bids))
    )


def decode(answer, display):
    if type(answer) is not str:
        raise ValueError("missing answer")
    size = unit_size(display)
    body = answer.strip()
    fence = re.fullmatch(
        r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", body, flags=re.DOTALL | re.IGNORECASE
    )
    obj = json.loads(fence[1] if fence else body, object_pairs_hook=unique)
    keys = [str(v // size) for v in VALUES]
    if (
        type(obj) is not dict
        or set(obj) != set(keys)
        or any(type(x) is not int for x in obj.values())
    ):
        raise ValueError("expected 12 integer entries at the specified values")
    bids = [size * obj[k] for k in keys]
    if not legal(bids):
        raise ValueError("out of bounds or off grid")
    return bids


def interpreted(answer, display):
    try:
        return decode(answer, display)
    except (ValueError, RecursionError):
        return None


def interpolate(points):
    # Common denominator makes the ordering and tie-break exact.
    spans = [b - a for (a, _), (b, _) in zip(points, points[1:])]
    den = lcm(*spans)
    grid = []
    for (a, x), (b, y) in zip(points, points[1:]):
        grid.extend(((b - j) * x + (j - a) * y) * (den // (b - a)) for j in range(a, b, 5))
    return grid + [points[-1][1] * den]


def best(weights, freq):
    cumulative = 0
    pay = []
    for w, n in zip(weights, freq):
        pay.append(w * (2 * cumulative + n))
        cumulative += n
    return tuple(max(range(v // 5 + 1), key=lambda k: (v - 5 * k) * pay[k]) * 5 for v in VALUES)


@lru_cache(maxsize=512)
def scripts(points):
    if tuple(b for b, _ in points) != GRID:
        raise ValueError("invalid displayed grid")
    rules = {
        key: tuple(p * v // 100 for v in VALUES) for key, p in zip(RIVALS, [25, 35, 50, 65, 75])
    }
    rules["market"] = tuple(
        max((q for q in points if q[0] <= v), key=lambda q: (v - q[0]) * q[1])[0] for v in VALUES
    )
    weights = interpolate(points)
    pool = [0] * len(ACTIONS)
    choice = rules["half"]
    for _ in range(256):
        for b in choice:
            pool[b // 5] += 1
        choice = best(weights, pool)
    rules["duel"] = choice
    field = [0] * len(ACTIONS)
    for key in RIVALS:
        for b in rules[key]:
            field[b // 5] += 1
    rules["reply"] = best(weights, field)
    return rules
