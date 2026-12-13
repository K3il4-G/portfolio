"""Part 2, step 1: simulate a B2B company's marketing funnel with KNOWN truth.

Why simulated data: to judge a measurement method you need to know the right
answer. Public datasets never tell you how many sales an ad *really* caused.
Here the simulation does, so every method can be scored against the truth.

The fictional company
---------------------
* Sells software to businesses. 40,000 target accounts (companies) on its
  list, 104 weeks of data (Jan 2024 - Dec 2025).
* Two AWARENESS channels show ads to the target accounts:
    LinkedIn Ads   - expensive impressions (CPM $38), seen by decision makers
    Display        - cheap banner impressions (CPM $6)
  Spend goes on and off in flights, as real budgets do.
* Each channel keeps its own randomized HOLDOUT: 15% of accounts are never
  shown that channel's ads. The two holdouts are drawn independently.
* Demand-capture channels: Organic Search, Paid Search, Direct, Referral,
  Organic Social, plus Email and Webinars once an account is a lead.

How buying works (the hidden "truth")
-------------------------------------
1. Companies enter a buying window ("in-market") at random, by season and
   size, and leave it after ~10 weeks. Ads do NOT create the need.
2. While in-market, each week the company may visit our website. Ads raise
   that chance: they put us on the shortlist. Their effect builds up with
   repeated impressions, fades over weeks (adstock) and saturates.
       LinkedIn: strong effect.   Display: weak effect.
3. A visit while in-market can become a lead (demo request); leads get
   emails and webinar invites; sales turns leads into opportunities.
4. Ad clicks happen too, mostly from people who are NOT buying. That is
   what makes click-based attribution misleading.

Truth is measured by re-running the exact same world (same random numbers)
with a channel switched off: the difference is what the channel caused.

Outputs (data/):
  accounts.csv   one row per account: segment, holdout flags, outcome
  touches.csv    every website visit / email / webinar of every account,
                 with flags for ad impressions seen in the prior 4 weeks
  weekly.csv     spend, impressions, visits and opportunities per week
  truth.csv      true incremental opportunities and pipeline per channel
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
DATA.mkdir(exist_ok=True)

SEED = 2024
N_ACCOUNTS = 40_000
N_WEEKS = 104
START = pd.Timestamp("2024-01-01")  # a Monday

SIZES = ["SMB", "Mid-market", "Enterprise"]
SIZE_SHARE = [0.55, 0.33, 0.12]
INDUSTRIES = ["Software", "Financial services", "Healthcare", "Manufacturing", "Retail"]

# --- Awareness channels ----------------------------------------------------
CPM = {"li": 38.0, "dp": 6.0}            # cost per 1,000 impressions
CTR = {"li": 0.0012, "dp": 0.00015}       # click-through rate per impression
DECAY = {"li": 0.75, "dp": 0.60}         # adstock carry-over per week
SAT_K = {"li": 20.0, "dp": 60.0}         # impressions-in-memory for 63% of max effect
LIFT_INMARKET = {"li": 0.70, "dp": 0.15}  # max relative lift in weekly visit chance
LIFT_BACKGROUND = {"li": 0.30, "dp": 0.10}
HOLDOUT_SHARE = 0.15

# --- Funnel ------------------------------------------------------------------
P_ENTER = np.array([0.0018, 0.0024, 0.0030])   # weekly chance to start a buying window
P_EXIT = 0.10                                   # weekly chance the window closes
P_VISIT_INMARKET = 0.06
P_VISIT_BACKGROUND = 0.008
P_LEAD = {"in": np.array([0.30, 0.28, 0.25]), "out": 0.012}
P_OPP = {"in": 0.25, "out": 0.004}
P_EMAIL, P_WEBINAR = 0.35, 0.04
DEAL_MEDIAN = np.array([9_000, 28_000, 85_000])

ORGANIC_CHANNELS = ["Organic Search", "Paid Search", "Direct", "Referral", "Organic Social"]
ORGANIC_WEIGHTS = np.array([0.34, 0.24, 0.16, 0.12, 0.06])
# Brand awareness shifts *how* people arrive: more typed-in / brand-searched visits
AWARE_SHIFT = {"li": np.array([0.3, 0.0, 1.0, 0.0, 0.0]), "dp": np.array([0.05, 0.0, 0.2, 0.0, 0.0])}


def spend_plan(rng: np.random.Generator) -> pd.DataFrame:
    """Weekly budget in flights: LinkedIn changes every 4 weeks, Display every 6."""
    li_levels = rng.choice([0, 0, 5_000, 8_000, 12_000], size=N_WEEKS // 4 + 1)
    dp_levels = rng.choice([0, 3_000, 5_000, 7_000], size=N_WEEKS // 6 + 1)
    weeks = np.arange(N_WEEKS)
    return pd.DataFrame({
        "week": weeks,
        "week_start": START + pd.to_timedelta(weeks * 7, unit="D"),
        "li_spend": li_levels[weeks // 4].astype(float),
        "dp_spend": dp_levels[weeks // 6].astype(float),
    })


def season(week: int) -> float:
    """Buying-window seasonality: slower summer, near-stop in late December."""
    wk = week % 52
    m = 1 + 0.15 * np.sin(2 * np.pi * (wk - 10) / 52)
    if 27 <= wk <= 34:
        m *= 0.85
    if wk >= 50:
        m *= 0.6
    return m


def make_accounts(rng: np.random.Generator) -> pd.DataFrame:
    size = rng.choice(3, size=N_ACCOUNTS, p=SIZE_SHARE)
    return pd.DataFrame({
        "account_id": np.arange(1, N_ACCOUNTS + 1),
        "size_idx": size,
        "size": np.array(SIZES)[size],
        "industry": rng.choice(INDUSTRIES, size=N_ACCOUNTS),
        # People per account who can see ads: bigger companies, more viewers
        "reach_weight": np.array([0.6, 1.2, 2.0])[size] * rng.gamma(4, 0.25, N_ACCOUNTS),
        "li_holdout": rng.random(N_ACCOUNTS) < HOLDOUT_SHARE,
        "dp_holdout": rng.random(N_ACCOUNTS) < HOLDOUT_SHARE,
    })


def simulate(acc: pd.DataFrame, plan: pd.DataFrame, li_on=True, dp_on=True, record=False, seed=SEED):
    """Run the world week by week. Each random draw comes from its own stream
    (seeded by week and purpose), so switching a channel off changes only what
    that channel touches: the counterfactual runs share every other coin flip."""
    n = len(acc)
    size = acc.size_idx.to_numpy()
    reach = acc.reach_weight.to_numpy()
    target = {"li": ~acc.li_holdout.to_numpy(), "dp": ~acc.dp_holdout.to_numpy()}
    on = {"li": li_on, "dp": dp_on}

    in_mkt = np.zeros(n, bool)
    done = np.zeros(n, bool)          # opportunity created -> journey ends
    lead_week = np.full(n, -1)
    lead_in_mkt = np.zeros(n, bool)
    lead_channel = np.full(n, "", dtype=object)
    opp_week = np.full(n, -1)
    adstock = {"li": np.zeros(n), "dp": np.zeros(n)}
    seen_week = {"li": np.full(n, -99), "dp": np.full(n, -99)}   # last week with impressions
    imp_total = {"li": np.zeros(n), "dp": np.zeros(n)}

    deal = DEAL_MEDIAN[size] * np.exp(np.random.default_rng([seed, 999]).normal(0, 0.5, n))
    touches, weekly = [], []

    for t in range(N_WEEKS):
        r = lambda purpose: np.random.default_rng([seed, t, purpose])

        # 1. Buying windows open and close (independent of ads)
        enter = r(1).random(n) < P_ENTER[size] * season(t)
        leave = r(2).random(n) < P_EXIT
        in_mkt = np.where(in_mkt, ~leave, enter)

        # 2. Ad impressions -> adstock -> saturating awareness effect
        sat, clicks, imps = {}, {}, {}
        for ch, purpose in (("li", 3), ("dp", 4)):
            spend = plan.at[t, f"{ch}_spend"] if on[ch] else 0.0
            served = spend / CPM[ch] * 1000
            weight = reach * target[ch] * ~done
            lam = served * weight / max(weight.sum(), 1e-9)
            imps[ch] = r(purpose).poisson(lam) if served > 0 else np.zeros(n, int)
            clicks[ch] = r(purpose + 10).binomial(imps[ch], CTR[ch]) > 0
            adstock[ch] = adstock[ch] * DECAY[ch] + imps[ch]
            sat[ch] = 1 - np.exp(-adstock[ch] / SAT_K[ch])
            seen_week[ch] = np.where(imps[ch] > 0, t, seen_week[ch])
            imp_total[ch] += imps[ch]

        # 3. Organic / search / direct visits; ads raise the chance
        active = ~done
        p_visit = np.where(
            in_mkt,
            P_VISIT_INMARKET * (1 + LIFT_INMARKET["li"] * sat["li"] + LIFT_INMARKET["dp"] * sat["dp"]),
            P_VISIT_BACKGROUND * (1 + LIFT_BACKGROUND["li"] * sat["li"] + LIFT_BACKGROUND["dp"] * sat["dp"]),
        )
        visit = active & (r(5).random(n) < p_visit)
        w = ORGANIC_WEIGHTS * (1 + np.outer(sat["li"], AWARE_SHIFT["li"]) + np.outer(sat["dp"], AWARE_SHIFT["dp"]))
        cum = np.cumsum(w / w.sum(axis=1, keepdims=True), axis=1)
        ch_idx = (r(6).random(n)[:, None] > cum).sum(axis=1).clip(max=len(ORGANIC_CHANNELS) - 1)
        organic_ch = np.array(ORGANIC_CHANNELS)[ch_idx]

        li_click = active & clicks["li"]
        dp_click = active & clicks["dp"]
        any_visit = visit | li_click | dp_click

        # 4. Leads: a visit while in-market can turn into a demo request
        p_lead = np.where(in_mkt, P_LEAD["in"][size], P_LEAD["out"])
        new_lead = any_visit & (lead_week < 0) & (r(7).random(n) < p_lead)
        # The visit that produced the lead: organic visit first, else the ad click
        src = np.where(visit, organic_ch, np.where(li_click, "LinkedIn Ads", "Display"))
        lead_channel = np.where(new_lead, src, lead_channel)
        lead_in_mkt = np.where(new_lead, in_mkt, lead_in_mkt)
        lead_week = np.where(new_lead, t, lead_week)

        # 5. Nurture touches for existing leads
        is_lead = active & (lead_week >= 0) & (lead_week < t)
        email = is_lead & (r(8).random(n) < P_EMAIL)
        webinar = is_lead & (r(9).random(n) < P_WEBINAR)

        # 6. Sales qualifies leads into opportunities
        p_opp = np.where(in_mkt, P_OPP["in"], P_OPP["out"])
        new_opp = is_lead & (r(11).random(n) < p_opp)
        opp_week = np.where(new_opp, t, opp_week)

        if record:
            li4 = (t - seen_week["li"]) <= 4
            dp4 = (t - seen_week["dp"]) <= 4
            for mask, chan in ((visit, organic_ch), (li_click, "LinkedIn Ads"),
                               (dp_click, "Display"), (email, "Email"), (webinar, "Webinar")):
                idx = np.flatnonzero(mask)
                if len(idx):
                    touches.append(pd.DataFrame({
                        "account_id": idx + 1, "week": t,
                        "channel": chan[idx] if isinstance(chan, np.ndarray) else chan,
                        "li_seen_4w": li4[idx], "dp_seen_4w": dp4[idx],
                    }))
            li_t, dp_t = target["li"], target["dp"]
            weekly.append({
                "week": t,
                "li_impressions": int(imps["li"].sum()), "dp_impressions": int(imps["dp"].sum()),
                "li_clicks": int(li_click.sum()), "dp_clicks": int(dp_click.sum()),
                "visits_li_exposed": int((visit & li_t).sum()), "visits_li_holdout": int((visit & ~li_t).sum()),
                "visits_dp_exposed": int((visit & dp_t).sum()), "visits_dp_holdout": int((visit & ~dp_t).sum()),
                "accounts_in_market": int(in_mkt.sum()),
                "leads": int(new_lead.sum()), "opps": int(new_opp.sum()),
                "pipeline": float(deal[new_opp].sum()),
            })

        done = done | new_opp

    out = pd.DataFrame({
        "account_id": acc.account_id, "lead_week": lead_week, "lead_channel": lead_channel,
        "opp_week": opp_week, "opp_amount": np.where(opp_week >= 0, deal.round(0), 0.0),
        "li_impressions": imp_total["li"].astype(int), "dp_impressions": imp_total["dp"].astype(int),
    })
    if record:
        return out, pd.concat(touches, ignore_index=True), pd.DataFrame(weekly)
    return out


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    acc = make_accounts(rng)
    plan = spend_plan(rng)

    actual, touches, weekly = simulate(acc, plan, record=True)
    truth_rows = []
    for name, kw in (("LinkedIn Ads", {"li_on": False}), ("Display", {"dp_on": False}),
                     ("Both", {"li_on": False, "dp_on": False})):
        cf = simulate(acc, plan, **kw)
        truth_rows.append({
            "channel": name,
            "opps_actual": int((actual.opp_week >= 0).sum()),
            "opps_without_channel": int((cf.opp_week >= 0).sum()),
            "pipeline_actual": actual.opp_amount.sum(),
            "pipeline_without_channel": cf.opp_amount.sum(),
        })
    truth = pd.DataFrame(truth_rows)
    truth["incremental_opps"] = truth.opps_actual - truth.opps_without_channel
    truth["incremental_pipeline"] = truth.pipeline_actual - truth.pipeline_without_channel
    spend = {"LinkedIn Ads": plan.li_spend.sum(), "Display": plan.dp_spend.sum()}
    spend["Both"] = spend["LinkedIn Ads"] + spend["Display"]
    truth["spend"] = truth.channel.map(spend)

    accounts = acc.drop(columns=["size_idx", "reach_weight"]).merge(actual, on="account_id")
    weekly = plan.merge(weekly, on="week")

    accounts.to_csv(DATA / "accounts.csv", index=False)
    touches.to_csv(DATA / "touches.csv", index=False)
    weekly.to_csv(DATA / "weekly.csv", index=False)
    truth.to_csv(DATA / "truth.csv", index=False)

    opps = accounts.opp_week >= 0
    print(f"Accounts {len(accounts):,} | touches {len(touches):,} | leads {(accounts.lead_week >= 0).sum():,} "
          f"| opportunities {opps.sum():,} | pipeline ${accounts.opp_amount.sum():,.0f}")
    print(f"Spend: LinkedIn ${spend['LinkedIn Ads']:,.0f}  Display ${spend['Display']:,.0f}")
    print("\nTRUTH (what the ads really caused)")
    print(truth[["channel", "incremental_opps", "incremental_pipeline", "spend"]].to_string(index=False))
    for ch, col in (("LinkedIn", "li_holdout"), ("Display", "dp_holdout")):
        g = accounts.groupby(col).apply(lambda d: (d.opp_week >= 0).mean(), include_groups=False)
        print(f"{ch}: opp rate exposed {g[False]:.2%}  holdout {g[True]:.2%}")
    print("\nTouches by channel:\n", touches.channel.value_counts().to_string())
    print("\nLead source:\n", accounts.loc[accounts.lead_week >= 0, "lead_channel"].value_counts().to_string())
