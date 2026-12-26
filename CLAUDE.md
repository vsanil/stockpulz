## 📋 OPEN ITEMS — read first, tell the owner what is due

> Kept per the workspace rule. `due · what · waiting on · resolves how`.
> **Delete an item the moment it is done** — a stale list is worse than none.
>
> 💻 **NEW MACHINE? Read [`docs/HANDOFF.md`](docs/HANDOFF.md) FIRST.** Memory and the
> encrypted `.env` live in the PRIVATE repo `vsanil/claude-workspace`, not here — this
> repository is PUBLIC. Clone that, move the age key by hand once, and point
> `autoMemoryDirectory` at `claude-workspace/memory/stock-agent`.

| due | what | waiting on | resolves |
|---|---|---|---|
| **deferred** | **Rotate FIVE credentials** — PAT `ghp_vkMR…` (`admin:org`, widest blast radius), PAT `ghp_3MCR…`, cron-job.org key, Render key, and **`CRON_SECRET` LAST** (needs all 17 cron-job.org URLs updated, `#`→`%23`, or a morning delivery is lost to a silent 401). 🔕 **The owner WAIVED the 09-28 date on 2026-09-25: "dont worry about rotation". Do NOT re-raise it on a schedule — surface it only if a credential is exposed or the owner asks.** The standing trade is unchanged and known: a permanent credential in 18 places with nothing forcing a rotation. | OWNER | the owner re-opens it |
| ongoing | **Anthropic balance can still hit ZERO between spend alerts** — auto-reload is OFF by choice, and the $20/$35 alerts watch SPEND, not balance. Zero balance = `morning` produces no picks. Ran dry twice in two days (09-05, 09-07). | OWNER | top up, or enable auto-reload |
| **2026-12-28** | **First real mornings of the StockPulz keep-warm pair.** Both enabled 2026-12-25 on a SHORT window: `8474212` StockPulz-wake 06:55 ET daily, `7746621` StockPulz-keepalive every 15 min 07:00-09:45 ET **Mon-Fri** (warm to ~10:00). Not 7am-7pm: PiQValet's window went to ~17 h/day on 12-24 (~530 h/mo), so 12 h here would put the account at ~990 of 750 h; the short window projects ~689. **Do not widen it without shrinking another app's.** NOT yet proven: cron-job.org firing the wake itself, and a cold wake (the 12-25 manual dispatch found the app already warm). Check: a `keepwarm.yml` run near 06:55 ET, `7746621` still enabled, `/health` fast at ~09:30 ET. Numbers: `free-tier-ops/README.md` in the workspace folder. | CLAUDE | warm on a weekday morning → delete |
| **2026-12-28** | **Alert cooldowns between runs: confirm on a real trading day.** Fixed in `14f43fe` and proven on the real store across two processes (verify_storage run 51915706421), but no scheduled run has yet had an alert to suppress. Check Monday's `price_alerts` logs after ~11:00 ET: `[dedup] N live alert key(s) loaded` with N > 0, and `async broadcast → N users` (it counts MESSAGES) falling to 0-2 per run instead of the 4-13 seen 12-21/12-22. Any `::error title=Alert de-duplication degraded` means the store failed and repeats are back. | CLAUDE | both seen → delete |
| open | ⏳ **The Claude API retry path is UNPROVEN IN PRODUCTION.** `b168a31` (2026-10-01) makes a transient 529/429/connection failure retry Sonnet 3× then fall back to Haiku on the SAME task prompt, after one 529 cost both real users a full day of picks on 09-30. 34 tests, 7/7 mutations — but it has never run against a real outage. **Its first live exercise is the next 529: read the LOG BODY, not the green tick.** A line reading `transient, retrying in 20s` followed by a normal delivery is the confirming observation. | WATCH | that line in a passing morning run |
| open | Supabase read-retry **unconfirmed**. Needs `transient on attempt` in a *passing* `full_sweep` — a clean run proves nothing (5 of 8 prior runs had a disconnect). | WATCH | any future full_sweep log |

---

## Self-evolving rules

- After every session, if a new bug pattern, recurring mistake, or important constraint was discovered, add it to this file
- If a rule was repeatedly violated despite being listed, rewrite it more explicitly
- If a new API, library, or architectural decision was made, document it here so future sessions start with full context
- This file is the source of truth for how this project should be built — keep it current

## graphify

This project has a graphify knowledge graph at graphify-out/.

Rules:
- Before answering architecture or codebase questions, read graphify-out/GRAPH_REPORT.md for god nodes and community structure
- If graphify-out/wiki/index.md exists, navigate it instead of reading raw files
- For cross-module "how does X relate to Y" questions, prefer `graphify query "<question>"`, `graphify path "<A>" "<B>"`, or `graphify explain "<concept>"` over grep — these traverse the graph's EXTRACTED + INFERRED edges instead of scanning files
- After modifying code files in this session, run `graphify update .` to keep the graph current (AST-only, no API cost)
- **🔴 The graph goes stale silently and answering from it then describes a codebase that no longer exists.** Found 2026-08-22 at **40 commits** of drift — it predated the delivery fan-out, the coverage work, the tax holding-period rule and the storage reconciliation. **Check `## Graph Freshness` in `GRAPH_REPORT.md` against `git rev-parse HEAD` BEFORE trusting it**, and re-read source directly when they disagree.
- **`graph.json` is ~7.7 MB and is TRACKED**, so every resync adds another blob of that size to history. Resync when it is load-bearing, not reflexively.
- **The HTML visualisation is skipped above 5,000 nodes** (this repo is ~9,000). Raise `GRAPHIFY_VIZ_NODE_LIMIT` or pass `--no-viz`; the skip is not an error.
- **⚠️ The god-node list includes CLAUDE.md PROSE HEADINGS, not just code** — "Memory / OOM architecture (settled Jun 12…)" ranks 7th at 66 edges. Do not read that list as pure architecture.

## Memory / OOM architecture (settled Jun 12, 2026 — do not relitigate)

- **Render 512MB CANNOT run the 600-ticker screener in any form** — full agent.py OOMs, thin run_prescreener.py OOMs. Proven empirically 5+ times. Do not try again.
- **Prescreener runs on GitHub Actions** (7GB): daily_run.yml schedules 03:00 UTC primary + 07:00 UTC backup, both → prescreener mode. Cache save is idempotent.
- **Render /trigger/prescreener is a relay** — dispatches the GH workflow via GITHUB_TOKEN; never spawns locally. cron-job.org keeps hitting it unchanged (redundant third trigger).
- **`_can_run_live_screener()` guard in agent.py**: morning run NEVER falls back to the live screener when RENDER env var is set (Render sets it automatically). Cache miss → admin-only alert + crypto/ETF picks continue; users see normal "no stock setups today" rendering.
- **Morning DELIVERY also relays to GitHub Actions (FIXED Jul 1, 2026).** The old belief "morning run WITH cache is light, well under 512MB" was FALSIFIED — even with the cache, run_morning (ETF screen + Claude analysis w/ per-ticker sentiment + signal cache + personalised send) OOMs Render's 512MB. Symptom: `cron_last_morning` updates daily (process starts, sets it) but `last_morning_run` + `picks._saved_date` freeze (killed mid-run, before save_picks), and the per-day guard then blocks retries → users silently get NO morning picks for days. Render logged "Ran out of memory (used over 512MB)" at 11:01 UTC. Fix: `webhook.trigger_morning` now RELAYS to GH Actions (dispatches daily_run.yml `run_mode=morning`, mirrors /trigger/prescreener) instead of `subprocess.Popen(agent.py)`. **Rule: any run that does screening/Claude/ETF work must execute on GH Actions (7GB), never spawn on Render — Render only relays + serves the web/API.** NOTE: deliberately did NOT add a GH `0 11 * * 1-5` schedule cron — that would race the cron-job.org relay and double-send (delivery isn't idempotent, unlike the prescreener cache). `force=true` propagates through the relay → daily_run.yml `force` input → `FORCE_MORNING` env for recovery.
- **🔴 The SATURDAY path was never converted — fixed Aug 15, 2026.** `run_weekly_recap` opens with `run_morning(config, now_et)` ("Saturday: run crypto morning picks, then send a compact weekly recap"), so `/trigger/weekly` was running the FULL morning pipeline locally on Render through the generic `/trigger/<mode>` `subprocess.Popen` path — the exact thing the Jul 1 fix removed from the weekday path. It had run that way every Saturday since.
  - **Symptom it produced, and how it hid: the run "succeeds" but sets ZERO auto alerts.** Sat 2026-08-15 generated and DELIVERED GLD + SLV, and neither real user got a single alert — while the identical code yields `GLD stop@381.41` + `SLV invalidation@49.71` when run anywhere else. `_auto_set_pick_alerts` catches per-ticker, so every failure logged and continued and `last_morning_run` stamped normally. Weekday mornings (GH Actions) alert correctly; only the Render-executed Saturday run did not. Prime suspect: `add_alert` → `_current_price` failing from Render's IP. **Confirming it needs Render logs. ✅ `RENDER_API_KEY` EXISTS in `.env` as of 2026-09-14** (with `RENDER_SERVICE_ID` + `RENDER_OWNER_ID`) — logs are readable now, but retention is only ~7 days, so an Aug 15 confirmation is permanently out of reach.
  - Fix: dedicated `webhook.trigger_weekly` relaying via the new **`webhook._relay_to_github(mode, force, tag)`**, with its own `cron_last_weekly` guard and `?force=true` bypass. The static route wins over `/trigger/<mode>`, same as morning/prescreener. **`trigger_morning`/`trigger_prescreener` keep their inlined copies deliberately** — morning delivery is the highest-risk path in the app; migrate them only when there is another reason to touch them.
  - **Rule restated: grep `run_morning(` before assuming the weekday path is the only one.** There are exactly TWO callers (`mode == "morning"` and `run_weekly_recap`); `tests/test_api.py::TestOnlyWeeklyAndMorningReachRunMorning` fails if a third appears. Sunday's `run_week_ahead` is safe — "No new picks are generated" — asserted by test rather than assumed.
  - **Method lesson: I checked ONE execution surface (GitHub Actions), saw no `daily_run`, and reported "nothing ran today".** Render is a second surface. The `cron_last_*` / `last_morning_run` stamps in the config are the authoritative record of what actually executed across both — read those first.
- To confirm a morning-path change without spamming users: reproduce run_morning locally with `requests.post`/`requests.patch` stubbed (blocks ALL Telegram sends + Gist writes) and `_screener_cache_with_retry` stubbed to the real cache — it runs the full path read-only. (This is how the Jul 1 OOM was proven to be environmental, not a code bug.)
- Manual cache recovery: `python3 run_prescreener.py` locally, or `/trigger/prescreener?secret=…&force=true`. Manual morning recovery: `/trigger/morning?secret=…&force=true` (relays to GH with FORCE_MORNING).
- An unmapped schedule in daily_run.yml defaults to prescreener, NEVER morning — must not send user-facing picks at odd hours.

### Bug pattern: function-local datetime imports + bulk refactors
- The Jun 8 utcnow() cleanup replaced `datetime.utcnow()` → `datetime.now(timezone.utc)` but missed adding `timezone` to FUNCTION-LOCAL `from datetime import …` lines in config_manager.py. The NameError was swallowed by catch-all excepts → `load_screener_cache` and `load_macro_cache` NEVER worked in production → every morning ran the full screener → OOM → no picks.
- py_compile does NOT catch NameErrors inside function bodies. Catch-all `except Exception` around cache loaders hides them completely.
- **Rule: every save/load cache pair MUST have a save→load round-trip test** (see TestScreenerCache / TestMacroCache in tests/test_config_manager.py).
- **Rule: after any bulk find-replace refactor, grep every function-local import scope the replacement touched** — module-level imports are not enough.

### Bug pattern: function-local import SHADOWS a module-level name → UnboundLocalError (Jul 3, 8 bugs)
- A name imported at module level (e.g. `os`, `get_user_config`, `_fetch_live_price`, `load_user_trade_log`, `update_user_config`) that is ALSO re-imported *inside* a function becomes **local to that entire function** (Python binds it for the whole scope). Any code path that uses the name BEFORE the local import line raises `UnboundLocalError` — swallowed by the command catch-all into "⚠️ Something went wrong", so it looks like a transient glitch, not a bug. It only fires on the branch that reaches the early use, so it hides for months.
- The full_sweep (Jul 3) found 8 of these live: `/positions /history /dashboard /missed` (cmd_trades `import csv, io, os` at the /export branch shadowed module `os`), `/size` (cmd_market local `from cmd_helpers import _fetch_live_price`), the **no-picks morning broadcast** (agent `run_morning` — every user's "no setups today" send silently failed), `run_confirmation`, `_handle_pending_reply`, `handle_callback_query`, `_cmd_admin`, `_cmd_settings`.
- **Fix pattern: DELETE the redundant function-local import** (the name is already module-level). Only keep a local import for names that are NOT module-level (e.g. cmd_settings kept `load_user_trade_log`, cmd_admin kept `save_user_trade_log`).
- **Guard: `tests/test_no_shadow_imports.py`** does a scope-aware AST scan of every project `.py` and FAILS on any use-before-local-import where the name is module-level. Keep it at zero. **Rule: never re-import a module-level name inside a function — if you need it, it's already imported; a local re-import is a latent UnboundLocalError.** `py_compile` does NOT catch this (runtime error); only the AST scan / a test that actually calls the command does.

### Bug pattern: price-fetch failures must never reach price logic (Jun 23)
- **Non-positive price = failed fetch, never a real quote.** yfinance `fast_info.last_price` can return `0.0` or `nan` on a bad/exotic symbol (e.g. HYPE). `if price:` rejects 0/None but **`nan` is truthy** — it slips through. A `$0.00` price made every "below" alert fire ("HYPE is now $0.00", because `0.00 <= target`). Guard with `price and price > 0` at EVERY return point in `_current_price`, AND at the trigger site (`price_alert_manager.py` check_alerts: skip `current is None or current <= 0`). Defense in depth — guard at both the source and the consumer.

### 🔴 The Jul 3 plausible_price sweep MISSED the two nudges that say SELL (found Aug 19)
- `_check_hold_or_fold` was gated then; **`_check_take_profit_nudge` and `_check_trailing_stops` were not** — and both TELL THE USER TO SELL. Found by writing the first behaviour tests these functions have ever had.
- **`_check_take_profit_nudge` gated on `if not current`, which lets NaN through** (nan is truthy). It then RAISED at `int(progress * 100)` — `cannot convert float NaN to integer`. Because it raises MID-LOOP, **one bad ticker killed the nudge for every LATER position of that user**, and `_mark_alerted` had already fired so it would not retry that day. `inf` raised the same way with `OverflowError`. The caller's `except` logged one line and moved on, so it looked like nothing happened.
- **A spike fired a sell recommendation off a phantom gain**: `Up 900.0% · target $110.00 (-809.1% away). Unrealised gain: ~$9,000`. `_check_trailing_stops` used `_is_pos`, which rejects NaN but accepts `$0.01` → `crossed below your entry`, and a spike → `up +900.0%`.
- Both now `from market_data import plausible_price` + `if not plausible_price(current, entry)`. **Rule restated because it was already written and still missed: a bare `if not price` / `_is_pos` is NOT a price guard on any path that compares to entry/stop/target or leads a P&L number.**
- **⚠️ `plausible_price`'s window is `[ref*0.1, ref*10]` INCLUSIVE** — exactly 10x is ACCEPTED. A test that picks 10x as its "bad" value passes for the wrong reason; use 15x. Do not widen the window to make a test pass — it is shared by many callers.
- Guard: `tests/test_agent_nudges.py::TestSellNudgesRejectGarbageQuotes`, incl. that a legitimate near-target price still fires (raising a guard must not silence the feature) and that one bad ticker no longer suppresses a valid nudge on another. 7 of 11 verified failing against the reverted gates.
- **TWO MORE sites, same class, found the same way (Aug 19)**: `_check_picks_stop_loss` fired **"Current price $0.01 has breached today's suggested stop of $95.00 (↓100.0%)"** — `if not current or current <= 0` rejects zero but a holiday tick is positive and trivially satisfies `current < stop_price`. That is the literal Jun 23 symptom, still live on the PICKS path months later. And `_check_portfolio_drawdown` overwrote the yfinance close with the intraday quote (`curr_closes[t] = current_prices[t]`) with **no validation whatsoever**, firing `🚨 Portfolio Drawdown Alert … down 99.9% today`. Both now gate on `plausible_price` — the pick against its own `entry_price` (fallback the stop), the drawdown tick against `prev_closes`. Guard: `TestPickAndPortfolioAlertsRejectGarbage`, both verified failing when reverted.
- **🔴 THREE MORE, found by the SCAN rather than by memory** — which is the whole point of writing one: `run_tax_loss_harvest_check` (a $0.01 tick manufactures a huge unrealised loss and the nudge then tells the user to **SELL it for the deduction**), `run_friday_wrap` (leads an "Unrealised P&L: +$X" figure), and `_auto_set_pick_alerts` (a spiked quote falsely clears the `>= entry * 1.01` test and arms an entry alert that then **insta-fires — defeating the very guard that line implements**). Seven live sites total, on a class that had been declared closed.
- **`tests/test_price_guard_coverage.py` is now the enforcement.** An AST scan over every project `.py`: a function that reads a live price AND mentions `stop_loss`/`target_price`/`entry_price` must contain `plausible_price`, or be named in `REVIEWED` **with a reason longer than 40 chars** — an unexplained allowlist is how a class re-opens quietly. It also asserts the allowlist has no STALE entries (an allowlist outliving its sites hides the next offender), that the six fixed sites stay guarded, and that the scan can actually detect a new offender. **Keep it at zero.** Same shape as `test_no_shadow_imports.py` / `test_llm_json_parsing.py`.
- **`trade_logger.check_and_close_trades` has the same unguarded shape and WRITES A PERMANENT CLOSED TRADE — but it is UNREACHABLE**: its only production caller is `_broadcast_trade_closes`, which returns on its second line. **If auto-close is ever revived, gate it on `plausible_price` FIRST** — a garbage tick would otherwise book a fabricated loss into the ledger that no later run can undo.
- **Method note: the first stub omitted `send_inline_keyboard(..., buttons=)` and raised TypeError into the caller** — the same "a stub must accept everything production accepts" trap as the `add_alert(kind=)` bug. Use `lambda *a, **k:` for send stubs.

### Bug pattern: `> 0` is NOT enough — tiny-positive garbage on a market holiday (Jul 3, sequel to Jun 23)
- The Jun 23 guard (`price > 0` / `<= 0`) was under-generalised: it fixed the exact symptom (`$0.00`) not the class. On the **Jul 3 US-holiday** the feed returned tiny POSITIVE garbage — **TSLA `$0.01`, UNI/WEN/SHOP ~`$0.004`** (displays `$0.00`) — which passes `> 0` and then trivially satisfies any "below $X" target → a cascade of false "now $0.00 · −100%" alerts, a false EOD `▼100% stop hit`, a false `🔴 STOP HIT` sell nudge, and a collapsed portfolio total that made two positions each read "49% of your portfolio". Fired live while the canary was green (nothing injected a bad price).
- **Fix = validate against a REFERENCE, not just `> 0`.** `market_data.plausible_price(price, reference, lo=0.1, hi=10.0)` — the ONE class-level guard: rejects None/NaN/≤0 AND anything outside `[reference*0.1, reference*10]` (a >90% collapse / >10x spike between checks is a bad fetch). Reference = the price we last knew for real: an alert's `price_at_set` (fallback `target`), a position's `entry`. Applied at the notification/headline paths: `price_alert_manager.check_alerts`, `formatters` EOD `_row` + the portfolio-P&L aggregate loop, `agent._check_portfolio_health` (implausible → fall back to entry/cost-basis, so no false concentration/nudge), `agent._check_hold_or_fold` (no false STOP-HIT sell signal).
- **Rule: any NEW code that compares a live price to a stop/target/entry, or leads a P&L number, must gate on `plausible_price(price, reference)` — never a bare `> 0` / `_is_pos`.** Guard/regression: `TestImplausiblePriceGuard` (alerts), `TestEODImplausiblePriceGuard` (EOD), `TestPlausiblePrice` (unit), and canary `check_price_guard` (injects `$0.01`, keeps the monitor honest). **🔴 THIS WAS DECLARED "FULLY CLOSED (Jul 6)" AND WAS NOT — four more live sites were found on Aug 19** (`_check_take_profit_nudge`, `_check_trailing_stops`, `_check_picks_stop_loss`, `_check_portfolio_drawdown`), every one of them on an alert that tells a user to act. The Jul 6 sweep looked for the sites it could remember; it never enumerated them. **Do not write "fully closed" for a bug CLASS unless a scan enumerates every site mechanically and it is kept as a test.** What Jul 6 actually closed was the display-only sites: the last display-only sites — pre-market card crypto row + stock row + the watchlist "moving X% today" move-alert — also gate on `plausible_price` (crypto/stock vs entry-or-prev-close; move vs previous close). No known consumer of a live price still uses a bare `> 0`/`if price` on a stop/target/entry/P&L path.
- **Crypto needs the `-USD` suffix in EVERY yfinance call that takes user tickers.** A bare `yf.download("BTC")` resolves to an unrelated ~$28 instrument, not BTC-USD (~$27k). The Jun 8 sweep converted "all 5 yf.download calls" but **missed the watchlist big-move check** (agent.py) → BTC priced at $28. Fixed by extracting `_yf_symbol_map(tickers)` (BTC→BTC-USD via `_SYMBOL_TO_CG_ID`) and routing the move-check through it. **Rule: any new `yf.download`/`yf.Ticker` on watchlist/position/user tickers MUST go through `_yf_symbol_map` or `_download_prices` — never raw `" ".join(tickers)`.** Note: position card uses `_download_prices` (correct); only standalone download sites are at risk.

### Single sources of truth (consolidated Jun 26 — do not re-fork)
- **🔴 The Jun 8 sweep missed TWO MORE sites — the watchlist DISPLAY paths (found Aug 12).** `cmd_settings.py` and `bot_commands.py` both did `yf.download(tickers, period="2d")` on raw user tickers. Measured live: a bare `yf.download("BTC")` returns **$28.02** against a real **$63,623**, so **the watchlist rendered BTC at twenty-eight dollars**. `HYPE` has no yfinance symbol at all (neither `HYPE` nor `HYPE-USD`), so it also emitted a 404 on every run — which is how this was found: chasing "log noise" in a GREEN sweep.
- **`market_data.get_quotes_with_change(tickers)` is now the ONE helper for a watchlist row.** Price from `get_live_prices` (batched, crypto-aware, partial-tolerant); previous close from yfinance under the MAPPED symbol via `market_data._yf_sym`; both legs gated on `plausible_price`, and a ticker with no previous close renders **without** a % change rather than with a wrong one. **Rule: never render a watchlist/position row from a raw `yf.download` — use this helper.** Guard: `TestWatchlistQuotes` asserts yfinance is queried with `BTC-USD`, not `BTC`.
- **🔴 A THIRD site, and the worst: `paper_trader._live_price` tried the BARE symbol FIRST** (`for sym in (ticker, f"{ticker}-USD")`). Correct for equities — a bad symbol returns nothing so the retry runs — but silently wrong for crypto, because bare `BTC` DOES resolve. Measured Aug 12: **BTC $28.00, ETH $18.00**. It feeds `paper_buy`, `paper_sell`, the portfolio display AND total portfolio value, so a paper crypto holding rendered at roughly **−99.96% unrealized**. Stored entries were unaffected (the bot passes explicit pick prices). Now delegates to `market_data.get_live_price`, keeping the CoinGecko search as a last resort for coins outside the canonical map.
- **Canary `paper.view_crypto_price` closes the gap that let it through.** `paper.crypto_fractional` passes an EXPLICIT price to `paper_buy`, so it never exercised the resolver the portfolio VIEW uses — the bug lived entirely in the display path. The new check cross-references `paper_trader._live_price("ETH")` against **CoinGecko, an INDEPENDENT source**, and fails above 20% drift. **Comparing two reads from the same resolver would have agreed even when both were wrong** — the exact false-pass trap `prices.cg_cache` fell into. An unavailable reference prints `NOT VERIFIED` rather than passing.
- **🔴 The test that should have caught it asserted `"BNB" in call_args or "BNB-USD" in call_args`** — an `or` that passes whether the code queries the CORRECT symbol or the wrong one. **Rule: an assertion that accepts both the right and wrong answer is not a guard.** Same class as the traffic-tracker stub accepting a bare return value. Rewritten to pin the canonical resolver.
- **Audit of all ~90 yfinance call sites is now clean**: `cmd_trades` missed-picks is stocks-only (`day_picks.get("stocks")`), `cmd_market` sector row is a hardcoded ETF list, `agent.py:2595` filters crypto out explicitly, and `price_alert_manager`/`cmd_helpers`/`chart_generator` map before calling. **Rule: any NEW price read for a user ticker goes through `market_data.get_live_price` / `get_quotes_with_change` — never a bare `yf.Ticker(ticker)`.**
- Audited the remaining raw calls: `cmd_market.py` sector row uses a hardcoded ETF list, and `agent.py:2595` filters crypto out explicitly (`not in CRYPTO_SYMBOLS`) — both correct.
- **Crypto symbols: `price_checker._SYMBOL_TO_CG_ID` is the ONE map** (symbol→CoinGecko id) and `price_checker.CRYPTO_SYMBOLS = frozenset(_SYMBOL_TO_CG_ID)` is the ONE set. There used to be 8 divergent hardcoded lists; a picked coin (HYPE, TON) worked in one feature and broke in another. Every module imports `CRYPTO_SYMBOLS` now (market_data, chart_generator, cmd_helpers, price_alert_manager, webhook `_CHART_CRYPTO`, cmd_market `/size`, ai_analyzer `_KNOWN_CRYPTO`). Frontend mirror: `isCryptoTicker()` in index.html. **Rule: never add a new hardcoded crypto literal — import the canonical set; to add a coin, add it to `_SYMBOL_TO_CG_ID` with its CG id.**
- **Watchlist: trade_log is the monitored store.** `webhook._load_watchlist` (union of trade_log ∪ user_config) and `_save_watchlist` (writes BOTH) keep the Watch tab and Settings tab in sync — they used to be separate stores so a ticker added in one vanished from the other. Bot `/track` writes trade_log directly. **Rule: any watchlist read/write goes through `_load_watchlist`/`_save_watchlist`.**
- **Default budgets: `config_manager.DEFAULT_STOCK_BUDGET` (200) / `DEFAULT_CRYPTO_BUDGET` (50).** `/size` used to fall back to 500/100 (double everyone else). All fallbacks derive from these.
- **`_is_pos(x)` (agent.py): the price guard.** Returns True only for a real positive number (rejects None/0/neg/nan — `if not x` lets nan through since nan is truthy). Use at every nudge/alert that divides by or compares a price.
- **`STOP_PROXIMITY_PCT` (agent.py, 3%): one "near stop" radius** for the NEAR STOP badge and EOD health insight.
- Position entry: the bot `buy_pick` callback parses shares as `float` (was `int(...) if .isdigit() else 1`, which collapsed fractional crypto to 1 whole coin). Mini-app Position Sizer + Paper Trade use fractional crypto sizing. Both buy forms (Log Position + Paper Trade) use the total-invested/exact-$ toggle.

### More single sources of truth (second audit, Jun 26)
- **Dates: `config_manager.et_today()` (US/Eastern date) for ALL dedup keys, idempotency guards, date stamps, and day-diffs.** Bare `date.today()` is UTC on Render → rolls over at 7-8 PM ET, so evening alerts double-fired/suppressed and date stamps were off by one. Ranged historical lookbacks may stay on `date.today()`. **Rule: any new dedup key / date stamp / "days held" uses `et_today()`.**
- **The same clock rule applies to TESTS.** `tests/test_canary.py::_dq` stamped its payload with `date.today()` while `check_data_completeness` compares against an America/New_York clock — so on a UTC CI runner between **00:00 and 04:00 UTC** the stamp read as a FUTURE screener run and three tests failed nightly at 100% coverage, with the self-refuting note `stale — last screener run recorded <today>`. **Rule: a test must stamp dates on the SAME clock the code under test reads.** Guard: `test_the_stamp_is_read_on_the_same_clock_the_check_uses` forces the ET clock back 12h, so the CI condition reproduces on any machine at any hour (the original failure could not be reproduced locally at all).
- `increment_buy_count` was still on bare `date.today()` — a per-day counter whose reset boundary therefore fired at 7-8 PM ET on Render, wiping the day's counts mid-evening while users were still trading. Now `et_today()`.
- **Symptom to recognise: a test that fails only in a fixed window of hours and passes on re-run is almost always a clock mismatch, not flake.** Do not re-run it green and move on.
- **🔴 THIRD occurrence (Aug 15) — `TestBuyCounts::test_stale_date_returns_empty` + `test_increment_resets_on_new_day` built "yesterday" from `date.today()` while `load_buy_counts` compares against `et_today()`.** Between 00:00–04:00 UTC the stamp IS ET's today, so a store meant to be stale read as current. **Five CI runs failed 02:54–03:10 UTC and passed from 04:27 with no code change in between** — and the guard for this exact class (`test_writer_and_reader_use_the_SAME_clock`) was sitting directly above them, converted, while its two neighbours in the same class were not. **Rule: converting a clock means converting EVERY test in the class, not the one that failed.** New guard `test_the_stale_check_survives_the_UTC_ET_window` forces ET a day BEHIND so the CI window reproduces at any hour; verified it fails against the `date.today()` form.
- **Nightly red CI is not cosmetic**: self-heal's merge gate is `pytest tests/ -q`, so during that window it downgrades a good fix to "⚠️ pushed to branch (tests red)" instead of shipping it.
- **Audited the rest (Aug 15): the remaining `date.today()` stamps in tests are CORRECT** — `save_weekly_pick`, the signal cache (`get/set_cached_signal`) and `scripts/evaluate_picks` are all internally consistent on `date.today()` on both sides. Do not "fix" those; half-converting a pair is what caused the Aug 11 bug.
- **Crypto/ETF/commodity visibility: `config_manager.shows_crypto(cfg)` / `shows_etfs(cfg)`** reconcile the mini-app `assets` key with the bot's `show_crypto`/`show_etfs` toggles. Broadcast (formatters) AND the picks API use them, so app and morning message agree. Don't read `show_crypto`/`assets` raw.
- **`asset_type` is stored, not re-derived.** `add_holding` takes an `asset_type` param (mini-app forwards it), types by pick section (stock/crypto/etf/commodity), and falls back to `CRYPTO_SYMBOLS` — never a blind "stock" default. Legacy `asset_type=None` positions classify via `CRYPTO_SYMBOLS`, not digit/length heuristics.
- **`get_dynamic_pick_counts` honors `max_stock_picks`/`max_crypto_picks`** (total caps); `add_holding` fills a missing stop/target from `stop_loss_pct`/`target_gain_pct` (AI/explicit always wins). Settings that were written-but-ignored now do something.
- **Callback bug class**: `be_stop` passed field `"stop"` (only `"stop_loss"` exists) + a string into `round()`. When wiring a callback to `_execute_update_level`, the field must be `"stop_loss"`/`"target_price"` and the price a float. Duplicate-alert ValueErrors must be caught and returned as `⚠️ {e}`, never left to the webhook catch-all ("Something went wrong").
- **Money parsing: `cmd_helpers.parse_money(raw)`** — one tolerant parser (strips `$ , %`, handles `k`/`m`, returns float|None) for ALL user-typed amounts (settings stop/target/budget/portfolio, change_buy_amount, paper_buy). Don't hand-strip a subset inline. The two settings-update endpoints are de-diverged: `/settings/update` is a superset allowlist of `/update_settings`.
- **Frontend crypto set auto-syncs**: picks `_meta.crypto_symbols` serves `price_checker.CRYPTO_SYMBOLS`; `isCryptoTicker()` overlays it on load. The hardcoded JS literal is only the pre-load fallback — to add a coin, just add it to `_SYMBOL_TO_CG_ID`.
- **Fractional crypto in nudge text**: any "sell X of your Y shares" / partial-profit text must format shares fractional-safe (`int(x) if is_integer else %g`), never `max(1, int(...))` — that printed "Sell 1 of your 0 shares" for a 0.0008 BTC position.

### 🔴 Half-converting a save/load pair breaks it for 4-5 hours EVERY night (Aug 11 — self-inflicted)
- While fixing the UTC-vs-ET class I moved `increment_buy_count` to `et_today()` and **left `load_buy_counts` on `date.today()`**. On Render local time IS UTC, so the two disagree from **00:00–04:00 UTC daily** and buy counts read as EMPTY for 4-5 hours every night. This is the exact rule already in this file — *every save/load cache pair MUST have a save→load round-trip test* — violated while fixing its own bug class.
- **It passed the full suite twice** and only failed when the ET clock rolled over mid-session. **A test that depends on the wall clock passes ~80% of the day.** Guard: `test_writer_and_reader_use_the_SAME_clock` forces ET a day ahead so it reproduces at any hour on any machine; verified it fails against the split version.
- **Rule: converting a date/clock in a writer means converting its reader in the SAME commit, and adding a round-trip test that FORCES the divergence** — never one that waits for the calendar to expose it.
- Audited the rest: `get_cached_signal`/`set_cached_signal` and `save_weekly_pick` are internally consistent on `date.today()`. **Deliberately NOT converted** — they are not broken, and half-converting is what caused this. Convert both halves together or leave them.

### Walk-forward backtest — `scripts/backtest_walkforward.py` (Aug 12)
- **Why**: the live evaluator needs ~1,500 picks (~1 year) to separate a 55% engine from a 60% one. Replaying history is the only honest way to get thousands of samples quickly — **and the most common way retail systems fool themselves**, so the discipline is the feature, not the code.
- **TRAIN window: tune freely. HOLDOUT: `--holdout`, ONE SHOT.** Every view is appended to `.holdout_views.json` and printed back ("HOLDOUT VIEWED N times"). After the first look it is no longer out-of-sample, and any number it produces afterwards is a lie you told yourself.
- **🔴 What it CANNOT test, and why — restate these with any number it prints:**
  - **Long-term score is EXCLUDED.** Finnhub serves CURRENT fundamentals only, so scoring a 2024 pick with 2026 P/E is look-ahead. Excluded rather than faked.
  - **Claude's selection is NOT replayed** — expensive, and the model's training contains the outcome. This measures the SCREENER RANKING, which is the part with tunable weights anyway.
  - **Survivorship**: uses TODAY's universe, so dead/delisted names are missing and any edge is an **optimistic upper bound**.
- **The baseline is the point.** A win rate alone is unreadable. Each date also scores the MID-RANKED candidates from the same eligible pool, so the question is "do top-ranked beat mid-ranked", not "did picks make money". `EDGE < 3 points` prints as *within noise*.
- Forward scoring matches the live evaluator exactly: **stop checked BEFORE target on the same bar** (conservative — a both-touched bar is a loss, and those are the volatile days), else mark-to-market at 30 days. Entry is the decision bar's close; forward window starts at the NEXT bar. Guard: `tests/test_backtest_walkforward.py` pins the stop-before-target rule, the no-look-ahead slice, the stop clamp, and that Wilson stays honestly wide at small n.
- **🔴 FIRST REAL RESULT (Aug 12, TRAIN window, n=510 over 2 years / 298 tickers / 67 rebalances): NO DETECTABLE EDGE.** Top-ranked picks won **44.3%** [CI 38.3–50.5]; mid-ranked baseline from the same pool won **45.9%** [39.9–52.0]. Edge **−1.6 points — within noise**. Survivorship bias makes this an optimistic bound, and even so the technical score does not rank better than arbitrary selection from the eligible pool.
  - **This is failure-to-detect, NOT proof of no edge.** At n=255/bucket the CI is ±6 points, so a real 3–5 point edge would not reliably show. It does mean the ST rubric's weights are unlikely to be where the value is — **tuning them further is low-expected-value until something shows a signal**.
  - **Untested and still open**: the LT fundamentals leg (not point-in-time) and Claude's final selection. Neither is condemned by this.
- **🔴 The harness caught ME first, and that is the lesson worth keeping.** Run 1 used the CONFIG defaults (15% target / 1.5×ATR ≈ 3.9% stop = 3.8:1) and produced a confident, wrong headline: 59% stop-outs vs 10% targets, "the levels are broken". Real ledger picks are **10.3% / 5.5% = 1.9:1**. A wider target with a tighter stop manufactures stop-outs. With measured levels the mix went 150/26 → 103/52 and the "finding" evaporated. **Rule: a backtest's assumptions must be measured from what users ACTUALLY got, never read off config defaults.** Guard: `test_default_levels_match_MEASURED_reality_not_config_defaults`.
  - Note which conclusion survived: the **edge** number moved −3.5 → −1.6 (both noise) because picked and baseline share whatever levels are used, while the **absolute** win rate moved 34.9% → 44.3%. Comparative claims are robust to that error; absolute ones are not.
- Bars cached to `scripts/.backtest_bars.pkl` (`--refresh` to refetch). Compute scales as tickers × rebalances; use `--limit` / `--step`.

### Proposed-change gate — `scripts/backtest_compare.py` (Aug 14)
- **The fast half of "keep trading, keep improving".** Live learning runs at ~6 independent observations/weekday × a 30-day horizon ≈ one usable verdict a year, and every engine change resets the ledger's meaning so the count restarts. This answers the same question against 2 years of history in minutes: `proposed change → backtest vs default → adopt / reject / not conclusive`. Cheap and reversible in front of expensive and irreversible; survivors go to a live A/B arm, losers never touch a user.
- **🔴 The head-to-head is scored on DISAGREEMENT ONLY.** Two strategies over the same dates mostly pick the same names, and shared picks have IDENTICAL outcomes by construction — counting them drags both win rates together and manufactures "no difference" no matter how far apart the strategies are. Total agreement reports NOT CONCLUSIVE ("there is not enough disagreement to measure"), never a confident `0.0` edge. Guard: `TestDisagreementOnly`.
- **Rules are INHERITED from `backtest_walkforward`, never re-implemented** — bars, `score_forward`, stop-before-target, MIN_BARS, and the measured levels (10.3%/5.5%). A guard asserts `def score_forward` does not appear in the compare script; a forked scoring rule would let a comparison silently use different rules than the single-strategy report.
- **TRAIN only — the holdout is deliberately unreachable from this script** (no `--holdout` flag, no `HOLDOUT_LOG` import). Comparing candidates IS tuning, and the holdout is spent the first time it is looked at. Guard: `test_the_holdout_is_unreachable_from_this_script`.
- **Verdict is hard to pass on purpose**: `MIN_N = 30` disagreeing picks *per side* (matches `evaluate_picks._MIN_N` and `performance_context._MIN_DIRECTIVE_N`), plus a 95% CI on the difference that must exclude zero. A win prints "run a live A/B arm before shipping" — **a backtest win is never permission to ship.**
- **CI is Newcombe's hybrid-score method, not Wald.** Wald's variance term collapses at p≈1, so a 12-for-12 arm would get a ZERO-WIDTH interval and the harness would certify a decisive win from twelve observations. Guard: `test_a_perfect_arm_does_not_collapse_the_interval`. (Near p=0.5 the two are comparable — the extremes are the failure mode. An earlier version of this note claimed Wald fails at 0.5; that was wrong.)
- **🔴 FIRST RUN (Aug 14, TRAIN, 298 tickers / 51 rebalances) — the A/B arms overlap far more than their names suggest.** `breakout` shares **44%** of its picks with `default`; `pullback` shares **63%**. Neither separates (`+2.1` pts CI [−9.4, +13.5]; `+1.1` pts CI [−12.9, +15.0]). All three strategies land 44–46% and each still *loses* to its own mid-ranked baseline (−1.6, −1.6, −6.3 pts), consistent with the Aug 12 no-detectable-edge result.
  - **This directly weakens the case for the A/B arms cron.** `test_arms_actually_disagree` requires ≥8/12 differing **SCORES** — but differing scores are not differing **PICKS**. At 63% overlap a live arm spends most of its budget measuring identical picks, so it would need roughly 3× the samples to detect anything. **Do not schedule `ab_arms.yml` on the strength of the arms "being far apart" — measure pick overlap first.**
- Usage: `python3 scripts/backtest_compare.py [names…] [--baseline default] [--limit N] [--step D]`. Defaults to every registered strategy.

### Input inventory — `scripts/input_audit.py` (Aug 11)
- **The generalised answer to the "wired but dead" bug class.** Ten bugs in one day shared one shape: an input returns nothing, the exception is swallowed, every monitor stays green. Run `python3 scripts/input_audit.py` — READ-ONLY, one small probe per source — to get, for all 17 external inputs: **LIVE?** (returns data now), **FEEDS?** (`SCORE` / `context` / `CORE`), **TESTED?** (test files touching it).
- **First run: 3 dead.** `StockTwits` (parser dies on `"sentiment": null` — 23/30 live messages carry it; `dict.get(k, {})` returns the default only when the key is ABSENT, not when the value is null), `Reddit r/wsb` (HTTP 403 since Reddit closed the unauthenticated JSON API — needs OAuth), `Congressional` (dormant by design, no free source). **All score-affecting inputs are alive.**
- **⚠️ A `DEAD` row may be a BAD PROBE, not a dead input** — that happened twice while writing it (wrong function name `_finnhub_profile` vs `_get_finnhub_profile`; reading a `name` key that does not exist). **Confirm the probe calls the real function and reads a real field before acting on a failure.**
- **Rule: when adding an external data source, add a row to `INPUTS` and a `dq_record` in the screener.** An input nobody counts is an input that can silently vanish.

### 🔴 Bug pattern: fenced JSON from the model → `json.loads` fails at char 0 → feature SILENTLY does nothing (Aug 11)
- Models routinely return correct JSON wrapped in ```json fences. `json.loads` on that raises **"Expecting value: line 1 column 1 (char 0)"** — the same message an EMPTY body gives, which is why it reads as a transient blip. Every call site swallowed it, so the features degraded invisibly and the monitors stayed green (canary 37/37, full sweep 60/60).
- **Live impact, five sites.** Worst was `cmd_nlp._handle_natural_language`: **every natural-language command fell through to the generic chat fallback and NO intent ever executed.** Verified against the live API — "bought 10 AAPL at 220" returned `{"intent":"bought","ticker":"AAPL","price":220,"shares":10}` correctly and it was thrown away; the user got commentary instead of a logged position, and "what are my settings" answered *"I'm not able to access your personal account settings"*, then tried to resolve `WHAT ARE MY SETTINGS` as a ticker. Also broke `_nl_extract_tickers_list`, portfolio guidance (`cmd_trades`), and both `/settings` NL updaters in `cmd_admin`.
- **The fix already existed and was applied unevenly** — `ai_analyzer._strip_fences` worked at 3 sites, `cmd_helpers` re-implemented it inline, `cmd_nlp:491` had a third workaround, and 5 sites had nothing. One solved problem in five different states.
- **`llm_client.strip_fences()` is now the ONE definition** (it already owns `_get_client`, so every LLM caller can reach it); `ai_analyzer._strip_fences` is an alias. **Rule: call `strip_fences()` before `json.loads()` on ANY model output.** It is deliberately conservative — bare JSON is returned byte-identical, so the three ai_analyzer callers on the morning-pick critical path cannot shift.
- **Guard: `tests/test_llm_json_parsing.py`** — an AST scan that fails on any `json.loads` of `content[0].text` without `strip_fences`, same shape as `test_no_shadow_imports.py`. Keep it at zero. It includes a test that the scan CAN detect an offender (a guard that cannot fail is not a guard), and reintroducing one site was verified to fail it by file:line.
- **How it was found: reading the full-sweep LOG BODY, not its `60/60`.** The sweep passes because these paths return 200 with a degraded answer. **Rule: skim sweep/canary logs for swallowed-exception lines even when the run is green.**
- **A SECOND bug hid behind the first — `max_tokens` must scale with the payload.** `cmd_trades` portfolio guidance asks for one line PER POSITION on a flat `max_tokens=250`. Past ~8 positions the response truncated mid-string, `json.loads` failed, and ALL guidance was dropped — so the feature silently vanished for exactly the users with the most positions to guide (**the owner's 20 open positions need ~500 tokens and never got any**). Only visible AFTER the fence fix, because it changed the error from the misleading `char 0` to a truthful `Unterminated string`. Now `min(2000, 250 + 40 * len(position_data))`, plus `_salvage_guidance()` which recovers the complete `"TICKER": "line"` pairs from a truncated body — degrade per-item, never all-or-nothing, the same rule already applied to batch price fetches.
- **NOT every flat `max_tokens` is a bug**: the `/review` coach insight legitimately uses 250 because its output is fixed-size prose ("2-3 sentences max") no matter how many trades go in. The guard is scoped to the guidance call for that reason — a blanket ban would be wrong.

### Bug pattern: NaN/Infinity in an API response breaks the frontend (Jun 27)
- Flask `jsonify` emits the literal `NaN`/`Infinity` (Python `json` allows them), but those are **invalid JSON** — the browser's `response.json()` throws, and the tab silently shows "Couldn't load data". This took down the Performance tab: `build_community_stats` returned `alpha`/`spy_return_30d = NaN` (SPY fetch produced a NaN close; `if x is not None` doesn't catch NaN — same class as `_is_pos`).
- **Fix is app-wide**: `webhook._NanSafeJSONProvider` (set as `app.json`) runs `_clean_nan` on EVERY jsonify response, mapping NaN/Inf → null — so no endpoint can leak NaN, not just the ones we remember to guard. Also fix at source where practical (`math.isfinite`/`x == x` before `round()`).
- **SPY benchmark: `performance_tracker._spy_return(period)`** is the one NaN-safe SPY fetch — `.dropna()` skips yfinance's trailing NaN bar (the actual cause of the blank `alpha`/`spy_return_30d`). All 3 SPY fetch sites route through it.
- **Decorator gotcha**: never insert a helper `def` between `@app.route(...)` and its view function — the decorator then wraps the helper and the route 500s. Put module helpers ABOVE the decorator.

### Three screener data sources were silently degraded (Aug 11) — all behind green monitors
- **`_alpaca_single_bars` returned None on EVERY call it has ever made.** It used the path-style `GET /v2/stocks/bars/{symbol}`, which **404s for every ticker, AAPL included** — only the multi-symbol `?symbols=` form works. Both callers swallow None, so: the **SPY relative-strength baseline never loaded** (`rs_vs_spy` was `None` on every live candidate — the thing already noticed during the tie-break work, and the reason the `tanh` branch of `_tiebreak` was dead code that hid a missing `import math`), and the **200MA leg of the long-term score contributed nothing**. Fixed by using the multi-symbol endpoint with one symbol. **Blast radius is bounded and was verified: `rs_vs_spy` feeds NO `score +=` term, so the base rubric is unchanged. It affects only tie-break ordering (max tie-break over 20k random candidates incl. rs = 4.53, still < 5, so it still cannot reorder different base scores), the LLM prompt's field list, and `_screen` provenance.**
- **Alpaca chunk 0 failed with HTTP 400 on every run**, discarding 100 of 600 tickers to the yfinance fallback. Cause: `BRK-B`/`BF-B` — **Alpaca spells class shares with a DOT (`BRK.B`)** and rejects the ENTIRE multi-symbol request over one unknown symbol. `_alpaca_sym`/`_alpaca_syms` translate, **and return the inverse map — not optional, because responses come back keyed by Alpaca's spelling while every caller looks up ours**, so without it the bars are silently dropped by `if ticker not in _raw: continue`.
- **The Nasdaq-100 leg of the universe was dead.** Wikipedia **removed the constituents table from the Nasdaq-100 article** (18 tables remain, largest is 41 rows of annual returns), so `_wiki_symbols` returned 0 and the log line `added 0 new tickers` read as benign. **11 liquid names were never screened: ARM, ASML, MELI, MSTR, PDD, SHOP, ALAB, ALNY, CCEP, FER, TRI.** Now `_nasdaq_100_symbols()` reads stockanalysis.com, selecting the table by COLUMN CONTENT + row count (never an index), and **logs a loud ⚠️ when it contributes nothing** — a dead source and a redundant one are indistinguishable otherwise.
- **The meta-lesson, again: every one of these had a fallback, so the run stayed green while producing picks from less information than anyone believed.** The golden score tests could not catch the Alpaca one because they **stub `_alpaca_single_bars`** — stubbing the broken thing is why it survived. Guard: `tests/test_screener_data_sources.py`.

### 🔴 Asset-class coverage — two of six sections were producing nothing (Aug 14)
- **Ask periodically: does EVERY asset class actually produce, render, alert, and get graded?** Nobody had, and two of six were broken behind green monitors. The full matrix is stocks ST/LT · crypto ST (**crypto LT is hard-coded `[]` upstream by design — not a gap**) · ETF ST/LT · commodities ST/LT · options.
- **COMMODITIES were structurally dead for ≥10 days.** `yf.download(..., group_by="ticker")` returns columns as **(ticker, field) — ticker at level 0**, but `ai_analyzer._ticker_df` asked for `level=1` (the layout you get WITHOUT `group_by`). Every lookup raised KeyError → swallowed into `return None` → `continue`. **Zero candidates, zero log output**, and `_build_commodity_candidates`' own docstring says that without those signals the model "correctly returns []" — so a starved section is indistinguishable from a quiet market. Confirmed in production (2026-08-14 11:02 UTC run: `Built 0 commodity candidates`, no error line; 0 commodity rows in the ledger Aug 4–14).
  - **The other three `group_by="ticker"` sites are correct** (`etf_screener`, `market_regime`, `screener` all use `get_level_values(0)` / `raw[ticker]`) — the repo convention was already right; this one site diverged. **Rule: with `group_by="ticker"` the ticker is level 0. Detect the level, never hardcode it.**
  - **A zero-candidate build must be LOUD** — it now prints the download shape + level-0 sample. Same lesson as the Nasdaq-100 scrape warning when it contributes nothing: *a dead source and a genuinely empty one are indistinguishable unless the code says which.*
- **OPTIONS ship with `strike: null, expiry: null` on every play.** This is NOT the model being vague — the prompt explicitly says *"ALWAYS use nearest_otm_call as the strike… NEVER invent or estimate strikes. If nearest_otm_call is absent, describe the trade directionally"*, so it obeyed. `nearest_otm_call` / `nearest_call_expiry` / `current_price` / `gamma_pin_strike` were built **only by the yfinance fallback**; the Polygon parser never produced them. Polygon now builds all four from data it already fetches (earliest expiry with a traded strike above spot — matching yfinance semantics; volume>0 required, since an untraded contract is not citable).
  - **⚠️ The Polygon fix is INERT: the free tier 403s on `/v3/snapshot/options` ("You are not entitled to this data").** Production therefore runs the **yfinance** path, and the root cause of the null strikes THERE is still open. A diagnostic now names the failing branch (no underlying price vs no traded OTM call) so a production run reports it. **Do not claim options strikes are fixed until a run shows that line clean.**
- **Options are deliberately excluded from auto-alerts AND from the pick ledger — now documented at both sites.** An alert would fire on the UNDERLYING, not the contract, whose value is driven by IV and time decay; and grading an option by replaying the underlying's daily bars would put a wrong number beside the honest ones. **Options are delivered but UNMEASURED** — changing that needs option price history, not another loop. **Rule: any asset class excluded from alerts/ledger must say WHY in the docstring; silence reads as an oversight and invites someone to "fix" it wrongly.**
- Guard: `tests/test_asset_class_coverage.py` — pins BOTH MultiIndex layouts, the loud-zero warning, that a healthy build does not cry wolf, Polygon strike/expiry/gamma-pin, that ITM and untraded contracts are never offered, that a missing spot yields no invented strike, and that the two exclusions stay documented. **12 of 16 verified failing against the reverted code.**
- **✅ COMMODITIES VERIFIED FIXED on CI (Aug 15): `Built 7 commodity candidates`, 7 with full signals** (was 0). Verified via the new Input Audit workflow, NOT by triggering the morning run.
- **🔴 OPTIONS: the null strike was a SYMPTOM — the ENTIRE options_flow signal is dead in production.** CI probe: `strike=None src=none p/c=None sweep=False unusual=False`. **`source="none"` means BOTH Polygon and yfinance returned nothing**, so every options field reaching the pick prompt is empty — not just the strike. Two independent causes stacked: Polygon **403s on the free tier**, and yfinance's option chain returns nothing **from GitHub Actions IPs** while working fine from a residential IP (local probe returned real values: KMI `p/c=0.12, sweep=True`). Since the morning run executes on GH Actions, production has been running with a wholly empty options signal. **A probe that checked only the strike would have reported "no strike" and hidden that p/c, sweep and unusual were dead too — always report the WHOLE signal.**
  - **DECIDED (owner, Aug 15): stop shipping the options section while its signal is empty.** Implemented as a **SIGNAL GATE, not a deletion** — `formatters.is_citable_option(o)` (real positive finite strike AND an expiry) is **the ONE definition**, applied at all three sites: generation (`ai_analyzer._validate_and_clean_picks`), the bot message (`formatters`), and the mini-app (`webhook`). **Self-healing: the moment the feed returns, strikes populate and the section comes back with NO code change.** Do not "simplify" it into a feature flag or a deletion — the feed is BLOCKED, not dead, and works today from a residential IP. Suppression prints a loud ⚠️ naming the count.
  - **The render-side half is not redundant.** `picks.json` files saved BEFORE the gate still hold uncitable plays and the morning message is built from that file — without the formatters guard the section keeps rendering from stored data. Verified against today's real picks: header gone, message 3694 → 3359 chars.
  - **A withheld section is NOT listed in the `_quiet` "no setups today" line.** That line is a claim about the MARKET — that we looked and found nothing. With no signal we cannot look, so saying it would be false. Same treatment as a section hidden by a user's own preference. Restore the `_quiet.append("🎯 Options")` line only when the signal is live.
  - Guard: `TestOptionsStrikeGate` — withheld without a strike, still ships when fully specified, expiry required, NaN/inf/0/negative/bool/string strikes rejected, suppression announced, and never listed as a quiet market.

### The synthetic bot is now WATCHED too — `canary.check_synthetic_user()` (Aug 22)
- **It opened ZERO positions for two days across 30 consecutive "success" runs** (Aug 20-21, the Supabase RLS key). Per-ticker failures are caught and logged one line at a time, so the workflow stays green and **the only symptom is an ABSENCE** — which nothing was asserting. Found because the owner asked, not because anything reported it.
- **The bot is the app's best bug detector** — paper `target_price=None` (positions could never sell), paper cash drained to $271, levels that made a position born stopped-out, and this. **A dead detector is worse than none, because you stop looking.**
- Asserts at least one real or paper position carries TODAY's date. **Yesterday's positions do not count** — a bot that died today would otherwise look alive on stale holdings, which is exactly how this hid.
- **Silent when there is nothing to verify**: weekends (the `open` phase is `* * 1-5`) and days with no picks (correctly nothing to buy). Unreachable data prints `NOT VERIFIED`, never a clean pass.
- Patches in tests target **`config_manager`, not `canary`** — the check imports function-locally, the same scope trap that once let a "patched" test write to the live gist.
- **Verified by RUNNING it against live data, not only in tests** — it correctly FAILS for Fri Aug 21, the real outage day. That rule exists because the last new canary check had two scope bugs that would have `NameError`d on the one day it mattered.

### The weekly path is now WATCHED, not remembered (Aug 19)
- **`canary.check_weekly_relay()`** — the Saturday weekly run executes `run_morning`, and until Aug 15 did it on Render, delivering picks while setting **zero** auto alerts and still reporting success. It runs **once a week**, so nothing noticed for weeks. A reminder is the wrong instrument for that; a monitor is.
- Lives in the **canary** (daily 12:30 UTC, Saturdays included — 30 min after the 12:00 UTC weekly run) rather than a new workflow: one more scheduled thing is one more thing that can rot unobserved, which is the failure being fixed. Same reasoning as `check_selfheal_health`.
- **Silent on the six days no weekly run fired** — it compares `cron_last_weekly` to `et_today()` first. A check that cries wolf most of the week trains you to ignore it.
- Asserts two things: the run reached **GitHub Actions** (`event: workflow_dispatch`; if the stamps update with no GH run, the relay did not take and it is spawning on Render again), and it **set auto alerts for a REAL user** — `get_allowed_users()` only, because the synthetic account's alerts are exactly what masked this on Aug 15. Unreachable API/gist prints `NOT VERIFIED`, never a clean pass.
- **🔴 Two scope bugs while writing it, both already in this file's rule list**: I invented a `_gist_json()` helper that does not exist (the real one is `_gist_all()`, returning file METADATA needing a truncation-aware parse), and used `get_config`/`et_today`/`get_allowed_users` as if module-level when canary.py imports them function-locally. It would have `NameError`d on the one Saturday it mattered. **Run a new check once before trusting it.**
- Guard: `TestWeeklyRelayCheck` — 7 cases incl. the exact Aug 15 failure, that a SYNTHETIC-account alert does not satisfy it, and that yesterday's alerts do not count. Patches `config_manager`, not `canary`, because the imports are function-local.

### 🔴 GitHub's `created=>DATE` EXCLUDES that date — the canary check could never pass (Aug 22)
- `canary.check_weekly_relay` queried `runs?created=>{today}`. **Verified against the live API: `created=>2026-08-22` returns 0 runs; `created=>=2026-08-22` returns 1.** So `weekly.on_github` reported "the weekly run did NOT reach GitHub Actions" **every single time** — it has been a false alarm since it was written, and `check_selfheal_health` was looking a day short for the same reason. Both now use `>=`.
- **A monitor that cries wolf is worse than no monitor** — it trains you to ignore the one time it is right. That is the same reasoning that makes these checks silent on days they have nothing to verify.

### 🔴 THIRD wrong-store conclusion in one session (Aug 22) — always name the store you read
- I reported `data_quality.json` "stuck at 2026-08-19" and the prescreener silently failing. **It was not.** Supabase holds `2026-08-21` — current, because no prescreener runs on a Saturday. I had read the **Gist** from a local shell whose `.env` has `SUPABASE_*` commented out, so I measured the rollback copy and called the app broken.
- The other two the same day: reading `documents` for files that live as `user_records` ROWS (reported every user's data as missing), and comparing `json.dumps` output when Postgres JSONB normalises numbers (reported false drift).
- **Rule: before reporting any stored value as missing, stale or wrong, state WHICH backend you read and confirm it is the one the writer used.** `get_storage_backend()` is environment-dependent, and a local shell is usually NOT the production surface.

### 🔴 Shallow copy + an in-place mutator = the write is SKIPPED (Aug 22, live)
- `mutate_gist_file`'s ROW branch did `current = dict(before)`. That shares the nested lists, and `add_alert`'s mutator appends **in place** (`alerts.setdefault(uid, []).append(entry)`) — so it mutated the very object `before` held, the `before.get(uid) != val` guard compared the list to **itself**, saw no change, and skipped the write.
- **Effect: every alert for a user who ALREADY had a row vanished with no error anywhere.** Alerts are the app's core feature. New users were unaffected (no prior row → the guard sees a real change), which is why it looked intermittent.
- **It only bit the ROW backend.** The Gist path re-parses JSON on every read and writes the whole blob unconditionally, so nothing aliases — no Gist-based test could catch it, and it appeared the instant Supabase went live.
- **The canary caught it; the application log did NOT.** `_auto_set_pick_alerts` logged `set 4 alert(s) across 2 user(s)` — that count tallies calls that did not RAISE, not calls that PERSISTED. **Rule: a "wrote N" log line is not evidence of persistence unless it read back.**
- Fix: `copy.deepcopy(before)`. **Rule: any read-modify-write that keeps a `before` snapshot to detect changes must DEEP copy it — a mutator is free to mutate nested values in place, and most of this repo's do.**
- `mutate_user_record` is unaffected — it writes unconditionally, so there is no change-guard to alias against.
- Guard: `TestRowMutateSurvivesInPlaceMutators`, verified failing against the shallow copy, plus non-regression that a genuinely unchanged row still writes NOTHING (a wasted PATCH counts against GitHub's secondary rate limit, which has cost this project data).

### Reconciling two stores — read the RIGHT table, compare VALUES (Aug 22)
- After the key was fixed, Supabase's copy was 3 days stale, so both stores held unique data. `scripts/reconcile_storage.py` applies **one strategy per file** — `GIST_WINS` for the 7 the Gist owned, `KEEP_SUPABASE` for `usage_counts.json` (it only ever existed there), and a real **MERGE** for `price_alerts` (union per chat_id, keyed on ticker+direction+target+timestamp so a re-arm is not collapsed) and `traffic_hours` (**SUM** the counters — each hit is written once to whichever backend was live, so the sides are DISJOINT streams; this is the Aug 19 807-vs-154 finding).
- **🔴 `SupabaseBackend.read()` hits `documents`; user-keyed files live as ROWS in `user_records` and need `read_all_users()`.** My first comparison used `read()` for everything and reported all six user-keyed files as **0 bytes on Supabase** — I read that as "every user's data is missing" and nearly rolled back a healthy store. `_sb_read()` now routes per file type. **Rule: when comparing backends, confirm you are querying the table the data actually lives in.**
- **🔴 Compare VALUES, not serialised JSON.** Postgres JSONB normalises numbers (`220.0` → `220`), so `json.dumps` comparison reported `user_trades.json` as 30 bytes "smaller" and therefore drifted. The per-key diff found **no differing keys at all**. Byte counts say two copies disagree, never how — diff before concluding.
- **A Supabase SUPERSET is the expected end state**, not data loss: it holds everything the Gist has plus the merged rows. The check now distinguishes that (exit 0) from genuine gist-only content (exit 1). Reporting a healthy superset as "the Gist is newer, migrate now" would walk the next reader straight into an unnecessary rollback.
- **`write_user(..., expected_version=None)` is INSERT-IF-ABSENT** — it silently skips existing rows, which is why re-running `migrate_to_supabase.py` could never repair a stale copy. The reconciler reads the current version first and passes it, so CAS overwrites.

### 🔴 "Wired" is not "working" — the Aug 19 Supabase wiring broke every per-user WRITE
- `d11a1c9` pointed 8 workflows at Supabase. I verified it two ways — the migration read every row back, and the workflows *declared* the env vars. **Neither proves a WRITE.** `user_records` had RLS enabled with no policy for the key in use, so every per-user write threw `42501 new row violates row-level security policy` while SELECT stayed green (**RLS makes SELECT return fewer rows, not an error** — which is exactly why a read-only probe cannot detect it).
- **Blast radius: the synthetic-user bot opened ZERO positions for two days across 30 consecutive "success" runs** (`⚠️ paper YUM skipped: …42501` per ticker, then `held all (real: [], paper: [])`). Failures were per-ticker and swallowed, so the workflow stayed green.
- **It also produced a LIVE split-brain — the very thing `d11a1c9` claimed to close.** `documents` IS writable, so `daily_run` reported `Using SupabaseBackend` and saved picks to Supabase, while Render + synthetic_user + canary failed verification and fell back to the **Gist**. So user data never left the Gist and **the ~30-user truncation wall was never actually lifted.**
- **self_heal caught and fixed it autonomously** (`ca03822`): `SupabaseBackend._verify_write_access()` now runs at construction, deletes-then-inserts a disposable `__write_probe__` row so the INSERT is always a genuine attempt, and fails closed with a message naming the `sb_secret_` service-role key. Reviewed and kept — it is the check that was missing.
- **Operator checks: `scripts/verify_storage.py`** (real per-user round trip on a disposable row, cleans up, exits non-zero on configured-but-unusable), **`.github/workflows/verify_storage.yml`** (same four secrets, manual dispatch), and **`/health` now reports `storage`** — a fixed enum `gist|supabase|unavailable`, never an id/url/token. The allowlist guard skips that field for its banned-substring scan and pins the enum instead, so `gist` is legal as a VALUE while `gist_id` stays banned.
- **Rule: after pointing a component at a new backend, exercise the WRITE PATH THAT COMPONENT ACTUALLY USES.** Reads, env-var presence and a green workflow all prove nothing. Same family as `committed ≠ deployed`.

### Verify data-source fixes WITHOUT triggering the morning run (Aug 15)
- **`.github/workflows/input_audit.yml` (`workflow_dispatch` only) runs `scripts/input_audit.py` on CI — READ-ONLY, no sends, no writes.** Confirming a screener/pick-input fix used to mean triggering the morning run, which **sends picks to real users and is NOT idempotent** — so verification cost every user a duplicate message. The prescreener is no substitute: it is stocks + crypto only and touches neither commodities nor options.
- **It is also the arbiter for "is this local failure real?"** — this Mac's TLS proxy breaks yfinance (curl_cffi bundles its own CA), so a local DEAD row proves nothing. CI is the authority. It cuts both ways: the options failure is REAL on CI, and is *worse* there than locally because of the IP block.
- Manual only, deliberately — it is a diagnostic, not a monitor; the canary and full sweep are the monitors.
- **Probe the PAID endpoint, not a free one on the same host.** `Polygon` (reference tickers, free) returns `HTTP 200` while `Polygon options snap` 403s — probing the free endpoint and calling Polygon "ok" is exactly what let the options chain look healthy while failing on every call. **Rule: a probe must call the endpoint the feature actually uses.**
- Gotcha hit while writing it: the gist secret is **`GH_GIST_TOKEN`**, not `GIST_TOKEN`. The wrong name produced a `401` that read as "GitHub Gist DEAD — all storage" on a run where storage was fine.

### 🔴 Long-term picks reached real users with NO alerts — and the entry alert was eating the stop (Aug 15)
- **Found by asking "is the alert working for ALL asset classes?" and then chasing ATTRIBUTION.** Production looked fine: every pick on 2026-08-14 had an auto alert. Splitting by account destroyed that: **MRK (stocks LT) and TLT (ETF LT) had NO alert for either real user**; the alerts existed only on the **synthetic test account**, because the bot LOGS positions and `trade_logger` backfills a stop from `stop_loss_pct` (`135.59 × 0.95 = 128.8105`, exact). KMI looked covered only by coincidence — it was also an ST pick, so the alert was the ST leg's stop. **The robot's activity was masking a hole real users had. Rule: when verifying coverage, split production evidence by REAL vs test account — an aggregate hides exactly the gap you are looking for.**
- **Three reasonable rules combined into total silence**: (1) LT picks carry no `stop_loss` by design; (2) the entry alert only arms at `≥1%` above entry so it cannot insta-fire; (3) `_auto_set_pick_alerts` runs **ONCE**, at publication — the exact moment price is by definition within the 2-3% entry window. So the LT entry alert essentially never armed and was never re-checked. **"No stop" was never meant to mean "no alert".**
- **🔴 SEPARATE LIVE BUG found while fixing it: only ONE auto "below" alert could exist per ticker, so the entry alert SILENTLY DESTROYED THE STOP.** `add_alert(auto=True)` replaced any existing auto alert matching ticker+direction — and agent sets the stop first, then the entry alert, both "below". Any ST pick trading ≥1% above entry lost its stop alert. It bit exactly the picks that were running.
- **Fix: auto alerts now carry a `kind`** (`"stop"` | `"entry"` | `"invalidation"`, `price_alert_manager.DEFAULT_AUTO_KIND = "stop"`), and the auto-replace matches **ticker+direction+kind**, so different purposes coexist while true duplicates still collapse. **Legacy alerts have no `kind` and are treated as `"stop"`** — which is what every auto alert was — so a new entry alert cannot clobber one written before the field existed.
- **`agent.LT_INVALIDATION_PCT = 15.0`** — every LT pick now gets an unconditional "below" alert 15% under entry. **It is NOT a stop and must never read as one**: a multi-year thesis should survive an ordinary drawdown; this says "the thesis may be broken". **Skipped when the same ticker already took a real ST stop this run** (KMI) — the tight level is the actionable one and a second line is noise.
- **`agent._lt_rearm_picks()` + `LT_REARM_DAYS = 5`** — each morning re-offers entry alerts for this week's LT picks that could not arm on publication day, sourced from the **existing `weekly_picks.json`** (no new storage). Idempotent: `add_alert` collapses same ticker+direction+kind, so an armed alert is a no-op. Today's pick of a ticker always **supersedes** an older entry level. Wrapped in try/except — alerting enhancements must never break the morning run.
- Guard: `tests/test_lt_alert_coverage.py` — **10 of 13 verified failing against the reverted code**, incl. the exact MRK case, the stop-destruction bug, legacy kind-less alerts, the KMI ST+LT collision, re-arm timing, staleness, and that a broken weekly store returns `[]`.
- **A stub narrower than production hides a signature change**: the existing `add_alert` stub in `test_agent_helpers.py` lacked `kind`, so the new call raised `unexpected keyword argument` into the caller's catch-all and produced **zero alerts** while the tests reported only a wrong count. Same lesson as the traffic-tracker stub. **Rule: a stub must accept everything production accepts.**

### Bug pattern: the "dynamic" stock universe was silently frozen (Jun 28)
- `screener.get_stock_universe()` is meant to fetch the LIVE S&P 500 + Nasdaq-100 + MidCap 400 constituents so new public companies (e.g. SPCX after its Jun 2026 IPO) auto-enter the screener — the app's freshness does NOT depend on the model's training cutoff. But all sources had broken: the datahub.io CSV URL 404s, and **Wikipedia 403s any request without a browser `User-Agent`**. So it silently fell back to the 423-ticker hardcoded `FALLBACK_TICKERS` — the universe was frozen.
- Fix: S&P 500 from the GitHub mirror `raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv`; Wikipedia via `_wiki_symbols(url)` which sets `_BROWSER_UA` and **scans all tables for the one with a symbol/ticker column + >50 rows** (the old code hardcoded table index `[0]`/`[4]`, which breaks when the page layout shifts). Now returns 600 live tickers, cached 7d.
- **Rule: any `pd.read_html`/`read_csv` on a public site must send `_BROWSER_UA` (Wikipedia/most sites 403 the default UA) and select tables by COLUMN content, never a hardcoded index. A silent fallback to a static list = stale picks; log loudly and keep a mocked test.**
- **Recent IPOs / hot names surface before index inclusion** via `screener._high_interest_tickers()` — Yahoo predefined screens (`most_actives` + `day_gainers`, via `yf.screen()`), filtered to plain equities (`_TICKER_RE`, drops crypto/futures). Injected BEFORE MidCap-400 so they survive the 600 cap. This is why a just-IPO'd name (e.g. SPCX) gets scanned without waiting weeks for S&P/Nasdaq membership. Needs yfinance with `screen()` (≥0.2.54; the `hasattr` guard degrades to [] otherwise). **The whole point: discovery is dynamic and NOT tied to the model's training cutoff — never hardcode "current" tickers.**

### Release-hardening (5-agent pre-public audit, Jun 28) — batch 1 done
- **Global JSON error handler**: `webhook.py @app.errorhandler(Exception)` returns JSON (HTTPException keeps its code; else 500 + logged) so the mini-app's `response.json()` never hits HTML. Rule: never let an endpoint return Flask's default HTML error.
- **`nan` price guard at the SOURCE modules too**: `price_checker.py` (3 sites) + `market_data._yf_price` now use `if price and price > 0` (the `_is_pos` guard wasn't only an alert-layer concern). Any new `fast_info.last_price` read must do this — `nan` is truthy.
- **`/health` returns `{"status","commit","branch"}` and NOTHING else** — it's unauthenticated; never serialize the config dict (allowlist/admin id) to it. The commit comes from `RENDER_GIT_COMMIT` (set automatically by Render) and is safe because the repo is public. **Verify a deploy with `curl -s https://stock-agent-enqx.onrender.com/health` and compare `commit` to `git rev-parse --short HEAD`** — without it, a service running today's code and one running last week's are indistinguishable, which is how the Aug 11 keep-warm gate was believed live for hours while the old self-ping was still serving. PiQValet's `preflight.py` is the same pattern, added after a duplicate service silently took over its auto-deploys and served hours-old code behind a healthy 200. Guard: `test_health_does_not_leak_config` asserts an ALLOWLIST of keys plus a banned-substring scan, not exact equality — the old `data == {"status":"ok"}` broke on any legitimate addition, which invites weakening the whole check.
- **🔴 "Committed and pushed" is not "deployed", and until Aug 11 there was no way to tell them apart.** A green CI run and a pushed commit say nothing about what Render is serving. Check `/health`'s `commit` before claiming a fix is live. Related: **`RENDER_API_KEY` IS NOW IN `.env` (2026-09-14)** alongside `RENDER_SERVICE_ID` and `RENDER_OWNER_ID`, so deploy status, events and build logs ARE readable from a session. Three places in this file used to say otherwise; they were corrected together.
- **IDOR rule: mutating endpoints use the AUTHENTICATED chat_id, never a client-supplied `chat_id` body/param** (seed_backtest was overriding it). Same root cause as the auth gap below.
- **Anthropic client**: `anthropic.Anthropic(timeout=60, max_retries=2)` — the SDK default (~600s×2) can hang the whole morning run.
- **Cron-secret compares use `hmac.compare_digest`** (timing-safe).
- **Every per-user broadcast loop body must be try/except-wrapped** so one user's failure can't abort delivery for the rest (run_midday_check was missing it).
- **Gunicorn: `--workers 1 --threads 8`** (Procfile + render.yaml were 1 vs 4) — one copy of pandas avoids 512MB OOM; threads give concurrency for I/O-bound handlers + coherent in-memory caches.
- **Auth (FIXED batch 2)**: `_miniapp_auth` now verifies the Telegram `initData` HMAC (`_verify_init_data`: secret=HMAC("WebAppData", bot_token), compare to `hash`) and trusts ONLY the verified user id — never a client `chat_id` param (which was forgeable → account takeover). Enforced in production (bot token set); param fallback only in dev/tests (no token). Emergency valve `MINIAPP_AUTH_DISABLED=1` reverts to param auth without a redeploy. Webhook secret-token verification is opt-in via `TELEGRAM_WEBHOOK_SECRET` (set it + re-register via /register). Tests bypass HMAC via a conftest fixture (the real verifier is tested directly in TestMiniappAuthSecurity).
- **Storage concurrency (FIXED batch 3)**: per-user saves go through `config_manager._update_user_keyed_file` (and shared files through `mutate_gist_file`) — a per-file `threading.Lock` + `GistBackend.read_strict` (RAISES on fetch error, vs old `read()` returning None). This kills (a) the catastrophic "a transient read fails → `or {}` → write erases ALL users" clobber, and (b) cross-user lost-updates (re-read fresh + merge only this uid; gunicorn `--workers 1` means the lock serializes all web-side mutations). Refactored: save_user_trade_log / save_user_paper / save_user_config / reset_user_config, and price_alert_manager add_alert / remove_alert. **Rule: never `_load_gist_file(F) or {}` then write — use `_update_user_keyed_file`/`mutate_gist_file`.** RESIDUAL (acceptable, documented): same-user mutation racing across processes (web vs the GitHub-Actions jobs) is still last-writer-wins — the full fix is etag/If-Match or a row store; `buy_counts` increments can still lose (cosmetic).

### Bug pattern: read-after-write LAG defeats the merge → cross-user lost update (Aug 3, FIXED)
- The batch-3 protections above are NOT sufficient on their own. The per-file lock serializes our own writes and `read_strict` raises on fetch errors — but **neither protects against GitHub's read-after-write lag**: a fresh `GET` moments after a `PATCH` can still return the PRE-write copy. That stale copy then becomes the merge base for the NEXT user's write, silently erasing the previous one.
- **Observed live**: tagging the owner's 34 trades then the test account's 4 (two `_update_user_keyed_file` calls, different uids, ~1s apart) left the owner's tags **completely gone** while the test account's persisted. Nothing errored.
- **Fix**: `_record_write()` remembers what we just wrote per `(file, uid)`; `_reapply_recent_writes()` re-applies any echo the server hasn't shown us yet before merging the new value. Costs **no extra network calls**. `_WRITE_ECHO_TTL = 30s` — deliberately tight so a genuinely newer write from another process (GH Actions) isn't stomped once the echo expires.
- **Rule: any read-modify-write against the Gist must assume the read may be one write stale.** Guard: `tests/test_storage_lost_update.py` uses a `_LaggyGist` whose reads lag one write behind — verified it FAILS without the fix (2 failed) and passes with it. Also verified live: 3 rapid cross-user writes all survived.

### Gist scaling limits — the real migration trigger is ~75 users, not 10k (Aug 3)
- **GitHub truncates gist file content over ~1 MB** in the API response (`truncated: true` + a `raw_url`). `GistBackend` read `content` blindly, so past that point it parsed PARTIAL JSON — on the swallowing `read()` path that looks like "file missing" and invites a clobber. Fixed: `storage._gist_content(meta, headers)` refetches via `raw_url` when truncated; both `read` and `read_strict` route through it. Guard: `tests/test_gist_truncation.py`.
- **🔴 RE-MEASURED Aug 19 — the runway is HALF what this said.** `price_alerts.json` is now **33.1 KB/user** (was 13.4) → 1 MB at **~30 users**; `user_trades.json` **17.7 KB/user** → **~56**. Per-user alert volume roughly doubled as history accumulated, so **any figure here decays — re-measure before trusting it.** The old note said "migrate at ~50 users"; at 50 the alerts file is already 1.66 MB and TRUNCATED. Those remain the first hard walls, well before any 5,000 req/hr concern.
- **🔴 Truncation is NOT a clean error.** GitHub returns partial JSON; the swallowing read path reads that as "file missing" and the next write erases every other user. The wall arrives as data loss, not a 500.
- **Tripwire**: canary `check_storage_headroom()` fails when the largest gist file passes **700 KB** (~70% of the limit) so the wall is visible in advance instead of arriving as corruption.
- **🔴 DECIDED (owner, Aug 19): Supabase is the DESTINATION — do not argue for reverting to the Gist.** *"we moved from gist to supabase for a reason long back. dont just revert it thinking its just 1 user app… once i market this in groups this might explode."* Growth from a group share is non-linear and the wall is ~30 users, so the migration is infrastructure to finish, not a someday. **Order (getting it wrong IS the Aug 19 outage): confirm the Supabase project is the right one → apply `supabase_schema.sql` → `migrate_to_supabase.py --dry-run` → run it for real → THEN set the env vars → confirm `[storage] Using SupabaseBackend.` clean.** `_verify_schema()` fails closed, so a half-done migration falls back to Gist rather than breaking; it supports the migration, it does not block it.
- **Historically, why it stayed dormant**: at a handful of users the Gist is genuinely the right tool — free, no infra, and its **revision history is what recovered the Aug 3 data-loss incident** (no free-tier Postgres gives that as easily). The `StorageBackend` seam (`supports_rows`/`read_user`/`write_user`/`read_all_users` + `mutate_user_record` + `scripts/migrate_to_supabase.py`) means the future swap is ~1 class + a script, so there is no lock-in cost to waiting.
- **⚠️ `SUPABASE_URL`/`SUPABASE_KEY` are commented out in `.env` deliberately.** Wiring `get_storage_backend()` this session made those vars *actually* take effect for the first time (the app had hardcoded `GistBackend()` everywhere), so setting them silently switched local runs to a Supabase project belonging to a DIFFERENT app that held stale Jun-7 StockPulz data. **Never set them until a verified migration has run.**

### ✅ Supabase migration COMPLETED (Aug 19) — storage is now rows, not one shared blob
- **Why it finally happened**: the Gist wall was re-measured at **~30 users** (`price_alerts.json` 33.1 KB/user), and truncation there is silent data loss, not an error. Owner: *"once i market this in groups this might explode."*
- **What was actually wrong all along**: the schema had been applied "long back" — but an OLDER revision containing only `documents`. `user_records` and `upsert_user_record()` arrived in the Aug 3 commit and were never applied. Every error named `user_records`; not one named `documents`. **That is why "the schema was never applied" was wrong — it was a revision behind.**
- Migration: **16 documents + 15 user rows, verified by reading back**, then independently re-verified against the Gist (content identical, all 11 real-user records byte-for-byte). The Gist is untouched — rollback is still just unsetting the two env vars.
- **⚠️ `documents.updated_at` is meaningless for UPDATED rows**: the schema's `default now()` fires on INSERT only, so an upsert never refreshes it. June timestamps on migrated blobs are expected — **compare CONTENT, never the timestamp.**
- **🔴 The split-brain this closed.** SUPABASE_* was on Render but in NO workflow, so the web service wrote to Supabase while GH Actions wrote to the Gist. Same file, two stores: `traffic_hours.json` held 807 hits in one and 154 in the other (**disjoint** event streams — each hit is written once to whichever backend was live, so they had to be MERGED, not overwritten; a straight overwrite would have lost all 154). And **`usage_counts.json` existed ONLY in Supabase — which is why I reported the usage counter dead on Aug 19 while it had been working since Aug 15. I was reading the wrong store.**
- **The env vars live in a SHARED Render env group also linked to QuizMania** — 39 keys, most of them QuizMania's (`BREVO_*`, `SMTP_*`, `APIFY_TOKEN`, `GOOGLE_CLIENT_*`, `DATABASE_URL`). **Never "clean up" that group**; StockPulz reads none of those and deleting them breaks the other app. Prefer service-level vars, which override the group.
- **Use the `sb_secret_` key, never `sb_publishable_`.** Measured: the publishable key sees `user_records` with **0 rows** (RLS blocks it) rather than erroring — storage would look healthy and silently read empty and write nothing. **The worst failure mode available.**
- **Wired into the 8 storage-touching workflows; `test.yml` DELIBERATELY EXCLUDED** — it runs with `fake_gist_token`/`fake_gist_id` so the suite can never reach production, and real creds there would let 1276 tests write to the live database. Guard: `tests/test_workflow_storage_env.py` (8 of 11 verified failing before wiring) asserts every storage workflow declares SUPABASE_*, that `test.yml` never does, that values come from `secrets.` and not hardcoded, and that the Gist creds remain as the rollback path.

### 🔴 LIVE OUTAGE: a half-configured Supabase silently took over ALL storage (Aug 19)
- **`SUPABASE_URL` + `SUPABASE_KEY` were set on Render** while `supabase_schema.sql` had never been applied. `SupabaseBackend()` construction SUCCEEDS (the client is lazy), so it became the storage backend and **every per-user read then failed**, one swallowed log line at a time: `Could not find the table 'public.user_records' in the schema cache`. Measured in a 45-minute window on production: **40 failures on `user_trades.json`, 18 on `user_configs.json`, 4 each on `price_alerts` and `backtest_trades`** — while the mini-app and bot showed nothing and no monitor went red.
- **This is the exact hazard already written in this file** ("`SUPABASE_URL`/`KEY` are commented out in `.env` DELIBERATELY … never set them until a verified migration has run"). The rule existed; the env var was set anyway.
- **It also CORRECTS the Aug 15 diagnosis.** The Saturday weekly run set zero alerts for THIS reason, not because `_current_price` failed from Render's IP. The relay fix is still right (run_morning belongs on GH Actions) but it fixed the architecture, not the cause. **A well-supported hypothesis is not a cause — I should have said "unconfirmed" until the logs were readable.**
- **Why only Render**: GitHub Actions has no `SUPABASE_*`, so the prescreener, morning delivery and evaluator kept using the Gist and looked perfectly healthy. **Rule: when one execution surface misbehaves and another does not, compare their ENVIRONMENTS before theorising about the network.**
- **Fix (code): `SupabaseBackend._verify_schema()` runs in `__init__`** and raises unless BOTH `documents` and `user_records` exist. `get_storage_backend()` already falls back to Gist when construction raises — it never got the chance. A timeout or unreachable host also raises: a backend that cannot be verified must not be trusted with storage while a working Gist is available. Probes are per-table with a bounded `join(timeout)` so a hung client cannot stall boot.
- **Fix (config): unset both vars on Render.** The Gist is never modified, so rollback is instant and lossless.
- Guard: `TestSupabaseSchemaGuard` — 5 of 6 verified failing against the un-guarded code, including that `get_storage_backend()` falls back to Gist when init raises, and that a hung probe times out instead of blocking startup.
- **⚠️ A read-only `RENDER_API_KEY` cannot fix this.** It reads `/v1/logs`, `/v1/services/{id}`, `/v1/services/{id}/events` and — **corrected Aug 19** — `/v1/services` DOES list every service with id, plan, url and suspension state (an earlier note here claimed it returned empty; it does not, and it is the fastest way to find a service id or spot a suspended app). `/v1/env-groups` and the per-service **env-var list** still return empty, and `DELETE .../env-vars/SUPABASE_URL` returns **404**. Clearing or reading env vars needs the dashboard.

### Supabase migration — row-per-user storage (Aug 3, BUILT + DORMANT)
- **Why**: the Gist can only rewrite a WHOLE file, so saving one user rewrites the blob every other user shares. That is the root of both storage data-loss classes, and it is unfixable there — the Gist API has **no compare-and-swap** (verified: `PATCH` with `If-Match` returns **400** for a valid OR wrong ETag; only conditional READS work).
- **Schema** (`supabase_schema.sql`, run once in the SQL editor): `documents` (whole-blob files) + `user_records` (**one row per user**, `primary key (filename, chat_id)`, with a `version` column) + `upsert_user_record()` which returns NULL on version mismatch = **true CAS**.
- **Backend**: `storage.SupabaseBackend` gained `supports_rows()/read_user/write_user/read_all_users` + a non-swallowing `read_strict`. `config_manager` now resolves through `get_storage_backend()` — **it previously hardcoded `GistBackend()` everywhere, so the documented "upgrade path" was dead code and setting the env vars did nothing.**
- **`config_manager.USER_KEYED_FILES`** lists the chat_id-keyed files that become rows. `_load_gist_file` reassembles `{chat_id: record}` from rows so every existing caller is unchanged.
- **DORMANT until `SUPABASE_URL` + `SUPABASE_KEY` are set** — with them unset `get_storage_backend()` returns `GistBackend`, `supports_rows()` is False, and every path is byte-identical to before (verified: 715 tests green, dormancy asserted).
- **Migration**: `scripts/migrate_to_supabase.py` (`--dry-run` first). READ-ONLY on the Gist, verifies every doc/row by reading back, and refuses to run without the env vars. **Rollback = unset the env vars** (the Gist is never modified).
- **`mutate_gist_file` is ALSO row-aware** — required, not optional. `price_alerts.json` is USER-KEYED but `add_alert`/`remove_alert` go through `mutate_gist_file`; on a row backend that would have written the whole-blob `documents` table while readers reassembled from `user_records` rows — alerts written to one place, read from another, **silently broken on switchover and green in every Gist-based test**. It now reassembles rows, runs the mutator on the familiar `{chat_id: value}` mapping, and persists only the rows that changed. Guard: `TestMutateGistFileIsRowAware`.
- **Rule: any NEW per-user read-modify-write must use `mutate_user_record`** — on rows it retries the mutator on a CAS conflict instead of clobbering; on the Gist it still shrinks the window.
- NOTE: the dry run surfaced legacy junk keys in `price_alerts.json` (`_history__history_…`, from an old recursion bug — the iteration site is guarded now). Worth pruning before switching over so garbage isn't carried into the new store.

### Same-user CROSS-PROCESS race → use `mutate_user_record` (Aug 3, partially fixed)
- **There is NO server-side compare-and-swap on Gists.** Verified empirically: `PATCH` with `If-Match` returns **400 whether the ETag is valid or wrong**; only conditional READS work (`If-None-Match` → 304). So optimistic locking is impossible at the API level.
- **The racy pattern** is `log = load_user_trade_log(uid)` … seconds of work (price fetches, LLM calls) … `save_user_trade_log(uid, log)`. Another PROCESS (a GitHub-Actions job) writing the same user in that window is silently clobbered. This is real, not theoretical — scheduled jobs write real users' trade logs (`agent.py:1971, 3254`) and configs (`:3054, :4644`).
- **Fix = `config_manager.mutate_user_record(file, uid, mutator)`** (and the `mutate_user_trade_log` shorthand): the mutator runs on a FRESH read taken microseconds before the write, instead of on a snapshot the caller took earlier. Shrinks the window from seconds to milliseconds. `close_trade` is migrated; guard: `TestSameUserCrossProcessRace`.
- **Rule: any NEW per-user read-modify-write must use `mutate_user_record`, never `load_*` → modify → `save_*`.**
- **RESIDUAL CLOSED (Aug 5)** — the three deferred sites were converted, plus five more found by scanning the same class:
  - `trade_logger`: `add_holding`, `open_trades`, `check_and_close_trades`, `remove_holding` (`close_trade` was already done).
  - `paper_trader`: all 6 writers via the `_mutate_paper()` helper (`paper_buy/sell/add_cash/reset/remove_history/cancel`).
  - `agent.py`: both notification-flag jobs via `_persist_notify_flags(uid, trades, flag_names)` — only the flags are re-applied to the fresh record, never a whole stale snapshot.
  - **`config_manager.update_user_config` / `update_user_config_multi`** — these were the app's most-called writers (~53 call sites: every settings toggle, budget change, preference flip) and used the FORBIDDEN `_load_gist_file(F) or {}` → `_write_gist_file(F, whole_file)` pattern. `_load_gist_file` swallows a transient read error and returns None, so one failed read wrote `{this_user: …}` and **erased every other user's config**. Now route through `mutate_user_record` (read_strict raises instead of clobbering).
  - **`price_alert_manager.check_alerts` / `clear_alerts`** — same forbidden pattern, and `check_alerts` held the whole-file snapshot across one price fetch PER TICKER (seconds), so an alert added from the mini-app in that window was erased. Now re-derives against a fresh read: `_alert_key(a)` = `(ticker, direction, target)` identifies exactly what fired, everything else is kept as it stands at write time. History + user list are mutated in ONE `mutate_gist_file` (both are top-level keys, so `mutate_user_record` alone can't cover them).
- **`config_manager.NO_WRITE`** — a mutator returns this sentinel INSTEAD of a record to mean "nothing changed, don't write". Reject paths (insufficient paper cash, position not found, no-op `add_holding`) must use it: a wasted Gist PATCH counts against GitHub's secondary rate limit, which is what wiped data during the full-sweep incident. Guard: the `writes nothing` tests in `TestConvertedReadModifyWriteSites`.
- **Pattern for converting a load→modify→save site**: hoist the read-only prep (price fetches, pick lookup, user settings, message building, and any Telegram send) OUTSIDE the mutator — it must run exactly once and must not re-run on a CAS retry — then do ONLY the record mutation inside. If the decision depends on the record (share counts, duplicate checks, list indices), that decision moves inside too, or it is made against a stale snapshot. Log AFTER the write lands, never inside the mutator.
- **CLASS FULLY CLOSED (Aug 5, second pass)** — the command/web layer too. 24 trade-log sites: bot_commands.py (10), cmd_trade_exec.py (4), cmd_trades.py (3), webhook.py (3), cmd_settings.py (2), cmd_admin.py (1 — missed by the first scan because it imported `save_user_trade_log as _save`; **grep for aliased imports, not just the bare name**), scripts/fix_ticker.py (1). Plus the last 4 whole-file writers in config_manager: `add_pending_user`, `remove_pending_user`, `save_backtest_trades`, `increment_buy_count`.
- **`grep -rn "save_user_trade_log(" *.py scripts/*.py` must return ONLY `clear_trade_log.py`** (a deliberate blind wipe, not a read-modify-write). That is the invariant to keep.
- **What the conversion actually buys, per site** (be honest about this): on a BLOB backend `mutate_user_record` SHRINKS the window, it does not close it. The measurable win is at sites with real PREP between load and save — `_execute_add` / `_execute_trim` fetch a live price there (seconds), which is where a concurrent scale-in was being erased. Sites with no prep (watchlist, `/fixticker`, level updates, notes) had a microsecond window either way; there the win is uniformity + the `NO_WRITE` no-op guard. **The race only truly closes on row-level CAS.** Guard: `TestCommandLayerIsMutatorForm` injects the concurrent write INSIDE the patched price fetch — verified it fails pre-conversion (3 failed) and passes after. A test that writes concurrently *before* calling the function proves nothing (it passed against the old code too — this was caught and rewritten).
- **`mutate_gist_file` also honours `NO_WRITE`** (added Aug 5). It previously wrote the sentinel OBJECT as the file contents — caught by `test_removing_a_missing_pending_user_writes_nothing`, which would have corrupted `pending_users.json` in production. Both mutators now support it.
- **`get_pending_users()` filters empty records** — on a row backend a removal writes an EMPTY record (rows are updated, not deleted), and that tombstone must not read back as somebody still awaiting approval.
- **The real fix remains row-level storage** — `supabase` is already a dependency; every converted site above gets true CAS automatically once `SUPABASE_*` is set, because `mutate_user_record`/`mutate_gist_file` both have row-aware branches.

- **LLM-cost endpoints must be rate-limited.** `webhook._rate_limited(chat_id, bucket, max_calls, window_sec)` is a per-user sliding-window limiter (in-process dict + `threading.Lock`; authoritative because `--workers 1`). `/api/miniapp/define` is gated at 20/min → 429. **Rule: any new endpoint that calls the Anthropic API (or any costly external) must wrap with `_rate_limited` before the call, and pass a distinct `bucket` name.** Inline `anthropic.Anthropic(...)` clients must set `timeout=` + `max_retries=` (matches llm_client).
- **Screener admits young IPOs for LT scoring.** The old `len(hist) < 30: continue` gate dropped any stock public for <30 trading days (e.g. SPCX) before it reached the fundamentals-driven `_long_term_score`, so the universe high-interest injection was wasted. Now `screener._bar_eligibility(n_bars)` → `(admit, compute_st)`: <10 bars rejected; 10-29 bars admitted with a zero ST score + `{"young_ipo": True}` (LT-eligible, no technicals); ≥30 full. So a recent IPO is *eligible* and scored honestly on Finnhub fundamentals — it surfaces only if its fundamentals/liquidity qualify (we don't force unproven names into BUY picks). `young_ipo` flag is available in `st_metrics` for the frontend to badge.

### Morning message UX (simplified Jul 1, 2026 — do not re-add clutter)
- **`formatters.build_picks_keyboard` is TWO buttons, not per-pick.** Deliberately collapsed from 14+ per-pick `📌 Log X` / `📡 Alert at $Y` rows + section dividers to `📊 Today's Picks — Log / Set Alert` (opens `/miniapp?tab=picks`) + `📄 Paper Trade`. The per-pick actions (Log via "I Bought This", Set Alert, Chart) live in the picks-tab pick sheet. **Rule: don't re-add per-pick buttons to the morning keyboard — route to the picks tab.** Returns `[]` with no mini-app URL.
- **Pick-sheet alert is a CUSTOM price**, not fixed-at-entry. The mini-app pick sheet's alert button calls `openWatchAlert(sym, entryPrice)` (the shared watchlist overlay), which takes an optional `defaultPrice` and guards `(_watchAlertsData || [])` so it works cross-tab. The old one-tap `setPickEntryAlert` (fixed at entry) was removed. **Rule: reuse `openWatchAlert` for any per-ticker alert UI — one overlay, custom price.**
- **Pick cards reflect alert STATE.** `_pickAlertBtnHtml(sym, entry)` renders `🔔 Alert $X` (amber) when an alert exists for the ticker, else `📡 Set Alert` (green); `_loadPickAlerts()` fetches `/api/miniapp/alerts` on picks-tab load (the watchlist tab already did) into `_watchAlertsData` and repaints every `[id^="alert-btn-"]` in place via `_repaintPickAlertBtns()` (no full re-render). The overlay's `🗑 Remove alert` button (`removeWatchAlert`, shown only when editing) resets it. **Rule: after any alert add/remove, optimistically update `_watchAlertsData` + `_repaintPickAlertBtns()` so the button flips immediately, then `_loadPickAlerts()` to reconcile.** NOTE: a manual alert replaces the morning run's auto stop alert for that ticker (one alert per ticker, by design).
- **Alert edit = ONE atomic replace, never two HTTP calls.** `add_alert(chat_id, ticker, price, replace=True)` drops ALL existing alerts for the ticker inside the single `mutate_gist_file` mutate, then appends the new one (bypasses the dup-rejection). `saveWatchAlert` calls `/api/miniapp/alerts` (add) with `replace: true` ONCE. **Rule: replacing a shared-Gist record must be one atomic mutate — a client-side remove-then-add (two requests) can drop the change to GitHub's read-after-write lag between requests** (this exact bug left the old alert price after an edit).
- **`auto=True` alerts must dedupe against MANUAL alerts at the same level, not just other auto ones.** The `add_alert` auto branch (system pick/stop alerts) originally only removed other `auto` alerts for the ticker+direction — so an auto pick-alert stacked a 2nd identical alert on top of a manual/synthetic one already at that target, and BOTH fired (the dup-ADM "above $84.00" fired twice, different `price_at_set`). Now the auto branch also drops a true duplicate `ticker+direction+target(±0.005)` regardless of the auto flag. **Rule: never let two alerts coexist at the same ticker+direction+target — the manual branch raises on it, replace drops all, and auto must collapse it too.** Guard: `TestAutoAlertDedup`.
- **"On Your Radar" shows movers only** (`abs(change_pct) >= 1.5` or has an active alert, cap 6) — not every watchlist ticker. Flat ±0.5% names are dropped as noise.
- Morning footer is ONE tip line (was two repeated paragraphs) pointing at the `📊 Today's Picks` button; the date uses a neutral `📅` (was the market-mood emoji, redundant with the Market line). Empty sections (Commodities/Options "no setup") were KEPT per owner preference.
- **ST/LT duplicate picks collapse to one card.** A ticker that's both a short-term trade AND a long-term hold renders ONCE in Short Term with a `· also a long-term hold → $<LT target> (<horizon>)` note; the duplicate LT card is dropped (`_lt_hold` map in `format_daily_message`). If every LT pick collapsed, the LT section shows a compact "shown above" line, not "no setups". **Rule: don't re-fork ST/LT dupes into two full cards.**
- **EOD position pricing must be partial-tolerant.** The EOD "📂 Your other positions" + Portfolio P&L sections silently vanished from a user's End-of-Day: `run_eod_summary` fetched position prices via `_download_prices(missing)`, which THREW on a single failed/rate-limited ticker (crypto 429) and the `except` then dropped ALL positions → the section filtered out (needs `current_prices.get(ticker)`). Fixed by using `market_data.get_live_prices` (per-ticker, crypto-aware, returns partial results). **Rule: any batch price fetch feeding a user-facing block must degrade per-ticker, never all-or-nothing.** The section shows P&L vs entry + a "stop hit" badge (EOD `_row` uses `price <= stop`, already correct).

### Scale hardening (Jun 28) — what's done vs deliberately deferred
- **Telegram 429 backpressure**: `telegram_api._retry_after_secs(resp)` reads `parameters.retry_after` (then the `Retry-After` header, capped 30s) and all 4 send paths (send_message, send_inline_keyboard, send_photo, async broadcast_all) sleep that long on 429 instead of the fixed RETRY_DELAY. **Rule: a new send path must handle 429 via `_retry_after_secs`, not a blind fixed retry.**
- **OHLCV cache**: `market_data.get_ohlcv` caches per `(ticker, days)` for `_OHLCV_TTL` (600s). Safe because chart callers fetch the live price separately — cached *historical bars* never stale a quote. Don't cache live-price functions this way (violates "live price always trumps stale").
- **Webhook dedup**: `webhook._is_duplicate_update(update_id)` (bounded in-process dict) drops Telegram retries of an already-handled update — prevents double position-logs / double replies when a slow handler (LLM) doesn't ack fast.
- **DEFERRED (not done, by design)**: full async-webhook backgrounding (ack-then-dispatch-in-thread) and converting the serial `for uid in _all_recipients(): send_message()` broadcast loops in agent.py to `broadcast_all`. At ~2 users these give ~no benefit and carry real regression risk on the core request path / live delivery; the `update_id` dedup already fixes the double-processing that backgrounding would. Revisit with load testing as concurrent users grow (the morning picks loop already uses `broadcast_all` as the template).

### Bug pattern: "NEAR STOP" must not mask a blown-through stop (Jul 2)
- The pre-market card showed BNB (−13.9% from entry, price $560 vs stop $645 — 13% BELOW its stop) as "⚠️ NEAR STOP". The badge condition was `price <= stop*1.03`, which is true for ANY price at/below stop, so a position that already blew through read "near". Worse, NO alert fired: `_check_hold_or_fold` only nudges in the −2%..−8%-from-entry band, so a position crashed past −8% / past its stop went silent.
- Fix: `agent._stop_badge(price, stop)` → `🔴 STOP HIT` when `price <= stop`, `⚠️ NEAR STOP` only when `stop < price <= stop*1.03` (used at both pre-market badge sites). AND `_check_hold_or_fold` fires a loud `🔴 STOP HIT` alert whenever `curr <= stop`, BEFORE the softer hold/fold window, with `continue` so a past-stop position doesn't also get the soft nudge. **Rule: any stop-proximity UI/alert must treat at/below-stop as a distinct, louder state than 'near' — never let a −13% position read 'near stop' or go unalerted.**
- **STOP HIT fires ONCE per breach episode, not daily (Jul 6).** The dedup key was `stophit_{uid}_{ticker}_{et_today}` → re-fired every morning for a position sitting past its stop (naggy, e.g. BNB for days). Now the key is date-less `stophit_{uid}_{ticker}` with a ~30d (`ttl_hours=720`) fire-once window; the branch where `curr_f > stop_f` (recovered above stop) calls `_clear_alerted(stophit_key)` to RE-ARM, so a fresh breach after a recovery alerts again. `_clear_alerted(key)` = `cache_delete(alerted:{key})` — the general "re-arm a dedup key on a new event" helper. Guard: `TestStopHitFireOnce` (fires→quiet→recover→re-fires + garbage never fires). **Rule: a persistent-state alert (stop breach, concentration) should fire once per episode and re-arm on state exit — not re-fire on a daily-keyed dedup.**

### CoinGecko free-tier rate limits — one cached fetch (Jul 2)
- CoinGecko's free tier (~30 calls/min) is shared across ALL our crypto price call sites (price_alerts, positions, watchlist, paper, screener). Uncoordinated per-coin calls were 429-ing (`[price_checker] CoinGecko call failed (429...)` seen in Render logs). **`price_checker.cg_prices(cg_ids)` is the ONE cached fetch**: batched `/simple/price`, a 60s in-process cache (`_CG_CACHE`, so each coin hits the network at most once/min regardless of how many callers ask), and a single 429 backoff (honors `Retry-After`, capped). `get_current_prices` + `price_alert_manager._current_price` route through it. **Rule: any new crypto-price CoinGecko `/simple/price` fetch must go through `cg_prices`, never a raw per-coin `requests.get`.** (Remaining raw call sites — webhook `_fast_quote` [has its own 60s `_quote_cache`], paper_trader, crypto_screener — can be migrated if 429s persist.)

### Bug pattern: overlapping backtest entries inflate N (Jul 1)
- `miniapp_backtest_pick` counted EVERY day within 2% of entry as a separate sim, so a stock that hovered near the entry level for 10 days produced ~10 overlapping "trades" from one real setup — inflating both wins and losses and making win rates look far more statistically robust than the handful of independent setups behind them (AMBA showed 0/21 that was really 0/3 distinct episodes).
- Fix: NON-OVERLAPPING trades — each entry starts one trade, then the scan skips to `exit_idx + 1` (past the target/stop hit, or past the 60-day window) so consecutive days of the same setup aren't re-counted. **Rule: any historical-simulation/backtest that scans a price series must advance past each trade's exit, never count overlapping entries — N must reflect independent trials.**

### Bug pattern: "moving X% today" must use live price, not daily bars (Jun 30)
- The watchlist big-move alert in `run_price_alerts` used `yf.download(period="2d", interval="1d")` and compared `iloc[-2]` vs `iloc[-1]` (daily close bars). Pre-market / at the open the "today" daily bar isn't formed, so it showed a **stale close** as the price and could report **yesterday's** move as today's — the giveaway was the same `(was $X)` two days running (AMZN "was $232.69" on consecutive days) while a held position (LRCX) rolled correctly.
- Fix: `agent._watch_move_quote(ticker)` → `(live_price, previous_close)` using the live price (prepost 1m bar → `get_live_price` fallback) + `fast_info.previous_close` — the SAME method as the pre-market positions card. **Rule: any "% today" / intraday-move display uses a LIVE price vs `previous_close`, never `iloc[-2]/[-1]` daily bars** (matches "live price always trumps stale").
- **Scope reminder that bit here:** `agent.py` imports `yfinance as yf` ONLY inside functions — a new MODULE-LEVEL helper that uses `yf` must `import yfinance as yf` itself, or it NameErrors (and a swallowing try/except turns that into a silently-dead feature). Same class as the config_manager `timezone` bug.
- **Watchlist move alerts re-fire on escalation bands, not once-flat-per-day.** The dedup key is `watch_move_{uid}_{ticker}_{date}_{band}` where `band = agent._move_band(pct)` = `±int(abs(pct)//3)` (±3% steps). So a ticker that crosses +3% then later +6% alerts twice (distinct bands), but never spams within a band; a reversal (+4% → −4%) is a different band and re-alerts. Was once-per-day-per-ticker, which silenced a mover that kept running past its first small alert. The other two gates are unchanged and by design: `abs(pct)<3` skip, and 30-min sampling (a spike that reverts between checks is never seen).

### Units & user-data hygiene (release polish, Jun 28)
- **Screener stop fields are PERCENTS, not fractions.** `screener.py` writes `atr_pct = atr/price*100` and `suggested_stop_pct = atr_pct*1.5` as percents (e.g. 7.5 == 7.5%). `position_sizer` needs a 0-1 fraction, so it normalizes via `_as_fraction(v)` (`v/100 if v>1 else v`). Before the fix every ATR-fallback stop was clamped to `_MAX_STOP_PCT` (0.20). **Rule: any consumer of `atr_pct`/`suggested_stop_pct` must normalize — don't assume a fraction.**
- **A pick's stop = `1.5 × ATR%` below entry** (volatility-based; `screener.suggested_stop_pct`), with a **flat 5%-below-entry fallback** (`ai_analyzer.py:1156`, `_ST_SECTIONS`) — but the fallback is **SHORT-TERM ONLY**. **Long-term picks intentionally have NO `stop_loss`** (the LT prompt says "No stop_loss needed" — a multi-year thesis isn't stopped out on short-term moves). So a null stop on an LT pick is BY DESIGN, not missing data. **Rule: render a null stop neutrally** (mini-app pick card: gray "— no stop" for LT, NOT a red `$—` which reads as broken); never backfill a stop onto a long-term pick. The bot morning card already omits the stop line for LT.
- **`_get_rsi` (agent.py) maps crypto to `-USD`** via `_SYMBOL_TO_CG_ID` before `yf.Ticker`, like every other yf call on user tickers (the take-profit nudge was getting garbage RSI for BTC/ETH).
- **Money settings go through `parse_money`, never `float()`.** `/api/miniapp/update_settings` used `float()` + bare-except → "$1.5k"/"5%" silently dropped while still returning `ok:true`. It now uses `parse_money` and returns a `warning` listing any unparseable field. **Rule: never `try: float(user_value) except: pass` — use `parse_money` and surface failures.**
- **User-supplied strings (Telegram name/photo_url) → DOM construction, never `innerHTML` interpolation.** The header avatar built an `<img onerror="...'${initials}'">` string; a quote in the display name broke out. Now uses `createElement` + `.src`/`.onerror`. **Rule: never interpolate `tg.initDataUnsafe.user.*` (or any user string) into an HTML template literal.**

### Morning message: empty sections COLLAPSE to one line (Aug 8 — supersedes the earlier "keep them" preference)
- Each silent section used to emit its own header. On a thin day that was **five lines announcing absence around one real pick** (measured: 25 lines / 1138 chars for a single BTC pick). Now they collapse to one: `📭 no setups today: 📈 Stocks ST · 🏦 Stocks LT · 📦 ETFs · 🛢 Commodities · 🎯 Options` → 17 lines / 989 chars, and the pick is the first thing on screen.
- **Only true silence collapses.** A section with picks renders in full; a section with NEAR-MISSES still gets its own header + list (that's real content). A section hidden by user preference (`show_crypto=False`) is not listed as quiet — it isn't theirs. Market-closed says "market closed" once instead of per section.
- **Rule: don't re-add a per-section "no setup today" header.** The `_quiet` list in `format_daily_message` is the one place absence is reported. Guard: `TestEmptySectionsCollapse`.

### 🔴 FOURTH occurrence of the UTC-vs-ET clock class — self-inflicted again (Aug 22)
- Fixing the tax holding period, I added `is_long_term_hold`/`days_until_long_term` defaulting to **`et_today()`**, while `miniapp_tax_lots` kept computing `days_held` from **`date.today()`**. Measured at 04:35 UTC: `date.today()=2026-08-21`, `et_today()=2026-08-22` — so `days_held` and `is_lt`/`days_to_lt` disagreed by a day for **4-5 hours every night**.
- **The rule was already written and I broke it while fixing a different money bug.** The endpoint now reads `et_today()` ONCE and passes it explicitly to both helpers, so the two cannot drift.
- Guard: `TestOneClock` **forces ET a day ahead of local**, reproducing the window at any hour rather than waiting for the calendar — the discipline from the Aug 11 buy-counts incident. Verified failing against the reverted code.
- **Its source scan strips comments AND strings first**: the fix's own comment mentions `date.today()` while explaining its removal, so a naive scan flags it. **That self-flagging trap has now appeared three times** (the CSS affordance scan, the holding-period re-fork scan, this one) — **any source scan whose subject is also discussed in prose must tokenise.**
- **🔴 I also pushed a RED commit (`c6a5b55`) — 3 failing tests — because the heredoc printed the failure and the `git commit` on the NEXT LINE ran anyway.** Second time in one session. **Chain the suite and the commit with `&&`, always.** It matters more here than in most repos: self_heal's merge gate is `pytest tests/ -q`, so a red `main` silently downgrades its autonomous fixes to "pushed to branch (tests red)".

### Money is not a price — `formatters._money()` (Aug 15)
- **`_p()` is the PRICE formatter**: magnitude-keyed, dropping to 4–8 decimals below $1 so sub-penny crypto renders honestly. It was also being used for MONEY, which put **`risk $0.9600/share`** in the live morning message where `$0.96` was meant. **Rule: `_p()` for prices, `_money()` for risk / P&L / totals.**
- `_money()` is 2 decimals with thousands grouping, and keeps going below a cent rather than rounding to `$0.00` — a sub-penny coin's per-unit risk genuinely IS a fraction of a cent, and showing a real non-zero amount as zero is the same class of lie `_is_pos`/`plausible_price` exist to prevent. None/NaN/inf render `—`.
- **Found a live gap underneath it: the risk was pre-rounded with `round(e - stop, 2)`.** On a sub-penny coin that becomes `0.00`, fails the `if risk_per_share > 0` guard, and **silently drops the ENTIRE risk + position-sizing line** — for exactly the picks where sizing matters most. The rounding is gone; `_money()` decides precision.
- Fixing that surfaced a third: `_qty_label` used `%g`, so a sub-penny quantity rendered **`2.083e+06 units`** in a chat message. It had never been visible because the line it lives on used to vanish. Now `2,083,333 units`. **A fix that reveals previously-dead output must be re-read as a whole line, not just diffed.**
- Guard: `TestMoneyIsNotFormattedLikeAPrice` + `TestSubPennyRiskLineNoLongerVanishes` — 8 of 10 verified failing against the reverted code, incl. that `_p()` keeps its sub-dollar precision (the skip-above level on the same line depends on it).

### `.env.example` is the env-var contract (Aug 15)
- **Generated from every `os.environ.get`/`os.getenv` call site, not from one machine's `.env`** — the app reads **44** vars and 24 of them existed only on Render, in CI, or as optional flags, written down nowhere. **Rule: a new env read must be added to `.env.example` in the same commit** — an undocumented var deploys as an empty string with no error.
- **Names and comments only; every key is empty.** `.env` is git-ignored and `.env.example` is committed, so a pasted secret is a secret published. Guard `tests/test_env_example.py` asserts no value is ever present AND that no value from the real `.env` appears as a substring.
- **⚠️ The obvious leak check cries wolf**: `^[A-Z_]+=.+` counts the trailing `# comment` as a value and fails a perfectly clean file. A value is a non-space, non-`#` char immediately after `=`.
- Captures the gotchas that have cost time: `GH_GIST_TOKEN` is not `GIST_TOKEN`; `CRON_SECRET` needs `#` encoded as `%23`; Polygon's free tier 403s on the options snapshot; `QUIVER_API_KEY` unset means **dormant, not broken**; `MINIAPP_AUTH_DISABLED` is the account-takeover valve. `SUPABASE_URL`/`KEY` are **commented out** with the reason — a test fails if they are ever presented as fillable keys.
- All three guard failure modes verified to fire, plus a test that the scan still finds 30+ vars so the sync check cannot pass vacuously.

### Tab help strips — explain the numbers, without adding noise (Aug 18)
- Owner asked for a per-tab tooltip, having found figures like **`At Risk · 6/100`** and **`STREAK ↑3W`** explained nowhere. One tappable line per tab (`.tabhelp`), expanding to detail. Injected by `_ensureTabHelp(name)` from `gotoTab`, plus once at boot since `gotoTab` never fires for the landing tab.
- **🔴 It deliberately does NOT auto-expand.** The first build opened it on first visit and produced a wall of text above the fold — *adding to the overwhelm it was meant to relieve*. The collapsed line already answers "what is this tab"; the chevron invites the rest. Cost when closed: ~40px once per tab. The first-run localStorage state was deleted with the behaviour rather than left as dead code.
- **🔴 Every figure was read from the code that computes it, never written from memory** — an explanation that misstates a number is worse than none. Guard `TestTabHelp` pins the help text to the SOURCE: the four health penalties and their caps against `let _health = 100` (12/40, 8/24, 15, 5/15 and the `>= 50 ? 'Fair'` threshold), the streak glyphs against `'↑'+s+'W'` / `'↓'+Math.abs(s)+'L'`, and the "15% below entry" line against `agent.LT_INVALIDATION_PCT`. **Change a penalty and the test fails until the copy is updated.**
- For the record, the health score is: start at 100, −12 per position with no stop (max 40), −8 per position within 3% of its stop (max 24), −15 if ≥60% of positions are one asset type, −5 per position held >60d with no target (max 15). Under 50 renders "At Risk", which in practice usually means missing stops.
- Styling reuses the affordance rules learned the same day: theme token surface (`var(--card-hover)`, never a white overlay), declared `min-height`, `aria-expanded` driving both a11y and the open styling, and the WHOLE strip as the target rather than a small `?`.

### Watchlist row density — four icon buttons took 47% of the row (Aug 18)
- Four unlabelled icons (📊 ➕ 🔕 ✕) = **164px of a 347px row**. That density is the ROOT of both defects above: it pushed ✕ off-screen and left no room for the sparkline. Fixing overflow without fixing density just moves the pain.
- **Two controls stay inline, and the choice of which is the point:**
  - **🔔/🔕 stays — it is a STATE indicator** (amber when an alert is live). Behind a menu, "does this ticker have an alert?" becomes invisible. Same reasoning that kept Set Alert on the pick card.
  - **📊 removed as REDUNDANT** — tapping the ticker already calls `openChart`.
  - **➕ and 🗑 moved into a `⋯` sheet.** Remove is destructive, so a menu is the safer home for it.
- Result: button group **164px → 78px**, pane buttons **262 → 132**, and the sparkline fits again (`[ticker][price][sparkline]` ≈ 205px of ~237px available). **The sparkline hide added an hour earlier was reverted — it was only ever a symptom of the density.**
- Guard: `TestWatchlistRowDensity` (5 of 6 fail against the reverted markup). **An obsolete guard asserting the sparkline stays hidden was DELETED, not relaxed** — a test that contradicts current intent is worse than no test.

### 🔴 Two controls broke at 375px — the flexbox `min-width: auto` trap (Aug 18)
- Found by touring every tab and MEASURING, not by reading the code. Same root cause both times: **a flex item defaults to `min-width: auto` and will not shrink below its content's min-content width**, so the overflow lands on whatever sits last in the row.
- **Watchlist ✕ was OFF SCREEN and untappable.** Left block (ticker + name + `🔔 fired $X · Nd ago`) = 204px, button group = 161px → 365px inside a 347px row, pushing ✕ to 379–391px on a 375px viewport. **It only bit rows carrying the fired annotation**, which is why it survived — the common row fits. Fixed with `min-width` on the text side and `flex:0 0 auto` on the buttons.
- **🔴 Over-correcting made it worse: `min-width:0` alone let the text block collapse to ~9px and truncated EVERY ticker to one character.** The fix needs a FLOOR (`min-width:64px`), not just permission to shrink. Verified by screenshot — the numbers said the ✕ was fixed while the row was unreadable.
- **The row genuinely does not fit at 375px**: ~151px for `[ticker][price][sparkline]` and ticker + a worst-case price (`$64,285.00`) already need ~145px. **Decoration loses to content** — the sparkline is hidden ≤430px. Do the arithmetic before nudging values; four icon buttons take 164px, 47% of the row.
- **Portfolio tiles clipped their labels.** Five at `flex:1` split 347px into 61px each → a 43px label area, but `Positions` needs 67px and `Portfolio $` 69px, both single words that cannot wrap, and the row did not scroll. Fixed with `flex-wrap: wrap` + `min-width: 96px` → 3 + 2 at 109/169px.
- Guard: `TestNarrowViewportOverflow` — 6 of 6 verified failing against the reverted markup.

### 🔴 The Analysis disclosure did not read as a control (Aug 18)
- Owner: *"it doesn't even look clickable."* It was styled as a section LABEL — `background:none; border:none`, `--hint` grey at 11px, ~22px tall, and its only feedback was `opacity` on `:active`, i.e. after you had already guessed. Tolerable while it hid optional prose; **a real defect once Chart and Backtest moved inside it**, because the affordance became load-bearing.
- **The failure has a shape worth naming: I optimised the number I could measure (pixels) and never checked the thing I couldn't (discoverability), then booked the saving before the design was finished.** Any UI change must be looked at rendered, in the theme actually in use, before a win is claimed.
- Fixed to match `.btn-chart-sm` — the app's own button language: surface, border, 12px radius, 13px/600, `scale(.98)` pressed state, accent border + rotated chevron disc when open, `aria-expanded` driving both a11y and styling. The label names its payload: **"Analysis · chart, backtest"** — `Analysis` alone gave no clue what was behind it, which was the actual discoverability failure.
- **`min-height: 44px` DECLARES the touch-target rule** rather than letting it emerge from padding + line-box, so a later font tweak cannot quietly shrink it. Padding trimmed 12→10 to land on 44 rather than 48.
- **🔴 Honest cost accounting (measured same-card at 375px): row elimination saved 47px, a usable control gave 21px back → net 26px, not the 47px first claimed.** State the net, not the gross.
- **Two measurement traps hit while fixing it:**
  - `rgba(255,255,255,0.04)` copied from `.btn-chart-sm` is INVISIBLE on a white card, and light mode is the theme in use. Use `var(--card-hover)` — it resolves in both. Found by reading the COMPUTED colour against the card, not the CSS.
  - **`getBoundingClientRect().height` reports the TRANSFORMED box** (43.34 under a parent scale) while `offsetHeight` reports the layout box that governs the touch target (44). For hit-target checks use `offsetHeight`.
- Guard: `TestAnalysisToggleLooksTappable` — surface, edge, theme-token colour, declared `min-height`, the label naming its payload, the open state, and a pressed state stronger than opacity. Its scanner **strips CSS comments**, because the rule's own comment mentions the banned `rgba(255,255,255,.04)` while explaining its removal.

### Opening the mini-app as a real user, locally (Aug 18)
- `_miniapp_auth()` honours a `?chat_id=` param **only when no bot token is configured**. So `dev_server.py` now `os.environ.pop("TELEGRAM_BOT_TOKEN")` — that is what lets the app be opened as a given user outside Telegram **without setting `MINIAPP_AUTH_DISABLED` on production**, which would disable cross-user-takeover protection on the live service. It also makes any accidental Telegram send a no-op.
- It binds to **loopback only** and mutes `traffic_tracker.record/flush` plus the `/api/miniapp/usage` write: the app talks to the REAL gist (that is the point — real positions and picks), but a developer poking around is not user behaviour, and the usage counter had just been repaired after a week of recording nothing.
- **⚠️ `preview_start {name}` CANNOT run this app while the repo lives under `~/Documents`.** The preview sandbox's python gets `[Errno 1] Operation not permitted` on every project file — proven with a launcher placed in `/tmp` that could not even read `webhook.py`. Relative path, absolute path and an outside-the-folder launcher all fail identically. It needs macOS *Privacy & Security → Files and Folders* access granted to the app, or the repo moved out of `~/Documents`. Workaround: start the server from a normal shell and use `preview_start {url}`.

### 🔴 A failed test-isolation patch had ALREADY written to production (Aug 15, found Aug 18)
- Verifying the LT alert work, I patched `price_alert_manager.mutate_gist_file` — but `add_alert` does `from config_manager import mutate_gist_file` **function-locally**, so the patch never took and the REAL writer ran against the live gist. I noticed the wrong-module mistake, fixed the test to patch `config_manager`, and moved on **without checking whether the failed attempt had already written.** It had: `uid 999` with a ticker literally named `ST`, sitting in `price_alerts.json` for three days while `check_alerts` tried to price it every cycle.
- **Rule: when a monkeypatch turns out to have targeted the wrong module, assume the unpatched call ALREADY RAN and go look for its side effects.** Fixing the test does not undo the write.
- **Rule: a function-local import defeats module-level patching.** To stub something `add_alert` imports inside its body, patch it on `config_manager`, not on `price_alert_manager`. Same scope trap as the `UnboundLocalError` class already documented here.

### 🔴 The usage counter never sent a single request (Aug 8 → Aug 15)
- **`api()` is POSITIONAL — `api(path, method, body)`.** The usage flush was written fetch-style, `api(path, {method:'POST', body:'…'})`, so `method` became an OBJECT. Proven in the browser: `fetch` stringifies it to `"[object Object]"` and throws **`TypeError: '[object Object]' is not a valid HTTP method`** — straight into the call site's own `.catch(() => {})`. It was the ONLY one of ~40 `api()` call sites written that way.
- **Everything else about the feature was correct**: endpoint, auth, allowlist, rate limit, the `mutate_gist_file` 2-tuple contract, and the deployed page all fine. `usage_counts.json` simply never appeared, and `TestUsageCounters` (7 tests, server-side) stayed green the whole time. **A server test cannot catch a client-side calling-convention bug** — same family as a stub narrower than production.
- **The cost was a decision made blind.** On Aug 15 the owner asked which pick-card buttons to hide; the counter existed precisely to answer that and had recorded nothing, so the layout was chosen on reasoning instead of evidence, and Paper Trade was left visible for want of data.
- Guard: `TestApiIsCalledPositionally` — a regex scan over every `api(` call site that fails on an object as the 2nd argument and reports `index.html:<line>`, plus a test that the scan CAN detect an offender. 3 of 4 verified failing against the reverted file. **Rule: `api()` takes a METHOD STRING second — never a fetch options object.**
- **How it stayed hidden: telemetry is designed to fail silently, so its own failure is invisible by construction.** The same is true of the traffic tracker (which shipped broken in the same era) and `_screen` provenance. **Rule: a fire-and-forget writer needs an independent check that its OUTPUT exists — `usage_counts.json` being absent for a week was the only available symptom, and nothing was watching for it.**

### Pick-card real estate — the saving comes from KILLING A ROW (Aug 15)
- Owner asked whether Chart / Backtest / Set Alert need to be permanently open. **Measured first, against the deployed CSS at a 375px viewport**: the card was **430px with THREE action rows**, because `.btn-buy`'s `min-width:150px` could not fit beside Chart+Backtest+Alert and wrapped to a full-width row of its own.
- **🔴 Moving buttons OUT of a horizontal row saves nothing — the row remains.** The saving comes from removing Chart+Backtest so `.btn-buy` stops wrapping and **Alert + Buy share one line**: `430px → 383px`, 3 rows → 2. **47px/card, ~235px on a 5-pick day.** Verified by injecting both layouts into the live page and reading `getBoundingClientRect()`, not by eyeballing a screenshot.
- **Set Alert deliberately STAYS on the card**: it renders `🔔 Alert $X` (amber) when an alert exists and `📡 Set Alert` (green) when none does, so it is a STATE INDICATOR, not just an action. Hiding it behind a disclosure would conceal whether a pick is already alerted.
- The `Analysis ▾` toggle now renders **unconditionally** — it always holds Chart+Backtest, so gating it on a thesis (the old condition) would make them vanish on a pick without one.
- **Rule: any new button added to the `.pick-actions` row that holds `btn-buy` re-creates the wrap and gives the row back.** Guard: `TestPickCardActionRows` (3 of 5 verified failing against the reverted markup; the other two are non-regression).
- **Anchor lesson, hit THREE times writing those guards**: `btn-buy` also matches the CSS rule, and `openChart(` also matches its own function declaration — both far earlier in the file, so the assertions silently passed against either layout. Anchor source scans on markup-only strings (`id="buy-`, `onclick="openChart(`). *An assertion that accepts both the right and the wrong answer is not a guard.*
- **⚠️ This was decided WITHOUT usage data.** `usage_counts.json` does not exist — the Aug 8 counter has recorded nothing while `traffic_hours.json` shows 658 interactions this month. Either the counter is silently dead (a third such telemetry feature) or the mini-app is rarely opened. **Resolve that before hiding anything a user commits with** (Paper Trade was left visible for this reason).

### Section order: LONG TERM leads SHORT TERM (owner's call, Aug 15 2026)
- Order is what a reader sees first, so it is a product decision, not cosmetics. Applied to **all four pick surfaces** — `format_daily_message`, `format_confirmation_message`, `format_eod_full_summary`, and both mini-app flatten sites. **Rule: change one and change all four**, or the app tells the same user two different stories about what matters most.
- **🔴 The ST/LT duplicate pointer had to flip with it.** A ticker that is both renders its full card ONCE in SHORT TERM with an "also a long-term hold" note; the LT section carries a stub. That stub said *"shown above"* — with LT now first the card is BELOW, so it now reads **"shown below"**. A reordering that leaves a cross-reference pointing the wrong way is worse than no reordering.
- Guard: `TestLongTermLeadsShortTerm` — section order, the collapsed quiet line's order, the flipped pointer, and an AST-free source check that confirmation + EOD have not drifted back. 4 of 4 verified failing against the reverted code.

### Which sections appear EVERY day (asked Aug 15 — the answer is "no")
- A section renders in full **only when it has picks**. Stocks ST/LT additionally render when they have NEAR-MISSES worth reading (own header + list). Everything else collapses into ONE line: `📭 no setups today: 🏦 Stocks LT · 📈 Stocks ST · 🪙 Crypto · 📦 ETFs · 🛢 Commodities`.
- **Three things are never listed as quiet**, and the distinction is deliberate: a section hidden by the user's own preference (it isn't theirs), a market-closed day (says "market closed" once), and **OPTIONS while withheld** — "no setups today" is a claim that we LOOKED and found nothing, and with an empty signal we cannot look.
- So on a thin day the message is one pick plus one absence line, not five headers announcing nothing.

### Daily message shows `plain_english`, NOT `thesis` (Aug 8)
- The stock prompt asks for **`plain_english`: "one sentence (max 20 words) for a complete beginner — what this company does and why you're buying now. No jargon."** It was generated on every pick, stored, and **never rendered** — `grep plain_english formatters.py` returned 0. The raw `thesis` went out instead, leaking internal metric names into the daily message every morning: `three_white_soldiers`, `volume_ratio 2.02`, `P/C=0.06`, `OBV positive`.
- `formatters._summary(pick)` = `plain_english or thesis` — the ONE resolver, used by all five row builders (ST, LT, crypto, ETF, commodity). The fallback matters: crypto/ETF picks and anything cached from before the field don't carry it.
- **The `edge` line is deliberately NOT rendered in the message.** Measured on a real message: it restated the thesis with the SAME figures 3 times out of 3 (MTRN thesis "3.88x volume surge, 2.3% below 52-week high" vs edge "near 52-week highs, highest volume ratio (3.88x)"). Full `thesis` AND `edge` still render in the mini-app pick card (`p.thesis || p.reason || p.theme || p.edge`), so nothing is lost — it just isn't re-read every morning.
- **Why it mattered operationally**: a real 8-pick weekday message was **4012 chars = 98% of Telegram's 4096 limit** — one more pick and it splits or truncates. Now 3140 chars (77%). **Rule: when adding anything to the daily message, re-measure against 4096 — the ceiling is close.**

### Usage counters — remove features on EVIDENCE, not taste (Aug 8)
- The mini-app has 5 tabs and ~20 sheets and nobody knew which were used. `POST /api/miniapp/usage` records aggregate monthly counts to `usage_counts.json` (`{"YYYY-MM": {"tab:picks": N, "sheet:buypos": N}}`). Read it before deleting anything — this is the same discipline as the pick evaluator's `_MIN_N` gate: don't act without evidence.
- **Design constraints that must not be broken**: the client batches into `localStorage` (`sp_usage_v1`) and flushes ONCE per app open, 4s after `_appReady` — never one write per tap, because gist writes are rate limited and that limit has already cost this project data. `_flushUsage` clears storage BEFORE sending (a failed send loses a few counts; a retry loop would spam). Both sides fail silently — telemetry must never degrade the app. Aggregate only: no timestamps, no per-event log.
- Server-side allowlist `_USAGE_KEY_RE = ^(tab|sheet):[a-z0-9_-]{1,30}$` plus caps (≤60 keys/request, 0<n≤500) so a client can't invent keys and grow the file without bound. Rate-limited 12/min. Guard: `TestUsageCounters`, incl. a storage failure still returning 200.
- One hook covers everything: `gotoTab()` bumps `tab:*`, `openOverlay()` bumps `sheet:*` (18 sheets). **A new sheet opened WITHOUT `openOverlay` won't be counted** — route it through `openOverlay`.

### Serial delivery loops — `agent._fanout()` (Aug 19)
- **At 2 users a `for uid in _all_recipients(): send_message(...)` loop is invisible; at 100 it is the delivery model.** Telegram allows ~30 msg/s, so a serial loop is ~35s of wall clock per broadcast — and it is worse than slow: `send_message` RETRIES on a 429, so one throttled user **blocks every user behind them**, and the failure lands on whoever is late in the list. `broadcast_all` (asyncio + aiohttp, 30-way semaphore) already existed and was used by exactly one caller.
- **`agent._fanout(msg_for, recipients=None, tag=...)`** — builds every message first, then sends them in ONE `broadcast_all`. `msg_for(uid)` returns a string, a dict (`{"text":…, "keyboard":…}`), or **`None` to skip that user** (paused, nothing to say). Returns the number that landed.
- **The per-user try/except is INSIDE the helper, not optional** — the pre-existing rule "one user's failure can never abort delivery for the rest" is preserved by construction, and a build failure now skips that user instead of the whole loop. Failed SENDS are logged with the tag rather than swallowed; `broadcast_all` returns `{chat_id: ok}` and nobody was reading it.
- **Converted so far: `run_vix_check`, `run_monthly_commentary`, the `run_morning` week-ahead block.** Guard: `tests/test_fanout_delivery.py` (11 tests, incl. that an empty outbox makes NO API call and that the guard itself fails when a site is reverted).
- **Second batch (Aug 19): 8 more converted** — `run_confirmation` ×3 (confirmation message, earnings warnings, watchlist signals), `run_macro_alert_check`, `run_pre_earnings_guidance`, `run_monthly_pnl_digest`, `_check_trade_reminders`, `run_week_ahead`, the weekly missed-picks digest, and `run_price_alerts`' watchlist-move block. `_fanout` now also accepts a **LIST** of messages for a user who gets N of them, and **returns USERS reached, never messages** — `broadcast_all` keys its result by `chat_id`, so N messages to one user collapse to one key and counting messages off it would silently under-report. Ordering within one user's batch is not guaranteed, so only pass a list where the messages are independent (different tickers).
- **Where per-user NETWORK work exists it stays in the BUILD phase** (`get_upcoming_earnings`, `yf.download`, `yf.Ticker().info`, `_watch_move_quote`). The build is still serial; the SENDS fan out. That is the honest win — do not claim the network cost went away. Dedup marks (`_mark_alerted`, `cache_set`) also stay in the build, exactly as before, so semantics are unchanged.
- **`_check_trade_reminders` clears reminders AFTER the fan-out, not during the build** — clearing during the build would drop a reminder whose send then failed.
- **`_broadcast_trade_closes` is DEAD CODE** — it `return`s on its second line (auto-close removed per user preference). Its conversion is a no-op; `test_dead_code_is_not_counted_as_converted` pins that so nobody counts it as live delivery.
- **🔴 7 of the 9 converted functions had ZERO test coverage — a green suite said NOTHING about them.** That matters more here than elsewhere: self_heal auto-merges an LLM's fix gated only on this suite. `TestConvertedSitesActuallyDeliver` now drives each one and asserts a payload reaches `broadcast_all` with its keyboard intact. **Rule: before converting a delivery path, check whether anything tests it — `grep -rl <fn> tests/`.**

### 🔴 Two names were CALLED in agent.py but never imported (found Aug 19, by the fan-out work)
- **`update_user_config`** and **`_get_client`** were used in `agent.py` and appear in NO import. Every call raised `NameError` straight into the surrounding catch-all, so each feature silently did nothing:
  - `_check_trade_reminders` never cleared a fired reminder → **the same reminder re-fired every single day, forever**; `_send_morning_personalised` never incremented `alerts_sent_count` (it sits in a bare `except Exception: pass`).
  - `run_friday_wrap`'s **AI weekly lesson was never generated** — `client = _get_client()` at the call site, with the only import of that name function-local to a DIFFERENT function.
- **Same family as the function-local-import class already in this file**: `py_compile` does not catch a NameError in a function body, and a swallowing `except` hides it completely. `test_no_shadow_imports.py` does not catch it either — that scan looks for use-BEFORE-local-import of a module-level name, and these names were never module-level at all.
- **Found by DRIVING the converted paths, not by reading them.** The conversion itself was behaviour-preserving; the bug surfaced the moment a test called the function for real. Both are now module-level, and the redundant function-local `from llm_client import _get_client` was deleted per the documented fix pattern.
- Guard: `TestCalledButNeverImported` — verified it fails when the import is removed, plus a regression test that a fired reminder is actually cleared.
- **Third batch (Aug 19): the last 9.** `run_confirmation` + `run_close_check` trailing-stop buffers, `run_eod_summary`, `run_tax_loss_harvest_check`, `run_price_alerts` target-approach, `run_weekly_recap`, `run_friday_wrap`, `run_premarket`. **Every per-user delivery loop in agent.py now fans out.**
- **🔴 Three paths send MORE THAN ONE message per user and the ORDER is part of the message** — the pre-market gap alerts explain the summary card that follows them; the Friday wrap must arrive before the review nudge before the lesson. `broadcast_all` does NOT guarantee ordering within one user's batch, so these use **sequential fan-out PASSES**: build once into a `{uid: {...}}` dict, then one `_fanout` per message slot, each pass completing before the next begins. **Never collapse those passes into one fan-out with the list form** — the list form is only for independent messages (different tickers). Guard: `TestOrderSensitiveConversions`, verified failing when the passes are collapsed or swapped.
- **The expensive build must run ONCE, before any pass.** `run_premarket` does per-ticker yfinance work; a naive "one `_fanout` per message type" would re-run it per pass. Pinned by a test.
- **`run_weekly_recap`'s alpha card stays SERIAL and always follows the text** — `broadcast_all` speaks `sendMessage` only, and faking a photo through it would send a broken message. The photo loop iterates `_carded`, filled inside the builder *after* the paused check, so a paused user can never receive a card without the recap. **Its guard is structural, not functional, on purpose: `run_weekly_recap` opens with `run_morning()`, so a functional test never reaches the send stage and would skip itself into uselessness.** Verified failing against both a second earlier photo loop and a card sent to all recipients.
- **A dedup mark or a state clear goes AFTER the fan-out, never inside the builder** (`_check_trade_reminders`, `run_tax_loss_harvest_check`). Marking during the build suppresses the next nudge for a user whose send then failed. Guard asserts the send precedes the mark.
- **Two `send_message` sites remain and both are correct**: `run_weekly_recap`'s photo loop (above) and `_send_morning_personalised`'s admin error DM — the latter is one message to the owner inside an `except`, not a per-user broadcast, and that function already builds its own `outbox`.
- **Rule: a new per-user delivery loop uses `_fanout`, not a bare `for uid … send_message`.**

### ✅ RESOLVED: `crypto_screener._simple_rsi` divisor corrected (owner's call, Aug 19)
- It divided the gain sum by the **count of gains** (`statistics.mean(gains)`) while **every other RSI in this repo divides by the PERIOD** — Wilder's standard: `agent.py:3508`, `agent.py:1114`, `ai_analyzer.py:463`. crypto_screener was the odd one out, with no comment claiming a deliberate variant.
- **Measured: on a downtrend containing one spike the two forms gave 90.91 vs 43.48.** They agree on monotonic series and diverge on mixed ones — the old form inflated RSI whenever gains were fewer but larger than losses, so a spiky downtrend read as overbought. The value feeds `if rsi and 42 <= rsi <= 62` in `_short_term_score`, so it changed which coins were picked.
- **🔴 This is an ENGINE CHANGE, logged as one.** `scripts/evaluate_picks.ENGINE_CHANGES` is the new dated list `(date, scope, what)`, and `_engine_change_note()` makes the report SAY when a slice straddles a change instead of averaging two engines into one track record. **It is silent when every pick sits on one side** — a warning that fires on a consistent slice trains you to ignore it, the same reasoning as the canary's weekly-relay check. **Rule: any future change to selection/scoring behaviour adds a row here.**
- Neither backtest harness could gate this: `backtest_walkforward` and `backtest_compare` both replay the STOCK screener on daily equity bars and never touch crypto. There was no cheap evidence path, which is why it was the owner's call rather than mine.
- Guard: `TestRsiMatchesTheStandard` (5 series incl. the exact 43.48 case) + `TestEngineChangeLog`.

### Measuring webhook coverage: the "0 refs" heuristic UNDERCOUNTS routes (Aug 19)
- Ranking untested functions by how often their NAME appears in `tests/` is right for helpers and **wrong for Flask handlers** — they are exercised through URLs (`get(client, "/api/miniapp/x")`), so the function name never appears. My first pass called `trigger_morning` untested; `tests/test_api.py` has covered its relay for months.
- **Measure by ROUTE**: extract each handler's `@app.route` path and check whether that literal appears in the test sources. Honest result: **33 of 84 routed handlers have no test hitting their path**, not the much larger number the name scan implied.
- **A `full_sweep` 200 is not coverage.** The sweep drives every GET in production-like conditions, so these endpoints are known not to 500 — that says nothing about whether the numbers they return are right. Same lesson as every green monitor in this file.

### `/api/miniapp/tax_lots` — 119 lines of money maths, now tested (Aug 19)
- Pinned: the ST/LT split, gain DERIVED from entry/exit/shares when `gain_usd` is absent, **backtest trades excluded from the tax total** (a simulated trade carries no tax liability), a loss producing **no negative tax estimate** (which would read as a refund), the documented 35%/15% rates, per-ticker lot grouping, the `days_to_lt` countdown clearing once long-term, and an undated lot defaulting to short-term rather than vanishing. All 6 mutations caught.
- **⚠️ Two things FLAGGED, not changed — both move a money figure, so they are the owner's call:**
  - **The LT boundary is `days_held >= 365`.** The IRS test is *more than* one year, so a 365-day hold is arguably SHORT-term and the code under-taxes it (15% vs 35%) — the harmful direction for someone planning around it. The endpoint does say "rough… guidance only".
  - **Eight per-user webhook views do not call `human_trades()`** (`miniapp_tax_lots`, `miniapp_my_performance`, `miniapp_history`, `miniapp_pnl_history`, `_build_actionability`, `admin_user_detail`, `admin_fix_ticker`, `_rename`). **Not a live bug**: the synthetic bot trades on a separate test account and the admin currently has **0 closed trades**, so nothing is polluted today. It would matter the moment a bot ever ran on a real account again. The documented rule ("any new aggregate over closed trades must call `human_trades()`") was written for the CROSS-USER pools in `performance_tracker`/`performance_context`, which do filter correctly.

### `/api/miniapp/my_performance` — the user's own record, now tested (Aug 19)
- Pinned: a flat trade counts as a **loss** (consistent with `performance_tracker`), backtest trades never enter the record, `gain_usd` inferred from entry/exit/shares when absent, most-recent-first ordering, a missing price rendering **null rather than `0.00`** (which would read as a real fill), and the exit reason surviving so stop-vs-target stays measurable.
- **`max_drawdown` is ORDER-DEPENDENT** — it walks a cumulative P&L curve, so a broken sort yields a plausible-looking but wrong risk figure. Pinned against date order explicitly.
- **🔴 The order test first PASSED against a deleted sort, because the shuffled data was not discriminating.** Cumulative-drawdown examples often give the same answer in any order; you have to construct one where they differ — chronological `(+100, −50, +100, −50)` → **50**, losses-first `(−50, −50, +100, +100)` → **100**. **Rule: for an order-dependent metric, verify your fixture actually CHANGES the answer under reordering before trusting the test.** The mutation exposed it; the test looked fine.

### `run_confirmation` — idempotency is the load-bearing rule (Aug 19)
- 177 lines, no behaviour tests until now. **Render retries failed cron runs and delivery is NOT idempotent**, so without the `_confirmation_sent_date` guard every retry re-sends to every user. Pinned: sends once + persists the stamp, a same-day retry sends NOTHING, yesterday's stamp does not suppress today, and a DRY_RUN never stamps.
- The stamp is read on **`et_today()`**, asserted by source scan — a UTC date rolls over at 7-8 PM ET, the documented cause of evening alerts double-firing.
- Also pinned, the paths that must NOT reach users: no picks → no send; a **price-fetch failure alerts the OWNER and stays silent** (a confirmation built on no prices compares picks against nothing); `paused`/`skip_confirmation` honoured; one user's broken config does not stop the rest. All 6 mutations caught.

### `position_sizer._correlation_warnings` — tested, plus one unreachable guard (Aug 19)
- 73 lines, zero coverage. Both failure directions cost something: a false warning talks a user out of a good pick, silence leaves them doubled up on one bet. Pinned: correlated pair flagged, inverse pair not, each pair reported once and never against itself, long-term picks included, a single pick fetches NOTHING, thin history dropped, and a fetch failure degrading to silence rather than breaking sizing.
- **🔴 Correlation is computed on daily RETURNS, not prices.** Two linear ramps in OPPOSITE directions have returns that both decay monotonically (`1/100 > 1/101 > …`) and correlate at **+0.99** — so the "inversely moving picks are not flagged" test failed against them, correctly. Genuine anti-correlation needs **mirrored daily moves** (r = −1.0). **Rule: when a fixture contradicts the code, check the fixture models what the code actually measures before assuming a bug.**
- **🔴 `if len(log_rets) < 10: return []` is UNREACHABLE.** A column needs ≥15 non-NaN points to survive `dropna(axis=1, thresh=15)`, and pandas' `pct_change()` **pads interior NaNs by default**, so anything surviving yields ≥14 return rows. My first test of it passed only because the column filter fired first — the mutation exposed it. Documented as harmless dead defensive code with a test that fails if `thresh` ever drops far enough to make it live, **rather than contorted into fake coverage**.

### ✅ Both flagged money figures FIXED (owner's call, Aug 19)
- **`config_manager.is_long_term_hold(opened, closed=None)` / `days_until_long_term()` are the ONE tax holding-period rule.** It was forked across THREE files — `webhook.py` ×2, `cmd_market.py`, `cmd_trade_exec.py` — all testing `days >= 365`.
- **Why `>= 365` was wrong**: the IRS test is held **MORE THAN one year**, and the holding period starts the day AFTER acquisition, so selling on the anniversary is still SHORT-term. `>= 365` called it long-term and taxed it at 15% instead of ~35% — it **UNDER-stated what is owed**, the harmful direction. A day count cannot express the rule at all (one year is 365 days in a common year, 366 in a leap year), so it compares **calendar dates**. Feb 29 → Mar 1. Both helpers return **None, not False**, on an unusable date so callers can tell "not long-term" from "unknown".
- **The countdown is one day LONGER than the old `365 - days_held`** — you need to survive the anniversary, not reach it.
- Guard: `TestLongTermHoldingPeriod` (leap years, Feb 29, the exact 365-day case that used to flip) **plus a tokenised re-fork scan**. Tokenised, not grepped: a plain scan flags the very docstring explaining the fix. Verified it catches a newly added `days >= 365`.
- **Four user-facing views now filter through `human_trades()`** — `miniapp_tax_lots`, `miniapp_my_performance`, `miniapp_history`, `miniapp_pnl_history`. A robot's mechanical fills are not the user's record and carry no real tax liability.
- **🔴 The scope is FOUR, not the eight sites that read closed trades — do not "finish the sweep".** `_build_actionability` reads `DEFAULT_TEST_CHAT_ID` **on purpose**: the bot's fills ARE the evidence that a published pick was reachable, and filtering them deletes the metric. `admin_fix_ticker` is a rename migration that must touch every row. `admin_user_detail` is a debugging view that must show the raw record. All three are pinned as deliberate exclusions in `TestPerUserViewsFilterSyntheticTrades`.

### crypto_screener — the crypto pick path is no longer 12% covered (Aug 19)
- 12% → **44%**. Same risk class as the commodities screener that produced ZERO candidates for 10+ days behind green monitors: a starved section is indistinguishable from a quiet market.
- Pinned: an **empty bulk response is a FAILURE, not "no coins"** (it retries), persistent failure **RAISES** rather than returning an empty list that would render as "no setups today", `sparkline` is never requested (a paid feature whose request triggers the free-tier 429s that phase 2 exists to avoid), a per-coin history failure degrades to `[]` instead of aborting the screen, and a short window returns `None` rather than a partial moving average.
- **🔴 A "429 is retried" assertion could not tell the branches apart.** With `if resp.status_code == 429:` deleted, `raise_for_status()` throws and the GENERIC retry covers it — so the call count is 2 either way and the mutation reported MISSED. Fixed by asserting the server's **`Retry-After` was honoured** (`17 in slept`). **Rule: when two code paths produce the same observable, assert on something only the intended path produces.**

### The numbers users read as a track record are now tested (Aug 19)
- `performance_tracker` 35% → **97%**. `get_recent_stats` (the morning perf bar + `/stats`) and `build_weekly_recap` (the Saturday recap) had ZERO coverage between them, and they are the two functions that tell a user how the bot has performed.
- Pinned from real incidents, not from reading the code: **synthetic-bot trades stay out of every aggregate** (the bot's 22 fills at 13.6% win / −4.03% avg were once shown as the community record AND injected into the pick prompt), the **honesty floors** `_MIN_RECENT_TRADES=5` / `_MIN_COMMUNITY_TRADES=10` (the panel once read "100% win rate" off three winners), **median vs average** (one +441% crypto winner made the mean meaningless — the morning bar uses `median_return` for exactly this), a **flat trade counting as a loss not a win**, the expectancy identity, and that an unavailable SPY benchmark renders `None` rather than `0.0` (which reads as "the market was flat", a claim we cannot make).
- `build_weekly_recap` additionally pins: a ticker picked twice in one week is measured against the **AVERAGE** entry, one unpriceable ticker does not sink the recap, a **CoinGecko outage leaves the stock half intact**, and an empty category renders `None` rather than a zeroed row.
- **🔴 The mutation-targeting trap bit a THIRD time.** `except Exception as exc:` appears twice in `build_weekly_recap` (stock loop at :94, crypto loop at :115) and the helper patched the first, reporting a false MISSED. **Rule restated: when a pattern can repeat inside one function, select the occurrence by an anchor unique to the branch you mean** — here, the first handler AFTER the `COINGECKO_SIMPLE` request. All 27 tests verified by mutation once the patch landed correctly.

### Scheduled jobs are now DRIVEN by tests, not just read (Aug 19)
- `tests/test_agent_scheduled_jobs.py` drives `run_eod_summary`, `run_midday_check`, `run_news_check` and `run_price_alerts` — every one of which ran daily against every user with **zero** coverage. What it pins is chosen from failures this project has actually had: EOD pricing degrading PER TICKER (a batch fetch that threw on one rate-limited crypto ticker silently deleted the whole positions block AND the portfolio P&L from every user's End-of-Day), the per-user try/except that `run_midday_check` shipped without, and the `paused`/`skip_eod` flags actually skipping.
- **🔴 Every one of the 14 tests passed on the FIRST run, and two of them were vacuous.** `test_a_paused_user_is_not_scanned` asserted `sent == []` — which held with the paused check deleted, because news fetching was stubbed and nothing would have been sent either way. The other stubbed a `get_stock_news` that does not exist (`run_news_check` calls yfinance directly), so `raising=False` made it a silent no-op. **Rule: a new test passing immediately is a reason to mutation-check it, not to move on.** Both now assert on what the code actually does — the trade-log READ, and `yfinance.Ticker`.
- **🔴 A mutation that does not land where you think reports a FALSE "guard is useless".** `if cfg.get("paused"):` appears **6 times** in agent.py, so `source.replace(pattern, mutant, 1)` patched a different function and the guard looked vacuous when it was fine. **Rule: when mutation-testing, locate the target by FUNCTION (ast line range), never by first textual match — and confirm the patch landed before believing a MISSED result.** This happened twice in one session; the other case left a searched-for string intact inside an inserted comment.

### Background jobs must fail silently to users
- run_digest suppresses "Something went wrong" replies from the command layer — scheduled jobs never surface errors to users (only admin logs). Never send a "Building…" teaser before the content is built.

### Ops API access (Render/GitHub)
- Render logs: `GET https://api.render.com/v1/logs?resource=<srv-id>&ownerId=<tea-id>` (ownerId required). Events: `/v1/services/<id>/events` — shows `oomKilled` with memory limit.
- Render OOM kills destroy agent.py's buffered stdout — only stderr (yfinance noise) survives in logs. A run with yfinance lines but no `[agent]` lines = stdout buffer lost to a kill.
- pip ResolutionImpossible on Render claiming "no matching distribution" for a transitive dep (httpx/httpcore) → add explicit top-level pins; verify the wheel exists with `pip download --python-version <ver> --no-deps` first.

## Position logging: total-invested is the primary input (settled Jun 15, 2026)

- **Robinhood does dollar-based investing** — users buy "$500 of LRCX" / "$50 of BTC" and receive fractional shares (1.377, 0.0008). They remember the **total invested** and roughly **when**, NOT the per-share price or share count. Designing the Log Position form around per-share price was the root of the LRCX `entry_price=500` bug (a total typed into a price field poisons every %-based P&L and alert).
- **The form has two paths** (`miniapp/index.html` buypos sheet):
  - **Default — "💵 Total invested"**: total $ + buy-date chips (Today/Yesterday/2d/Pick…). Derives `entry_price = close(date)` and `shares = total / close`. Today reuses the live quote; past dates call `/api/miniapp/close_on_date`.
  - **Toggle — "🎯 Exact $/share"**: per-share entry + optional shares. For intraday traders who know their fill.
- **Why two paths, not one smart field**: a single field that accepts both "500 the total" and "362 the price" is ambiguous — that ambiguity WAS the bug. Forcing the user to declare which they mean is the fix.
- **`/api/miniapp/close_on_date?ticker=X&date=YYYY-MM-DD`** (webhook.py): returns the close on that date or nearest prior trading day (weekend/holiday → `is_estimate=true`). Reuses `_backtest_fetch_prices` (yfinance + CoinGecko fallback, handles crypto suffix). Rejects future dates (400), missing history (404).
- **Honest caveat baked into UI**: close ≠ exact fill (Robinhood fills at live intraday price). Total+date is a *good estimate* (off by intraday drift, usually <1-2%), labelled "· est." when derived from a non-exact day. The exact-price toggle is for anyone who wants precision.
- **What actually needs entry_price**: every %-based alert/nudge (hold-fold, take-profit, EOD % P&L) needs only per-share entry price. Shares ONLY affects dollar figures ($ P&L, "$X at risk"). So the date-lookup's real job is recovering entry price for someone who knows only a total — it is load-bearing, not optional.
- `cmd_market.py /size` and `formatters.py` build_picks_keyboard already use fractional crypto sizing (`round(budget/price, 6)`) — never `max(1, int(...))` which fabricates whole coins.

## Alert de-duplication: keys live in Supabase, never in process memory (2026-12-26)

**Every scheduled run is a new process, so anything kept in memory is forgotten.** The
"already alerted" keys used to live in `cache_layer`, which is memory unless Upstash is
configured, and no workflow passed the Upstash secrets. So no cooldown outlived its run:
`price_alerts` sent **140 messages on 12-21 and 142 on 12-22**, up to 13 per half-hour run,
for alerts documented as once per day. Every dedup test passed, because each one stayed
inside a single process.

- **`alert_dedup.py` is the store.** One `user_records` row per key; the claim is an atomic
  insert, so two runs starting together cannot both win. Go through `_is_alerted` /
  `_mark_alerted`; do not use `cache_get` / `cache_set` for this.
- **If the store is down, the alert is SENT** and the run prints a `::error` line. A missed
  stop costs money, a repeat does not.
- **A key is recorded before the send, so a failed send must give it back**
  (`_release_if_unsent`, or `"dedup_keys"` on a `_fanout` message). Otherwise one Telegram
  failure silences a stop hit for 30 days.
- **Never build a key with `hash()`**: Python salts it per process.
- **A key checked inside a per-user loop must contain the uid.** The news and pre-earnings keys
  named only the ticker, so only the first holder of a ticker was ever told (fixed 12-26).
- **dry_run, mock_data and owner_only runs keep keys in memory**, because some keys are shared
  by all users and a test run would silence the real alert.
- **Not Upstash on purpose**: its free plan is one database, PiQValet depends on it, and
  `RedisBackend.flush()` calls `flushdb`, which would wipe it.
- Check the real store without messaging anyone: `gh workflow run verify_storage.yml`, step
  "Alert de-duplication survives between processes".

## Development rules

### Scope — always apply changes everywhere
- When making any change, apply it in ALL relevant places — not just the most obvious one
- For any frontend change, check webhook.py for the matching API endpoint and update it too
- For any API change, check miniapp/index.html for all call sites and update them too
- For any data a page needs on load, ensure it is included in the API response
- After fixing a bug, scan for the same pattern in adjacent code paths and fix those too

### Auto-save / UX
- All form inputs must auto-save on blur — never require a manual Save button as the only save path
- Never call `tg.enableClosingConfirmation()` — always use `tg.disableClosingConfirmation()` + `window.onbeforeunload = null`

### State persistence
- Never use sessionStorage as the sole source of truth for user state — sessionStorage is wiped on app close
- For state that must survive app restarts, piggyback it onto an existing API response (e.g. `_meta.bought_tickers` in picks)
- Live price always trumps stale stored price — use `get_live_price()` for any current price display

### Timing / schedule references
- Morning run cron: `0 11 * * 1-5` = 7:00 AM ET
- All user-facing strings must say 7 AM ET — never 8 AM ET
- **Primary scheduler**: cron-job.org (free) → POST `https://<render-url>/trigger/morning?secret=CRON_SECRET` at 11:00 AM UTC on weekdays. Fires within seconds, reliable.
- **Backup scheduler**: GitHub Actions (`.github/workflows/daily_run.yml`) — still runs all other jobs (confirmation, EOD, alerts, etc.). Morning cron kept as fallback but duplicate-run guard in `/trigger/morning` prevents double-sending.
- GitHub Actions free tier can delay cron jobs by hours during peak load — this is why cron-job.org was added for the morning run
- `CRON_SECRET` env var must be set on Render — include as `?secret=CRON_SECRET` in cron-job.org URL
- Late-delivery guard was removed — picks now always send since cron-job.org fires on time
- **🔴🔴 THERE ARE THREE KEEP-WARM SCHEDULES AND THE IN-PROCESS ONE WINS.** `webhook._keep_alive_loop` pings its own `/health` every 14 min from a daemon thread started at import. Render sets `RENDER_EXTERNAL_URL` automatically, 14 min < the 15 min idle timeout, so **the service never spun down — 24/7, ~744 h/month, regardless of every external schedule.** Narrowing the cron-job.org job and `keepwarm.yml` on Aug 11 changed *nothing* while this thread was alive. It is now gated by `_in_keepwarm_window()` (`KEEPWARM_HOURS_ET`, default `6..13` = 6 AM-2 PM ET). **When the cron-job.org window moves, move `KEEPWARM_HOURS_ET` too — it is the one that actually decides the bill.** Guard: `tests/test_keepwarm_window.py`.
- **How it was caught, and the check to repeat:** `curl /health` answered in **0.15 s at 01:42 ET**, hours outside the window the service was supposedly asleep in. A cold start is 30-60 s. **Rule: after changing a keep-warm window, curl `/health` OUTSIDE the window — a fast response means something is still keeping it warm.** Schedule config alone proves nothing.
- **🔴 Gating the self-ping means TRIGGERS now fire at a cold server — raise their timeouts.** With the 6 AM-2 PM ET window, six cron-job.org jobs fire while the service is asleep: `close_check` (3 PM ET), `pre_earnings`/`eod_summary` (4 PM), `macro_alert` (5 PM), `friday_wrap` (7 PM), `price_alerts` (2-3 PM). Four send USER-FACING messages. They were on a **30 s** timeout against a **30-60 s cold start**, so they would have silently failed — the `pricedrop` job's live `503 in 701 ms` on 2026-08-10 is exactly that failure. All 17 trigger jobs are now at **`requestTimeout=120`**. **Rule: any cron-job.org job whose target may be cold needs a timeout > 60 s; a schedule change that shrinks a warm window MUST be followed by a timeout audit of every job firing outside it.**
- **The comment on that thread said "keeps the process warm at zero extra cost"** — the same false premise as the GH workflow's "Actions minutes are unlimited so warming is free". **A free scheduler does not make a paid target free.** That premise appeared in three separate places in this repo.
- **Keep-warm runs on a WINDOW, not 24/7.** The REAL window lives on cron-job.org job `7746621`: **07:00–09:45 ET, Mon–Fri since 2026-12-25** (`America/New_York`, hours 7–9, `:00/:15/:30/:45`; the figures below describe earlier, wider windows). ET-anchored on purpose — a UTC window drifts an hour against the 7 AM ET morning relay at every DST change. `keepwarm.yml` (`*/10 11-17 * * *`) is a UTC-only **safe subset** that sits inside that window under both EDT and EST; **if the cron-job.org window moves, move this too or it silently reinflates the bill** (the old 10:00–03:59 UTC schedule would have fired ~6×/day outside the paid window, ~46 h/mo for nothing). Render free tier spins down after ~15 min idle → a cold server makes the first `/start`/button wait ~30-60s, or drops the reply mid-boot ("bot not working"), which bit NEW users worst on a share-link click.
- **🔴 The reasoning that made it 24/7 was wrong, and the error is worth remembering: "the repo is PUBLIC → GitHub Actions minutes are unlimited, so round-the-clock warming is free" conflated two different budgets.** GH minutes are free; **Render instance-hours are not** — the free plan gives **750 h/month** and every ping wakes the service for ~15 min. Warming 24/7 costs **~744 h/month = 99% of the cap**, and exceeding it SUSPENDS the service until the next cycle. The window is now ~379 h. **Rule: when a scheduler is free, check whether the thing it pokes is also free.**
- **💵 ANTHROPIC IS THE ONLY GENUINELY PAID DEPENDENCY, AND THE ONLY ONE THAT HAS CAUSED AN
  OUTAGE.** Render/GitHub/Vercel are all inside free tiers with margin; this is not.
  🔎 **Measured 2026-09-07, 7-day window: $12.83 total, of which `stock-agent` is $12.59 — 98%.**
  (`paywise` $0.24.) Models in use are Sonnet 5 / Sonnet 4.6 / Haiku 4.5. **Claude Code sessions
  do NOT hit this key** — they run on the owner's subscription, so a long working session costs
  the API balance nothing. Do not blame conversation for API spend.
  🚨 **`self_heal.yml` is the largest DISCRETIONARY line: 9 headless Claude Code agents in 7 days.**
  Cut `--max-turns` 30 → 15 on 09-07, and the reason is not frugality: **2 of the 4 most recent
  runs EXHAUSTED all 30 turns**, meaning they never finished and paid full price for no fix. The
  budget was buying abandonment, not work. A fix needing >15 turns was already failing at 30.
  🚨 **Do not TEST with `weekly` or `morning`.** `weekly` runs the entire morning pipeline
  including a real Claude analysis; triggering it twice during the 09-05/06 testing is a large
  part of why the balance ran dry. **`macro_alert` and `watchdog` self-guard and cost nothing** —
  use those when you need a safe live trigger.
  ⚠️ **The test runs also spend money INDIRECTLY, which is easy to miss.** A test run that exits 0
  while logging an error becomes a `runs.silent_failures` finding → reddens the canary → summons
  self-heal → another headless agent. Testing paid twice.
  ✅ **ALERTS SET 2026-09-07: email to all admins when monthly spend reaches $20 and $35**
  (Console → Billing → Email notifications). Two thresholds on purpose: one point tells you a
  number, two tell you whether the month is normal.
  🚨 **THEY WATCH SPEND, NOT BALANCE — the gap is real and deliberate.** Spend $8 with $2 left and
  NO email fires. **Auto-reload is OFF** (owner's call; it charges the card automatically), so the
  actual failure — balance hitting zero mid-week and `morning` silently producing nothing — can
  still happen between thresholds.
  🔑 **DECIDED (owner, 2026-09-18): AUTO-RELOAD STAYS OFF. Surface the date, do not re-argue it.**
  So the trade is explicit and accepted: a dry balance costs that day's picks, and the system
  REPORTS rather than PREVENTS. Do not propose auto-reload again, and do not build extra
  alerting for it — **the alarm already works and was verified**: `_alert` reached
  `send_inline_keyboard`, which logs on every failure path and is silent only on success, and
  the 09-17 run carries ZERO `[telegram]` lines (no failure, no DRY_RUN suppression). The owner
  was DM'd at 11:01 UTC, and the canary DM'd again at 12:30. What failed on 09-17 was not
  detection.
  ⚠️ **Absence of a failure line is only evidence when failures are logged** — that was checked
  in `telegram_api` before concluding it, not assumed.
  🔴 **IT HAS NOW HAPPENED FOUR TIMES (09-05, 09-07, 2026-09-17 and 2026-10-02), and the last
  two each cost a FULL DAY OF PICKS to both real users.**
  🔎 **10-02 presented EXACTLY like 09-17** — `400 invalid_request_error` / *'Your credit balance
  is too low'* at 11:02 UTC, run green, `cron_last_morning` stamped while `last_morning_run`
  froze a day behind, and the canary's `picks.fresh` + `delivery.*` trio were the only things
  that said so. **Topped up by the owner the same day; verified NOT on trust but with the
  existing 8-token Haiku probe (`input_audit.py::p_anthropic`) dispatched on CI against the
  production secret — `Anthropic  ok  'Ok'`.** Use that workflow rather than writing a new
  probe or handling the key locally.
  ✅ **The 10-01 retry work behaved correctly here, and this is the proof of its careful half:**
  a credit 400 is NOT transient, so there were ZERO `transient, retrying` lines — it failed on
  the FIRST attempt and alerted at once instead of spending ~60 s of backoff and a Haiku call
  on a billing error. The non-retryable branch is now proven in production; the retryable one
  still is not. Topped up 09-18; verified by a 1-token Haiku probe against
  the same key (`HTTP 200`) rather than taken on trust.
  🔎 **How it presented, because every layer looked healthy:** cron-job.org fired `11:00 UTC
  http=204`, GitHub dispatched, the run started, hit the cache, **and exited 0** —

        [agent] Starting [MORNING] at 2026-09-17 07:01 ET
        [agent] Using midnight screener cache — skipping live screener.
        [agent] Claude analysis failed: 400 invalid_request_error
                'Your credit balance is too low to access the Anthropic API.'
        [agent] ALERT: Morning run FAILED — Claude analysis error

  `cron_last_morning` stamped `2026-09-17` while `last_morning_run` froze at `09-16` — the exact
  split this file documents for an OOM-killed run, from a different cause. **A success with a
  failure printed inside it**, and the ONLY thing that surfaced it was the canary's
  `runs.silent_failures` + `delivery.morning`. No workflow went red.
  ⚠️ **It takes everything Claude-touching with it, not just picks** — natural-language bot
  commands (`NL parse failed`, silently downgraded to an "explain query"), portfolio guidance,
  and **self_heal**, so the auto-fix net is down at the same moment.
  🔑 **Recovery is to let the NEXT scheduled run do it, not to force one.** The per-day guard
  reads `cron_last_morning`, so a new ET day proceeds on its own; forcing a catch-up at 2 AM ET
  would deliver yesterday's stale levels at an hour this file forbids.
  ⚠️ **The $200,000 monthly spend LIMIT was deliberately left alone.** Set too low it BLOCKS the
  API rather than warning — a worse failure than the one being solved. Do not "tighten" it as a
  safety measure.

- **🚫 RENDER'S API DOES NOT EXPOSE FREE INSTANCE HOURS — VERIFIED 2026-09-14 with a real token,
  not assumed.** This matters because it is the reason the free-hour cap monitor must run as a
  Claude session on the owner's Mac rather than as a GitHub Actions cron. Authenticated sweep:

        /v1/owners/{id}                 200   email, id, name, type — and NOTHING else
        /v1/services, /v1/projects      200
        /v1/owners/{id}/usage           404      /v1/usage                404
        /v1/owners/{id}/billing         404      /v1/billing/usage        404
        /v1/metrics?ownerId=            404      /v1/instance-hours       404

  🔎 **The events API is not a workaround either.** `/v1/services/{id}/events` returns 200 but
  carries only `deploy_started/ended`, `build_started/ended`, `plan_changed` — **no spin-up or
  spin-down**, so awake-time cannot be reconstructed from it.
  🚨 **THE METHODOLOGY ERROR IS THE REUSABLE PART: an UNAUTHENTICATED 401 tells you NOTHING about
  whether a route exists.** Probing without a token, `/v1/owners/x/usage` returned 401 and a
  nonsense control returned 404, which was read as "the route exists, it just needs auth."
  **False.** Render authenticates BEFORE routing, so 401 covers any path matching a prefix; with
  a valid token that same path is 404. **Only an authenticated request can distinguish a real
  route from a missing one.**
  ⚠️ Three positions were taken on this question in one session — asserted with no evidence,
  reversed on the broken 401 test, then verified. The final answer matched the first, which is
  worse than being wrong: it means the original assertion was LUCKY, not sound. Say which one a
  claim is.
  🔑 Consequence, stated plainly: **the cap monitor is structurally tied to the desktop app being
  open.** There is no backend option. The lever that actually helps is scheduling it for a time
  the owner is reliably at the machine —  not more engineering.
  🔎 **The `/v1/metrics/` NAMESPACE is the one place worth knowing about, and it is still a dead
  end.** It was not in the sweep above because it takes a metric name in the PATH:
  `/v1/metrics/cpu|memory|bandwidth?resource=srv-…` return real series, and **`instance-count` is
  a VALID name** — a typo returns `invalid metric name`, so the metric genuinely exists — but it
  returns `[]` for every window tried. Integrating it would have yielded instance-hours exactly.
  **Two reasons it cannot rescue the cap monitor anyway:** it is empty for this service, and
  **metrics retention is ~4 HOURS** (a 2-day `cpu` query returned 246 points spanning only
  18:55→23:00), so no query reaches back far enough for a monthly total.
  ⚠️ `resolution` is NOT a valid query field there (`invalid filter parameter`); `startTime` and
  `endTime` are. **Read the 400's message rather than guessing parameters** — it names the bad
  field, which is faster than any amount of trial.

- **✅ GITHUB ACTIONS COSTS THIS ACCOUNT NOTHING — measured 2026-09-06 from the billing page.**
  Plan **GitHub Free**; **billed amount $0 on every day Sep 1-7**. Gross metered usage $4.21 for
  September, included-usage discount $4.21, next payment due "-".

        stockpulz  $3.29 gross      paywise  $0.88      pricedrop  $0.04

  🔑 **`stockpulz` is PUBLIC, so its Actions minutes are unlimited at source** — which is why the
  heaviest repo on the account by a wide margin costs zero. 13 workflows, ~200 runs on a busy
  day, still $0. Gross figures on that page are list-price valuations, fully discounted; read the
  **billed** column, not the gross one.
  🚨 **The single thing that would end this: making `stockpulz` private.** `daily_run.yml`'s own
  header estimates these jobs at **~1,400 min/month** against the 2,000-min private allowance —
  70% of the cap before the monitoring workflows are counted. Do not flip that switch casually.
  ⚠️ The billing REST endpoints (`/users/{u}/settings/billing/actions`, `/user/settings/...`) all
  404 for `gh` — they need a token with `user` scope, which the CLI token lacks. The billing page
  in a browser is the readable surface.

- **✅✅ THE SCHEDULER IS PROVEN — cron-job.org fires UNATTENDED and creates a real run (2026-09-06).**
  This was the one link 13 manual TEST RUNs could not close, and it is now closed by a clock, not
  a click:

        cron-job.org  StockPulz-week_ahead   12:00:50 UTC   Successful (1.55 s)
        GitHub        run 34031857890        12:00:51 UTC   workflow_dispatch  success

  **One second apart** — the timestamp match this file demands, because headers can look healthy
  on a request that creates nothing. `watchdog` (the pilot conversion) also fires unattended.
  🚨 **CORRECTION: an earlier session today asserted "zero unattended runs since 09-04", twice,
  and built a scheduled task on it.** That came from a run list truncated with `head -40` — the
  12:00 dispatch was below the cut. **A `head` on an unsorted listing is not a query.** Re-check
  with a targeted filter before concluding an absence; absence is the hardest claim to make and
  the easiest to fake by truncation.
  🔎 **The "Failed (HTTP error)" rows in the cron-job.org list are all dated Friday 2026-09-04 —
  PRE-migration**, and are the old sub-second Render-edge 503 against a sleeping instance
  (332-881 ms observed). They are history, not a live fault. Post-migration executions succeed.
  Do not read that list as "13 jobs are broken" without checking the DATE on each row.
  ✅✅ **SETTLED 2026-09-07: GitHub's own `schedule:` crons fired on Monday** — two `schedule`
  events at 07:58 and 13:26 UTC (the `0 3`/`0 7` prescreener pair, 4.9 h and 6.4 h late, which is
  this repo's normal). Nothing was ever wrong.
  ✅ **GitHub's own `schedule:` crons are FINE — there was never an issue.** They last fired
  **Friday 2026-09-04** at 07:44 and 12:04 UTC and were **not due** after that: the prescreener
  crons are `0 3`/`0 7 * * 1-5`, and **2026-09-05 was a SATURDAY**, 09-06 a Sunday. Server-side
  `?event=schedule` says 297 runs historically with the newest on 09-04. Nothing was missed.
  🚨 **AN EARLIER VERSION OF THIS SECTION CLAIMED "the crons skipped Friday 09-05 entirely" AND
  MADE IT A WATCH ITEM.** It was wrong: 09-05 was Saturday. **I had the disconfirming evidence in
  hand and reasoned past it** — the same cron-job.org page showed `weekly` (Saturday-only) running
  "Yesterday" and `week_ahead` (Sunday-only) running "Today", which I used to reason about those
  two jobs and then contradicted three sentences later.
  🔑 **Before calling a schedule missed, print the weekday.** `1-5` means the calendar decides
  whether an absence is a fault, and "last Friday" in a UI is not a date. An absence is the
  hardest claim to make: it needs the schedule, the calendar, and a server-side query — a
  client-side listing plus an assumption produces a phantom outage, which is what this was.


- **✅ MIGRATED 2026-09-05 — all 17 cron-job.org jobs now POST to GitHub's API, not to this app.** The outage below is fixed at the configuration level. Verified job-by-job from a fresh page load: method POST, the dispatch URL, `Accept`/`Content-Type`/`Authorization`, the right `run_mode` in each body, and every original schedule + timezone untouched. Audit result: `github=17 render=0`.
  ✅ **TRANSPORT PROVEN FOR 13 OF THE 17 JOBS (2026-09-05/06), twelve of them from
  cron-job.org's OWN client** — which is the half an agent cannot test for itself. Every one
  matched the response `Date` to the run's `createdAt` to the second. Testing stopped
  deliberately at 13; the untested four (`eod_summary`, `pre_earnings`, `week_ahead`, and
  `morning` on a fresh day) share the same token hash, URL, headers and body shape and differ
  only in a `run_mode` string already validated against `run_modes.py`.
  ⚠️ **Deliberately NOT enumerated any more.** An earlier version listed each run and the count
  went stale three times in one evening as more were added — twice leaving contradictory
  numbers inside the same block. **A hand-maintained tally in prose is a defect waiting to
  happen; record the claim and the method, not the roster.**
  🔎 The three worth remembering:

        vix_check     PROVES THE MOST — it was broken that morning, so one run closes every
                      layer: cron-job.org client -> GitHub API -> dispatch -> workflow ->
                      the fixed yf_utils path -> "VIX = 14.5" -> correctly no alert.
        digest        the other morning breakage, verified on an UNCONTAINED fan-out:
                      "delivered to 1 of 2 user(s) ... 0 handler errored, 0 no reply".
        macro_alert   SAFEST TO REPEAT — declines on its own schedule guard ("not Mon-Thu"),
                      not by luck. Prefer a self-guarding mode when you need a safe test.

  🔑 **The response Date matching the run's `createdAt` to the second is the proof**, not the
  headers. `X-RateLimit-Limit: 5000` does show the request was AUTHENTICATED (anonymous is 60)
  and `x-accepted-github-permissions: actions=write` shows GitHub accepted the scope — but
  headers can look healthy on a request that creates nothing. Always match the timestamp to a
  real run.
  ✅ **All 17 tokens are BYTE-IDENTICAL to the proven one** — hash `ac812138b966c98a`, length
  100, every job. Verified by hashing each value IN-PAGE and comparing, so the token was never
  read. **That is strictly stronger than the old fingerprint check** (length + `Bearer ` prefix
  would pass a subtly wrong character); combined with the config audit, nothing distinguishes
  the other 16 from a job that demonstrably works except the `run_mode` string, and those were
  separately validated against `run_modes.py`.
  ⏳ Still unproven: that cron-job.org's SCHEDULER fires them unattended. `week_ahead`
  (Sun 12:00 UTC) is that test. Manual TEST RUNs exercise the request path, not the clock.
  🚨🚨 **A cron-job.org TEST RUN IS A REAL PRODUCTION RUN — `owner_only` is EMPTY in every
  body.** It is not a dry run and there is no containment. `TEST RUN` on `morning` sends the
  briefing to EVERY user immediately, and delivery is not idempotent, so they get a duplicate
  at the wrong hour. `weekly` additionally spends Claude credits and overwrites `picks.json`.
  🚨 **WHAT THE UNCONTAINED TEST RUNS ACTUALLY COST on 2026-09-06 — this is not theoretical.**
  `weekly` ran the FULL morning pipeline: real Claude analysis, `save_picks()` overwriting
  production picks, a morning briefing AND weekly recap to 3 users, and **9 auto-set price
  alerts** — at 8:30 PM on a Saturday. `confirmation` and `friday_wrap` also fanned out.
  ⚠️ The early ones (`midday_check`, `price_alerts`, `close_check`) sent nothing only because
  the MARKET WAS CLOSED — the calendar, not a safeguard. The same clicks on a weekday reach
  every user.
  ⚠️ **`friday_wrap` has NO weekday guard at all.** It relies entirely on its cron
  (`0 23 * * 5`) to fire only on Fridays, so a manual trigger sends a "Friday evening wrap-up"
  on any day. It did, on a Saturday.
  🔎 **Safe to TEST RUN on a weekend:** only modes with a SELF-guard — `watchdog` (returns on a
  non-trading day) and `macro_alert` (self-skips outside Mon-Thu). Everything else either
  delivers or is quiet by luck.
  ⏹️ **TEN confirmations is past enough — stop.** Every remaining job is identical in every
  verifiable respect (same token hash, same URL, same headers, same body shape) and differs
  only in a `run_mode` string already validated. Another TEST RUN adds NO information and IS a
  live production trigger. `morning` is the worst of the untested ones: it broadcasts picks to
  everyone, spends Claude credits, and overwrites `picks.json`.
  🔎 **To test a MODE safely, do not use TEST RUN at all** — dispatch on GitHub instead:
  `gh workflow run daily_run.yml -f run_mode=<mode> -f owner_only=1`. Two different layers:
  TEST RUN exercises the TRANSPORT (and reaches users); the GitHub dispatch exercises the
  MODE (and is contained).
  ⚠️ **cron-job.org's TEST RUN is bot-gated for automation** — `START TEST RUN` reads
  `disabled: true` and stays that way (checked at 5 s and 10 s), when the browser is driven
  programmatically. A human clicking it works. **An agent cannot self-serve this proof.**
  🔎 **The dashboard's red count is HISTORICAL and decays per-job.** After the migration it
  read "15 failed / 6 successful", and every red predated the token paste — the newest was
  `weekly` at 07:00:49 returning **401 Unauthorized**, i.e. it reached GitHub with no valid
  token. **A job stays red until it NEXT fires**, so the count clears one job at a time over a
  week, not all at once. Do not read a stale red as current breakage.
- **🔴🔴 SEPT 2026 (the outage this fixed): THE SERVICE WENT ON FREE AND ~13 OF 17 TRIGGER JOBS FAILED EVERY DAY.** Measured 2026-09-04/05. The app produced **no picks and no morning delivery from 2026-09-03** — its own canary said so (`picks.fresh`, `delivery.morning`, `delivery.picks_saved` all FAIL). Red cron jobs were the symptom; a dead pipeline was the actual damage.
- **✅ THREE ARCHITECTURE DEFECTS FIXED 2026-09-06** (found by an inventory review of all 19
  modes + 14 workflows, not by a failure). All three are the same shape: **a SCHEDULE was doing
  the job of a GUARD.** A cron is a convention; every manual trigger, relay and backup path
  walks straight past it.
  🔑 **1. `cron.all_modes_firing` — the 17-mode monitoring blind spot is closed.** Every mode
  already stamped `cron_last_<mode>` as its FIRST statement; the canary read exactly TWO of them
  (`delivery.morning`, `cron_last_weekly`). That is why `vix_check` and `digest` stayed broken
  for WEEKS behind green workflows. `scripts/canary.py::check_cron_freshness` now walks
  `_MODE_SCHEDULE` — a per-mode `(pred, done_by, since)` cadence table — and reports every mode.
  ⚠️ **It measures DISPATCH, not delivery, and the name says so.** `delivery.morning` still
  answers the stronger "did users get it" for the one mode worth a second check. Do not merge them.
  ⚠️ **Tolerance is ONE missed run, not zero** — deliberate. GitHub runs 1.6-6 h late,
  cron-job.org 503s, and a holiday legitimately skips the six session-bound modes. Two
  consecutive misses is a dead trigger; **two consecutive US market holidays do not exist**, so
  the holiday case can never reach the failing branch on its own. A check that cries wolf is
  worse than no check.
  🔎 `since=` on `watchdog`/`monthly_commentary`/`tax_harvest` is a fact about when the trigger
  was created, NOT a tolerance — before that date there is genuinely nothing to have missed, so
  the expected set is EMPTY rather than a pass-with-an-excuse.
  🚨 **A mode added to `run_modes.py` without an entry here is dispatched and never monitored.**
  Pinned: `test_the_schedule_table_covers_exactly_the_valid_modes`.
  ✅ **VERIFIED LIVE ON LABOR DAY, MONDAY 2026-09-07 — its first real trading holiday, one day
  after shipping.** Four of the six session-bound modes skipped, each naming the holiday:

        12:45 UTC  premarket     US market closed (Labor Day) — skipping [PREMARKET]
        14:00 UTC  vix_check     US market closed (Labor Day) — skipping [VIX_CHECK]
        19:30 UTC  close_check   US market closed (Labor Day) — skipping [CLOSE_CHECK]
        20:15 UTC  eod_summary   US market closed (Labor Day) — skipping [EOD_SUMMARY]

  ✅ **And the narrowness held — everything outside the set ran normally:** `morning` 11:00 (took
  its own market-closed path, crypto picks), `price_alerts` every 30 min 13:30-19:00 (crypto
  trades 24/7), `macro_alert` 21:00 (tomorrow's events are still real). That is the whole design
  in one day's log: gate the session, leave the rest alone.
  🔎 **What it prevented, concretely:** an end-of-day wrap-up about stock prices that never moved,
  and a VIX alert computed from a stale Friday close. Both would have been delivered.
  🔎 `confirmation` and `midday_check` were not caught in the sample but share the identical code
  path as the four above.

  🔑 **2. Trading-calendar gate at the DISPATCH layer** (`agent.SESSION_BOUND_MODES` +
  `_calendar_block_reason`). Only 3 of 19 modes knew about holidays. The rest ran against a shut
  market, and it is **not** harmless: `run_morning` still calls `save_picks()` for crypto on a
  holiday, so `load_picks()` is non-empty and `eod_summary`/`confirmation` send a full stock
  wrap-up about prices that never moved; `vix_check` reads the stale prior close and can
  re-alert. **Thanksgiving Nov 26 and Christmas Dec 25 are both weekdays.**
  ⚠️ **The set is SIX modes and must stay narrow** — only those whose own docstring defines them
  by the session ("45 min before market open", "after market close", "during market hours").
  **Crypto trades 24/7**, so `price_alerts`, `news_check`, `digest` and `morning` must keep
  running; widening this silently turns features OFF. Pinned by name in
  `test_non_session_modes_are_never_calendar_blocked`.
  🔎 It gates WEEKENDS too. None of the six has a weekend cron, so that costs nothing scheduled —
  it exists because a cron-job.org TEST RUN is a real production run, and on 2026-09-06 several
  were fired on a Saturday and sent nothing only because the market happened to be closed.
  🔑 **3. `friday_wrap` now checks that it is Friday**, and `run_watchdog` now stamps
  `cron_last_watchdog` — it was the ONE mode that never did, so the job that watches the morning
  run was itself the only unwatchable job in the system. The stamp is written BEFORE both
  guards: it records DISPATCH, and returning on a non-Friday/non-trading day is a legitimate
  outcome, not a missed run.
  🔎 Escape hatch is `FORCE_CALENDAR_RUN=1`, deliberately NOT `FORCE_MORNING` (which means
  "bypass the duplicate guard"). One flag meaning two things is how guards get bypassed by accident.
  ✅ 47 new tests, **all seven mutations checked** (empty gate set, guard removed, stamp removed,
  zero-tolerance, mode dropped from the table, `since` removed, weekend branch disabled) — each
  failed the expected tests. Full suite **1996 passed / 8 skipped**.
  ✅ **VERIFIED AGAINST PRODUCTION 2026-09-06 05:11 UTC** (canary run `34013357924`, dispatched
  by hand on `b9c7f25`):

        PASS  cron.all_modes_firing · 16/19 modes firing on schedule;
                                      3 not yet due (monthly_commentary, tax_harvest, watchdog)

  All 16 due modes read `ok last=2026-09-05`. **Zero false alarms on the first live run**, and
  the three "not yet due" are exactly the three carrying a `since=`. The cadence table matches
  the real `cron_last_*` values — which is the half that could not be checked locally, since
  there is no `.env` in this repo.
- **🔴 SUPABASE "Server disconnected" ON READS — diagnosed and fixed 2026-09-06.**
  🔎 **What is ESTABLISHED:** across recent runs, `full_sweep` logged it in **4 of 6** and
  `canary` in **0 of 6**; the sweep passed every time regardless. So it is intermittent, confined
  to the heaviest storage consumer, and non-fatal. Two workflows disagreeing is worth more than
  either one's log.
  🚨 **WHAT IS NOT ESTABLISHED — and an earlier version of this entry asserted it as fact.** It
  said full_sweep is "the long job", so "a pooled keep-alive connection sits idle long enough for
  the server to drop it". **Tested the same day and FALSIFIED**: disconnects do not correlate
  with run duration at all —

        93s -> 0     109s -> 2      72s -> 2
        73s -> 4      95s -> 0      70s -> 3
        67s -> 0                    72s -> 1

  The longest run had 2 and the second-longest had 0. **The mechanism is UNKNOWN.** The most that
  survives is "more storage operations, more chances to hit it" — which is a restatement of the
  asymmetry, not an explanation of it.
  🔑 **The retry is still correct, but as DEFENCE, not as a cure.** It is safe (reads only),
  preserves the raise, and costs nothing on the happy path — all true whatever the cause. Do not
  read it as "the disconnect problem is solved."
  ⏳ **NOT CONFIRMED BY THE FIRST RUN ON THE FIX** (`34047114598`, 2026-09-06, 60/60 paths OK):
  it logged ZERO disconnects and ZERO retries — but **5 of the 8 prior runs had >=1 disconnect,
  so a clean run happens ~38% of the time with no fix at all.** One quiet run is what chance
  predicts, not evidence. **The confirming observation is `transient on attempt 1/3` appearing in
  a log while the run still passes** — that shows the retry actually caught one. Until then this
  is untested in production.
  ✅ `SupabaseBackend._read_with_retry` — 3 attempts, 0.5s/1.0s backoff, on READS ONLY.
  ⚠️ **WRITES ARE DELIBERATELY NOT RETRIED HERE.** `write_user` is a compare-and-swap and its
  caller (`_row_mutate`) already owns the retry loop; re-driving a write from the storage layer
  would be a second writer racing the first. Pinned by
  `test_write_user_does_not_go_through_the_read_retry`.
  🚨 **IT STILL RAISES once attempts are exhausted, and that is load-bearing.** `_row_mutate`
  reads a version then writes with it, so a read returning `None` instead of raising would
  overwrite another user's row with a stale version. **Do not "improve" this into a soft
  return** — that mutation was tested and fails two tests.
  ⚠️ **Transience is decided by a MESSAGE WHITELIST, and that is a heuristic** — supabase-py
  wraps httpx and exposes no stable error taxonomy. Anything unrecognised (RLS `42501`, auth,
  schema) is treated as PERMANENT and raised at once: retrying a permission error only turns a
  clear failure into a slow one. The Aug 20/21 RLS outage is exactly the case that must stay
  loud. Markers: `server disconnected`, `connection reset`, `connection aborted`,
  `remotedisconnected`, `timed out`, `temporarily unavailable`.
  🔎 18 tests, 6 of 6 mutations caught.

- **🔴 SELF-HEAL FEEDBACK LOOP — found and closed 2026-09-06, `owner_only_checks.py`.**
  `canary.check_selfheal_health` reports on the SELF-HEALER, and its own docstring already
  promised the right behaviour — *"this reports to the OWNER, not to self-heal. Asking a broken
  self-healer to heal itself is not a plan."* **Nothing enforced it.** A red check makes the
  canary exit non-zero; `self_heal.yml` triggers on `workflow_run.conclusion == 'failure'`; so
  the healer was summoned to fix a report that it was broken.
  🚨 **The look-back is SEVEN DAYS, so the red outlives its cause by a week** — and every canary
  run in that week re-armed a path ending in an auto-merge to `main` and a Render deploy.
  Measured: Anthropic credit ran out 22:08 UTC 09-05, five self-heal runs failed, and the loop
  was still live at 05:13 UTC on 09-06 — hours after the credit was restored — spending the
  newly-added credits diagnosing findings that were already fixed. Run `34013454459` was
  cancelled by hand; it had written nothing.
  🔑 **The rule, worth generalising: a monitor that reports on the REPAIR SYSTEM must not be able
  to trigger the repair system.** Same shape as everything else in this file — a comment
  asserting a property that no code checks.
  🔎 **Two names are owner-only, each for its own reason.** `selfheal.healthy` is
  self-referential. `cron.all_modes_firing` because a dead trigger is a cron-job.org/PAT/schedule
  problem — self-heal edits CODE, so it cannot fix one, **but it CAN "fix" the symptom by
  loosening the check that reports it**, which would delete the monitoring outright. That is the
  worst available outcome.
  ⚠️ **IT FAILS OPEN, deliberately.** `all_owner_only()` is True only when the failing set is
  NON-EMPTY and every member is listed. An empty or unparseable set means "run self-heal", i.e.
  the old behaviour. Reversing that would silently disable the auto-fix net — strictly worse than
  the loop. Pinned by `test_an_EMPTY_set_FAILS_OPEN`.
  ⚠️ **`triage` is a SEPARATE JOB, and that is the load-bearing part.** A step-level `if:` would
  have to be repeated on every step in a 19 KB workflow, and the next step someone adds would
  silently bypass it. `needs:` cannot be forgotten. A manual `workflow_dispatch` always proceeds —
  it is the only safe way to exercise the healer without waiting for an outage.
  ⚠️ **A stand-down is ANNOUNCED, never silent** — it DMs the owner naming the failing checks.
  Silently not running the healer is precisely the "the net is down and nobody knows" failure the
  whole workflow exists to prevent.
  🔎 The triage regex is read OUT OF the workflow by the test and run against real
  `canary._check` output, so gate and test cannot drift. **Mutation note, stated honestly: 5 of 6
  mutations were caught; loosening `FAIL {2}` to `FAIL\s*` was NOT — it extracts the same names
  from real output, and both regex directions fail OPEN. Behaviour-preserving, not an escape.**
  ⏳ Two canary checks stay red on history whose cause is fixed: `runs.silent_failures` (26 h
  window, clears ~01:58 UTC 09-07) and `selfheal.healthy` (7-day, clears ~09-12). **Do not chase
  either.**
  🚨 **CORRECTION, same day: an earlier version of this line said "they no longer summon
  self-heal." That is FALSE for `runs.silent_failures`, which is NOT owner-only** — a run exiting
  0 while failing is usually a real code bug, exactly what self-heal is for. So the loop does not
  close until that 26 h window expires and `selfheal.healthy` is the only red left. Simulated
  against the real 554-line log of run `34013357924`:

        parsed failures : ['runs.silent_failures', 'selfheal.healthy']  -> self-heal RUNS
        after 01:58 UTC : ['selfheal.healthy']                          -> self-heal STANDS DOWN

  🔑 **DO NOT add `runs.silent_failures` to `OWNER_ONLY_CHECKS` to make the red go away.** That
  would gate a genuine bug detector in order to green a status line — the same move the gate was
  built to stop self-heal from making. The list earns entries by ARGUMENT, not by convenience.
- **🔎 ARCHITECTURE REVIEW 2026-09-06 — what was found and NOT fixed.** Three defects were fixed
  (see the entry above). The rest are product calls, recorded so they are decided rather than
  re-derived every few weeks. **None is a bug; do not "fix" them unprompted.**
  🔑 **The structural observation: the jobs are organised by CLOCK, not by QUESTION.** Six modes —
  `premarket`, `digest`, `confirmation`, `midday_check`, `close_check`, `eod_summary` — all answer
  *"how are my positions doing?"*, differing only in the hour. That is why the mode count keeps
  growing: a new hour looks like a new feature.
  🔎 **Notification load per user, per weekday: 4 guaranteed + up to 9 conditional.** Guaranteed
  (gated only on "you have picks/positions", not on anything having HAPPENED): `morning` 7:00,
  `digest` 9:30, `confirmation` ~11:00, `eod_summary` 16:15. Conditional: `news_check` ×2,
  `premarket`, `vix_check`, `midday_check`, `price_alerts`, `close_check`, `pre_earnings`,
  `macro_alert`. Plus Friday wrap, Saturday `weekly`, Sunday `week_ahead`. **At 3 users nobody
  has complained; this is the thing to look at FIRST if anyone ever does.**
  🚨🚨 **TWO OF THE THREE TRIM CANDIDATES WERE WRONG AND ARE WITHDRAWN (2026-09-06). Do not
  re-propose them.** The owner asked for both to be actioned; reading the bodies before deleting
  is what stopped it.
  ❌ **`confirmation` is NOT "digest two hours later".** It is 177 lines running **FOUR**
  independent fan-outs — `trailing_stops`, `earnings_warning`, `watchlist_signal`, and
  `confirmation`. Deleting the mode would have silently removed three unrelated user-facing
  features, and the only symptom would have been an ABSENCE. It is also a different SUBJECT from
  `digest`: picks and watchlist signals vs. a user's own open positions.
  🔑 **How the error happened, because it generalises: its docstring named 1 of its 4 jobs.**
  ("Load morning picks, fetch live prices, send comparison message.") The review was conducted
  from docstrings and schedules — the right altitude for finding *shapes*, the wrong one for
  concluding something is *redundant*. **A redundancy claim requires reading both bodies.**
  ✅ Docstring rewritten to name all four; `tests/test_confirmation_is_not_redundant.py` pins the
  four fan-out tags AND that the docstring mentions the three non-obvious ones, so the next
  reader — or a self-heal agent told to "simplify" — cannot make the same deletion.
  ❌ **The second `news_check` (13:00 ET) is NOT redundant.** Stories dedupe on
  user + symbol + title + day, gated by `_is_alerted`, so the afternoon run
  **cannot** resend a morning story — it only delivers news that did not exist at 08:30.
  Removing it drops real alerts. Pinned by `test_the_dedup_key_is_scoped_to_the_day_not_the_run`.
  🔎 **`prescreener`'s three triggers — MEASURED 2026-09-06, and the answer is the OPPOSITE of
  the recommendation.** "Drop one of the three" was wrong: the two GitHub crons are the weak
  pair, and the cron-job.org one is the strong trigger. Do not cut it.
  🔑 **The two GH crons are NOT independent backups — their lateness is CORRELATED**, because
  they share one scheduler queue. Observed starts against nominal 03:00/07:00 UTC:

        Aug 24  03:53 / 08:00     punctual        Aug 31  09:23 / 14:59   +6.4h / +8.0h
        Aug 25  03:48 / 07:49     punctual        Sep 01  08:20 / 12:30   +5.3h / +5.5h
        Aug 26  03:52 / 07:51     punctual        Sep 02  07:40 / 12:02   +4.7h / +5.0h
        Aug 27  13:50 / 18:12   +10.8h/+11.2h     Sep 03  07:49 / 12:02   +4.8h / +5.0h
        Aug 28  14:56 / 19:22   +11.9h/+12.4h     Sep 04  07:44 / 12:04   +4.7h / +5.1h

  **A backup that fails for the same reason as the primary is not a backup.** On the two bad days
  BOTH landed after the 11:00 UTC morning run they exist to serve.
  🔎 **Whichever lands last BEFORE 11:00 UTC wins** (the cache is overwritten, 10 h TTL). On
  punctual days that is the SECOND cron; at +5h it is the FIRST; at +11h neither. So the second
  cron is not dead weight — it is simply not a *backup*, it is a second lottery ticket in the
  same draw.
  📉 **Measured cost of a miss — 2 of 6 sampled mornings had no usable cache:**

        cache hit  (Sep 3, 3:02 old)      11:00:37 -> 11:02:54   2m17s
        cache MISS (Aug 28, 16:39 old)    11:00:37 -> 11:13:09  12m32s   full live 600-ticker screen

  The fallback WORKS — picks still went out, which is why this never surfaced as a failure. It
  costs ~10 min of delay on the morning briefing and a full extra screen against Yahoo/Finnhub.
  ✅ **NOW MONITORED (2026-09-06): `morning.cache_hit_rate`.** `run_morning` stamps each trading
  day's outcome into `morning_cache_history` (ET-date keyed, overwritten not appended so a
  `force=true` re-run cannot double-count; capped at 20; never raises — a monitoring write must
  not cost users their picks). The canary turns it into a rate.
  ⚠️ **THE THRESHOLD IS 50% MISS, NOT 0%, AND THAT IS THE DESIGN.** The observed ~33% is GitHub
  Actions scheduler lateness, correlated across both crons because they share one queue — **no
  code change fixes it**, so a check that reddens on it would be permanently red and therefore
  permanently ignored. What earns an alert is the cache failing MOST mornings, i.e. the
  prescreener pipeline itself has broken. Pinned by `test_the_observed_33pc_miss_rate_PASSES`.
  🔑 **The rate prints on the PASS line too — that is most of the value.** Failing is the smaller
  half; making a silent degradation VISIBLE is the point.
  🔎 Owner-only (`owner_only_checks.py`): self-heal cannot fix GitHub's scheduler, and its only
  available "fix" would be to loosen the threshold, i.e. delete the signal.
  🔎 Below 5 recorded mornings it reports the count and passes — no rate exists yet. Same
  reasoning as `since=` in `_MODE_SCHEDULE`, not an excuse.
  ✅ **FIXED 2026-09-06 — the retry now retries only what a retry can fix.**
  `_screener_cache_with_retry` looped 3x with 4 s sleeps on ANY empty result, because
  `load_screener_cache()` returned a bare `None` for a failed FETCH and for a cache that was
  simply 16 h old. Staleness cannot change between attempts, so a genuine miss slept 8 s **on the
  morning delivery path** to re-derive a foregone conclusion — the triple "too stale" line in any
  miss log. `config_manager.load_screener_cache_verdict()` now returns `(data, reason)`; only
  `CACHE_UNAVAILABLE` is retried.
  🚨 **CORRECTION to what this note said an hour earlier: "burns 3 Gist reads" was WRONG.**
  `_load_gist_file` memoises for `GIST_CACHE_TTL` (20 s) and the whole retry finishes in 8 s, so
  attempts 2-3 were served from MEMORY. The cost was 8 s of latency and three log lines, **not**
  three API calls. Measured from the constants, not assumed — and it is the fourth time today a
  figure got stated more confidently than its evidence.
  ⚠️ **`CACHE_UNAVAILABLE` deliberately covers BOTH a transient fetch failure and a genuinely
  absent file.** `_load_gist_file` swallows its exception and returns None for both, so that layer
  cannot distinguish them. Retrying an absent file is cheap; NOT retrying a flaky fetch costs
  users their picks. **Do not "tighten" this without first making the storage layer report
  transience.** Pinned by `test_an_unfetchable_cache_IS_retryable`.
  🔎 `load_screener_cache()` keeps its exact signature — `webhook.py` and `cmd_market.py` call it
  and only want the data.
  🔎 One existing test (`test_returns_none_when_all_attempts_fail`) had been passing for the WRONG
  REASON: it patched a `None` return, which under the new code fails to unpack, is caught by the
  broad `except Exception`, and retries anyway. Now patches a real verdict.
  ⏳ **NOT YET OBSERVABLE: the cron-job.org prescreener dispatch.** Before the 2026-09-05 cutover
  it relayed through a sleeping Render and 503'd; after it, the first weekday chance is **Monday
  2026-09-07**. cron-job.org is punctual to the second, so if it fires it is strictly the best of
  the three and should become PRIMARY — at which point ONE GH cron can go.
  🚨 **Decide on Monday's data, not on this note.** Cutting a GH cron today would remove the only
  trigger proven to have served a morning run.
  🔎 **Monitoring outnumbers the product on GitHub**: `synthetic_user` 8×/weekday + `full_sweep` 3×
  + `canary` + `evaluate_picks` + `analyze_engine` = **14 monitor runs per weekday for 3 users**.
  Minutes are free on a public repo so this costs nothing — but every one is a thing that can rot
  unobserved, which is the failure mode this project keeps hitting.
  ✅ **The trigger PAT does NOT expire** (owner, 2026-09-06). An earlier review ranked "all 17
  triggers 401 in December" as the top risk, reading `2026-12-04` from `docs/TRIGGER-MIGRATION.md`
  — where it was an **EXAMPLE of how to label a job**, not a recorded fact. Corrected at the
  source. **Same error class as every other derived-value-reported-as-measured in this repo: the
  tell is a figure that was ILLUSTRATIVE being written down in the vocabulary of MEASUREMENT.**
  ⚠️ The real trade it carries instead: a permanent credential in 18 places (17 cron-job.org jobs
  + the Render env) with nothing to force a rotation. Owner's call, made knowingly. Revoking it
  is 17 edits — budget for that rather than being surprised by it.
- **🔴 CORRECTION: "All 17 trigger jobs are now at `requestTimeout=120`" — that is IMPOSSIBLE and the note above is wrong.** cron-job.org's timeout field is `min=1 max=30`; verified in the UI 2026-09-05, `StockPulz-morning` reads `value=30 max=30`. No job can wait longer than 30 s. **A future session reading that line would think the cold-start problem was solved. It never was.**
- **🔴 The cold start is 54.9 s** (measured after 22 min of verified silence; PiQValet 59.0 s, PriceDrop 43.0 s on the same account). Nothing cron-job.org can do reaches that — **and tuning the timeout cannot help, because the requests are not timing out.** They are REFUSED by Render's edge in ~500 ms: 342 / 489 / 519 / 531 / 564 / 811 ms observed across the 13 failing jobs. Only `midday_check` ever showed a true 30 s hold.
- **⚠️ A `curl --max-time 30` DOES boot the instance — REPRODUCED 2/2 — and it is still irrelevant.** Trials 2026-09-05 01:40 and 03:28: curl held the full 30 s (`http=000`), and the app answered 90 s later in 3.6 s / 3.9 s. A third trial was invalid — an Auto-Deploy triggered by a docs-only push had woken the service first, which is its own lesson about `On Commit`. **The curl result was never WRONG, it was IRRELEVANT**, and that is the trap: two clients, the same 30 s budget, opposite outcomes.

        curl -m 30            holds the connection 30 s  -> boots the app   (2/2)
        cron-job.org's client refused in ~500 ms         -> never boots     (dozens)

  Something in how cron-job.org connects gets it turned away at Render's edge before a boot starts — HTTP version, TLS fingerprint, user-agent, unknown. **What matters operationally: no timeout setting on their side can fix it, because their requests are not timing out.** Confirmed by natural experiment: `prescreener` fired 03:00 UTC and the service was still cold at 03:09. **Never generalise Render edge behaviour from one client to another — the ground truth is cron-job.org's own execution history.**
- **🔴🔴 THREE "re-enable if downgraded to Free" INSTRUCTIONS ARE NOW LIVE, AND ALL THREE ARE TRAPS.** The downgrade happened 2026-09-02 22:04, so every one of these is now addressed to you:
    1. `keepwarm.yml` — "uncomment if the service is ever downgraded to Free". Its own comment two lines earlier says that costs **~744 h/mo = 99% of a 750 h cap shared by four apps**.
    2. `KEEPALIVE_ENABLED=1` — and note `KEEPWARM_HOURS_ET` **defaults to all 24 hours** (`range(24)`). Setting the first without the second is the 24/7 self-ping that suspended the whole account in August. The two live on separate comment lines and a hurried reader takes only the first.
    3. The cron-job.org `StockPulz-keepalive` job, currently Inactive.
  **None of them would fix the failing jobs anyway** — an in-process ping needs the process alive, so like the other two it can MAINTAIN warmth and can never ESTABLISH it. They would only add cost once something else wakes the app.
- **✅ THE FIX: point cron-job.org at GitHub's API instead of at this app.** `/trigger/<mode>` only relays, so the app is a sleeping messenger on the critical path. Replace each job with `POST https://api.github.com/repos/vsanil/stockpulz/actions/workflows/daily_run.yml/dispatches`, `Authorization: Bearer <fine-grained PAT, actions:write, this repo only>`, `Accept: application/vnd.github+json`, body `{"ref":"main","inputs":{"run_mode":"<mode>","force":"false","owner_only":"","mock_data":"false"}}` — byte-for-byte what `webhook.trigger_mode` already sends. Punctual, **zero Render hours**, immune to sleep. Success is **204**, not 200. Schedules and timezones do NOT change. Full runbook: `docs/TRIGGER-MIGRATION.md`.
  ✅ **DONE 2026-09-05** (`e58c254`): `daily_run.yml` now carries
  `concurrency: group: daily-run-${{ github.event.inputs.run_mode || 'prescreener' }}`, `cancel-in-progress: false`.
  🔑 **The `|| 'prescreener'` default is load-bearing, not padding.** `inputs.run_mode` is EMPTY on a `schedule` event, so the obvious bare expression strands the two scheduled prescreener crons in a `daily-run-` group of their own — separate from the `daily-run-prescreener` group cron-job.org's dispatch lands in. Prescreener is the ONE mode with three redundant triggers, i.e. exactly the mode a naive group would fail to protect. It also matches what "Set run mode" resolves both crons AND its unknown-schedule fallback to; keep the two in step.
  ⚠️ **Be honest about what this restored: concurrency SERIALISES, it does not SKIP.** A duplicate arriving after the first run finishes still runs in full. It prevents overlap (interleaved deliveries, racing writers) and coalesces bursts (GitHub holds at most one running + one pending per group). The `webhook.trigger_mode` marker is bypassed for 18 of the 19 modes.
  ✅ **CORRECTED 2026-09-06 — `morning` ALREADY HAS ITS OWN GUARD IN `agent.py`, and it fired.**
  An earlier version of this line said the same-day marker was "genuinely gone". It is not, for
  the mode that matters most: `main()` reads `cron_last_morning` and skips when it is already
  today (unless `MOCK_DATA` or `FORCE_MORNING`). **Proven live** — a `morning` TEST RUN at
  01:57 hit `Morning already ran today (2026-09-06T01:28) — skipping duplicate`, because the
  `weekly` run at 01:28 calls `run_morning` internally and stamped it. No Claude spend, no
  `save_picks()` overwrite, no broadcast.
  🔑 So the guard that survived the migration is **defence in depth at the point of use**,
  independent of the transport — which is exactly where a guard should live. The 18 other modes
  have no such check, but only `morning` both broadcasts picks AND costs money per run.
  **Do not pre-emptively rebuild the rest — wait for an observed duplicate.**
  🔎 `price_alerts` is unaffected: it was always in `webhook._MULTI_RUN_MODES`, exempt from the daily guard, so its 14 fires/day were never deduped anyway.
  ⚠️ **CORRECTED 2026-09-05 — an earlier version of this line said it RAISES Render hours ~+128 h/mo because "`daily_run.yml` curls the app during its run". That is WRONG.** Verified by reading the code: nothing in `daily_run.yml` or `agent.py` makes an HTTP request to the app. Every `APP_URL` reference builds a Telegram `web_app` BUTTON url, and `full_sweep` uses an in-process `app.test_client()`. **The migration costs ZERO Render hours, not +128.**
  🔑 Actual StockPulz Render draw now: the canary's deliberate wake (~8.5 h/mo), plus ~0.28 h per deploy (this is the only service with Auto-Deploy `On Commit`), plus real Telegram traffic. Scheduling draws nothing.
  🚨 **But the app is NOT free to let sleep.** The bot runs on a WEBHOOK to `<render>/webhook`, so every user interaction hits Render. Scheduling is off the critical path; *interactive* use is not. A first tap on a cold instance still waits ~55 s or gets dropped.
- **🚨 AN OPEN BROWSER TAB ON `/admin` PINS THIS SERVICE AWAKE 24/7.** Caught live 2026-09-04: `/admin` polls `/admin/data` every **60 s**, well inside the 15-min idle timer, so one forgotten tab costs **~720 h/mo**. In the log it is indistinguishable from a third-party monitor except by the `Referer`. **It also MASKS every sleep bug** — while it was open the service never slept, so all 17 cron jobs would have gone green and this whole outage would have looked fixed.
- **⚠️ This is the ONLY one of the four services with Auto-Deploy `On Commit`.** Every deploy wakes the instance ~0.28 h (five deploys on 2026-09-03). With the triggers migrated off the app, deploys become the largest controllable line in its bill.
- **⚠️ Free's 512 MB bit again:** "Instance failed — Ran out of memory (used over 512MB)", 2026-09-03. A second consequence of the downgrade, distinct from the scheduling breakage.
- **🔎 Two supported modes nothing ever triggers:** `monthly_commentary` and `tax_harvest` (both in `_VALID_MODES`, neither has a cron job). `tax_harvest` is seasonal and year-end is close.
  ⚠️ **`tax_harvest` was ALSO unreachable in code until 2026-09-05** — `detect_run_mode` rejected it, so wiring a cron job alone would not have worked. It is reachable now; `recap` still is not (absent from `webhook._VALID_MODES`).
- **🔎 Dead scheduling config, verified 2026-09-05:** `price_alerts.yml` is an ORPHAN (no schedule, nothing dispatches it; its own comment says it moved to cron-job.org — while `daily_run.yml`'s header still claims price alerts live there, which is now FALSE). Plus 6 Suspended Render cron jobs and the Inactive `StockPulz-keepalive`.
- **🔎 A ZERO IS NOT A RESULT UNTIL YOU CAN SAY WHICH ZERO IT IS.** `run_digest` printed `sent to 0 user(s)` for four different situations — nobody had positions, everyone paused, the handler crashed, the handler returned nothing. Three are fine and one is an outage. That ambiguity is precisely why the broken `/digest` ran unnoticed. It now counts every outcome and says `⚠️ DIGEST IS BROKEN for N of M` when any problem bucket is non-zero.
  🚨 **And the instrumentation cried wolf on its FIRST live run.** The handler sends the inline-keyboard version itself when `APP_URL` is set and returns `""` — a SENTINEL meaning "already delivered". Counting that falsy value as a defect reported a working digest as broken. **A warning that fires on a healthy run is why people stop reading warnings.** Only `None` is a defect now.

### 🚨🚨 THE ANTHROPIC API CREDIT IS EXHAUSTED (found 2026-09-05) — CHECK THIS FIRST

    Error code: 400 — invalid_request_error
    'Your credit balance is too low to access the Anthropic API.'

🔑 **This is bigger than any code bug in this file, because Claude IS the product here.**
`ai_analyzer.analyze_with_claude` selects the morning picks and has **no fallback**: it
retries with Haiku and then `raise RuntimeError(...)`. An exhausted balance is not a degraded
feature, it is **no picks**. Natural-language bot commands go the same way.
⚠️ It is a PAID API, entirely separate from the Render free tier this file spends so much
space protecting. Topping it up is an owner action; no code change helps.
🔎 **How it surfaced is the lesson.** Wiring up `monthly_commentary` made it run for the first
time ever, and it happens to be the ONE Claude path with a template fallback — so it degraded
LOUDLY (`Claude call failed, using template: …`) instead of failing. Every other path would
have failed silently at 06:00 CT the next weekday. **A feature with a fallback is where an
outage becomes visible; a feature without one is where it becomes damage.**

### ✅ Job-layer audit closed 2026-09-05 — what the trigger surface looks like now

    17 cron-job.org jobs  -> GitHub dispatch API (schedules unchanged)
    19 modes              -> run_modes.py is the SINGLE source of truth
    2 GitHub schedules    -> monthly_commentary (0 13 1 * *),
                             tax_harvest (0 14 1,15 11,12 *)
    deleted               -> price_alerts.yml (orphan), `recap` (unreachable)

- **🔑 ONLY `daily_run.yml` MAY SET `RUN_MODE`.** Every protection lives there: the run_mode
  allow-list, the per-mode `concurrency` group, and the full env — above all `OWNER_ONLY`.
  A second entry point silently opts out of all three. `price_alerts.yml` WAS exactly that:
  no schedule, nothing dispatched it, `daily_run.yml`'s header still pointed at it, and it ran
  the same agent with **eight env vars missing** including `OWNER_ONLY` — so its "Run workflow"
  button would have messaged every user with no containment. Deleted; pinned by a test.
- **⚠️ `monthly_commentary` and `tax_harvest` were HALF-WIRED** — both had modes in `agent.py`
  AND mappings in the "Set run mode" resolver, and neither had a `cron:` entry, so neither had
  ever run. **Half-wiring is invisible from either end**; only comparing the resolver against
  the schedule block reveals it, which is now a test. They sit on GitHub's scheduler on purpose:
  GH fires 1.6-6 h late, fatal for a market-timed job and irrelevant for a monthly commentary.
- **⚠️ The concurrency group is keyed on `github.event.schedule`, and the earlier
  `|| 'prescreener'` default is SUPERSEDED.** That default was load-bearing while prescreener
  was the only scheduled mode; adding these two crons turned it into a hazard, because every
  scheduled run then shared one group and **GitHub cancels the PENDING run when a third
  arrives** — a monthly job could be silently dropped behind two prescreener runs. Cost of the
  fix, stated plainly: the three prescreener triggers no longer share a group, acceptable only
  because they are 4+ h apart with a 30-min timeout and cannot overlap.
- **🔎 `recap` deleted** — it had a function and a dispatch branch but was never in
  `webhook._VALID_MODES`, so nothing could trigger it. Do not re-add without a trigger.

### 🔬 METHOD: what actually found eight bugs in one day

Every one of these was invisible to reading the code, and several were invisible to a passing
test suite. Worth copying, because the same four moves found all of them.

1. **RUN THE THING.** All 17 modes were executed for real (`owner_only=1`). Nothing in this
   repo had ever done that, and it immediately surfaced two production bugs that every monitor,
   test and green workflow had missed.
2. **MUTATION-CHECK EVERY GUARD.** A guard that has never been seen to fail is not known to
   work. This caught, in one day: a shadow-import detector that reported 0 on UNFIXED code; a
   call-site test that passed with the fix reverted; a `DRY_RUN` test asserting only a return
   value while the send still happened; a concurrency assertion matching the resolver instead
   of the group line; and a marker that was never pinned at all.
   🚨 **And verify the mutation APPLIED.** Three times a `.replace()` or `git checkout` silently
   changed the wrong line or nothing at all — **"did not apply" and "not pinned" look
   identical**, both report zero failures.
3. **A GUARD THAT CLAIMS A CLASS MUST BE CHECKED AGAINST A REAL INSTANCE.**
   `test_no_shadow_imports.py` said it caught "the whole class … keep it at zero" and had
   reported zero since July while a live instance sat in the tree — its predicate was line
   order, the bug was reachability.
4. **WATCH FOR THE TEST WHOSE NAME CONTRADICTS ITS BODY.** Three found today, all named for a
   failure and all asserting success (`..._is_NOT_VERIFIED_not_a_pass` with `assert ok`,
   `..._rather_than_passing_clean` with `is True`, and the unusable-answer case). The name is
   the author's intent; the assertion is what ships.

🔑 **The recurring defect class, stated once:** *a success with a failure printed inside it.*
`vix_check` (exit 0, alert never fired), `digest` (exit 0, zero delivery), `storage.surfaces`
(PASS while blind), `endpoint.health` (FAIL by design), `DRY_RUN` (documented, unenforced),
`weekly.on_github` (PASS with an excuse). All had been reporting healthy for weeks or months.
✅ **`canary.check_silent_failures` now watches for exactly this** — it reads the LOGS of
SUCCESSFUL `daily_run` runs, because an exit code is what a job CLAIMS and the log is what
happened. First live run caught 2 real failures with 0 false alarms.
⚠️ **Its hard half is NOT crying wolf.** The first version flagged the HEALTHY digest line,
because that summary reads `problems: 0 handler errored, …` and the bare marker matched its own
instrumentation. **A log scanner must not match the words a SUMMARY uses to report zero of that
thing.** Half its tests pin real green output that must stay silent.

### 🔬 ALL 17 MODES WERE RUN FOR REAL (2026-09-05) — two were silently broken

Nothing else in this repo had ever executed every mode. Doing it found two production
bugs that every monitor, test and green workflow had missed, because **both exited 0**.

    vix_check   "VIX fetch failed: float() argument must be ... not 'Series'"
    digest      "handler errored -- suppressed" -> "sent to 0 user(s)", exit 0

- **`vix_check`: yfinance ≥0.2.51 returns MULTI-LEVEL columns even for ONE ticker**, so
  `float(yf.download("^VIX")["Close"].iloc[-1])` gets a Series. A bare `except Exception`
  printed and returned, so the VIX alert had **never fired**. Fixed via new **`yf_utils.py`**
  (`close_series`/`latest_close`), applied at all **four** single-ticker download sites.
  ⚠️ `Ticker().history()` sites are deliberately NOT converted — `history()` returns FLAT
  columns, so those are genuine scalars. An over-broad first pass flagged them and would
  have rewritten working code.
- **`digest`: `UnboundLocalError`.** `cmd_market.py` re-imported `send_inline_keyboard`
  locally at line 635 inside an `if`, which binds the name local to ALL of `_cmd_market`
  (lines 36-1389) — so line 1385 failed on every path that skipped 635. Two more genuine
  sites of the same class were found and fixed: `run_price_alerts` (14 runs/weekday) and
  `_cmd_paper`.
- 🚨 **`tests/test_no_shadow_imports.py` did NOT catch it, while claiming to.** Its predicate
  is `use_line < import_line` — a SUBSET. The digest bug had the use at 1385 and the import
  at 635; it broke on REACHABILITY, not line order. The file said it "catches the whole
  class ... keep it at zero" and had reported zero since July with a live instance in the
  tree. Now has a second, reachability-based scan. **Generalise: when a guard claims a
  CLASS, mutation-check it against a real instance — a subset guard's zero is believed.**

### 🧪 TESTING A MODE — the two containment flags, and what each actually promises

    gh workflow run daily_run.yml -f run_mode=<mode> -f owner_only=1

    DRY_RUN=true    no message leaves the process. ENFORCED IN telegram_api
                    (send_message / send_inline_keyboard / send_photo /
                    broadcast_all / send_typing_action all short-circuit).
    OWNER_ONLY=1    the recipient list narrows to the owner. Sends still HAPPEN.

🔴 **`DRY_RUN` was a lie until 2026-09-05 and the shape is worth remembering.** `agent.py`'s
header documented `print message, don't send`, and it checked the flag at 13 call sites — but
NOT in `_fanout` → `broadcast_all`, the primary per-user delivery path (20+ call sites:
confirmation, eod_summary, vix_check, macro_alert, pre_earnings, weekly, week_ahead …), and
`telegram_api.py` contained no reference to it at all. A "dry" run would have messaged every
real user. **A flag whose guarantee depends on every caller remembering it is not a
guarantee** — it is now gated at the choke point, read at CALL time so a value set later is
still honoured.
⚠️ Neither flag suppresses SIDE EFFECTS: `_log_cron_run` still stamps `cron_last_<mode>` (so
test runs pollute what the canary reads), and `morning`'s `save_picks()` still writes.

⚠️ **Containment is PER-MODE and I proved that the hard way.** `owner_only=1` contained 16
of 17; `run_digest` and `run_recap` called `get_allowed_users()` directly instead of
`_all_recipients()`, so real digests went to all 3 users during testing. Both fixed, and an
AST test now bans any other function from reading the user list directly.
🚨 **Do NOT test `morning` (or `weekly`, which calls `run_morning` internally).** `save_picks()`
is NOT `DRY_RUN`-guarded, so `mock_data=true` writes MOCK PICKS to production storage, and a
real run spends Claude credits. `weekly` took 8m42s and did exactly that.
⚠️ Every mode stamps `cron_last_<mode>` unguarded, so test runs pollute what the canary reads.

### 🚨 An unknown `run_mode` silently became a DIFFERENT job (2026-09-05)

    run_mode=typo_not_a_real_mode  ->  Starting [CONFIRMATION]  ->  success

`detect_run_mode` treated an unrecognised value as "not forced" and fell back to CLOCK-based
detection. **Between 03:00-09:59 ET that fallback is `morning`, which broadcasts to every
user.** The gate was lost in the trigger migration: `webhook.trigger_mode` used to return
400, and GitHub accepts any string for a workflow input.
🔑 **Root cause was DRIFT, and it had already bitten.** The mode list existed THREE times —
`detect_run_mode`'s tuple, `main()`'s elif chain, `webhook._VALID_MODES` — and disagreed:
**`tax_harvest` was dispatched and allowed but NOT accepted, so that mode was unreachable
and ran something else.** Fixed by **`run_modes.py`** as the single source of truth for all
three, `check()` raising with a near-miss hint, and `daily_run.yml` validating before
`Run agent`. A test fails if the three ever disagree again.
⚠️ Behaviour change: a typo is now a HARD job failure. Deliberate — these modes are not
idempotent, so a crash beats a guess that messages users.

### 🚨 The migration broke TWO canary checks, and both failed in the QUIET direction (2026-09-05)

Both had `timeout=25` against a **54.9 s** cold start. The instant nothing scheduled woke the app any more, both stopped working — and **neither turned red**. Fixed in `9c99781` + `d2fad1c`.

- **`endpoint.health` was failing BY DESIGN, every run.** It reported "the app is down" for the sleeping state we deliberately engineered. **A check that fails by design is worse than no check: it teaches you to scroll past a red line, and the next red line is a real one.** Now WAKE-AND-MEASURE, distinguishing four states: awake → PASS with the response time; asleep → wake it, PASS, and **record the cold start**; `x-render-routing` containing `suspend` → FAIL, named as SUSPENDED (no cold start ever recovers that, only a human); unwakeable → FAIL, pointing at a failed deploy or crash loop.
  🔎 **Recording the cold start every run is the point.** That figure has gone stale twice in these notes and been re-quoted as measured long after it stopped being true. It is now produced fresh daily instead of trusted from a document.
  ⚠️ It WAKES the instance deliberately: ~0.28 h/run, ~8.5 h/mo of the 750 shared across four apps (~1%). **Do not "optimise" it back to a short timeout** — a fast reply measures whether something else happened to be pinging the app, not whether the app is healthy.
- **`storage.surfaces` was GREEN AND BLIND.** It stated the right rule in its own comment — *"a green line must never imply a check that could not run"* — then broke it three times over: every unverifiable path called `_check(..., True, ...)` with a "NOT VERIFIED" note. **A PASS with an excuse attached is still a PASS**: it lands in the report's `Passed:` list, never appears under FAILED, and exits 0. So the one monitor standing between us and a repeat of the 2026-08-23 split brain had silently stopped monitoring, and said so in a passing note nobody reads.
  🔑 **Unverifiable is now a FAILURE.** "I could not check" and "I checked and it is fine" must never render identically — that equivalence is exactly what let the original split brain run undetected for four days.
  🔎 It does NOT fail whenever the app sleeps: it reads the `/health` body `check_endpoints` already woke the instance to fetch, via `_HEALTH_BODY`. **`check_endpoints` MUST therefore precede `check_storage_surfaces` in `main()`** — reversing them does not crash, it silently makes storage.surfaces unable to verify anything. Pinned by `test_endpoints_runs_BEFORE_storage_surfaces`.
- 🔑 **The tell both shared, worth internalising: a check that reports "NOT VERIFIED" is reporting a FAILURE of itself.** Grep the canary for any other `_check(..., True, ...)` whose note describes something that did not happen.
  ⚠️ **And check the TEST NAMES against their assertions.** One guard here was called `test_an_unusable_answer_is_NOT_VERIFIED_not_a_pass` and its body read `assert ok` — the name states the rule, the assertion does the opposite. The same inversion as the bug it was guarding, written twice, which is how it survived.

- **⚠️ `keepwarm.yml` is NOT what actually keeps Render warm.** Measured over 13 consecutive runs its real cadence is **~53 min** (GitHub throttles `*/10` hard; gaps ranged 37–76 min) against Render's ~15 min idle timeout — it cannot hold the service up, it just wakes it periodically. The clean 15-min ticks visible in the Render log are the **cron-job.org `/health` job**. So narrowing the GH workflow alone does NOT fix the bill: **the cron-job.org keep-warm job must be narrowed to the same window**, or it keeps the service hot through the cold hours regardless.
- Window boundaries are load-bearing: it starts a full hour before the **11:00 UTC morning relay** (`/trigger/morning` must not hit a cold server — delivery is not idempotent, so a dropped relay means no picks). The 07:00 UTC `/trigger/prescreener` relay falls in the cold window deliberately — it is the redundant THIRD trigger; `daily_run.yml` runs the prescreener natively on GH Actions and needs no Render.
- 🚨🚨 **EVERYTHING IN THE NEXT FEW BULLETS ABOUT PLANS IS SUPERSEDED — StockPulz HAS BEEN ON
  RENDER FREE SINCE 2026-09-02 22:04** (its own service event log). The lines below that say
  "StockPulz is on STARTER", "it NEVER spins down", "draws NOTHING from the 750 h pool" and
  "there is no budget pressure" were true in August and are **FALSE now**. They are kept, not
  deleted, because the MEASUREMENTS in them (cold starts, the ~53 min keepwarm cadence, the
  per-account pool rule) are still valid — only the PLAN they assume changed.
  🔑 **This exact stale belief is what made the Sept 5 outage unreadable.** "stock-agent is paid,
  its 18 cron jobs are irrelevant to the budget" had a hidden `while paid` on it; the downgrade
  invalidated both halves at once and nobody re-read what had been dismissed *because* of the old
  plan. **On any tier change, re-read what was excluded, not just what was counted.**
  ⚠️ **DO NOT restore the keep-alive** per the "To restore after a downgrade to Free" line below.
  That advice predates the downgrade it describes: `keepwarm.yml`'s own comment says a 24/7 warm
  costs ~744 h/mo = 99% of the 750 h ACCOUNT cap, shared with three other apps. StockPulz is
  meant to sleep now — the whole point of moving the 17 triggers to GitHub's API was to take the
  app off the critical path so sleeping is FREE. Account total is ~390 h/mo ≈ 52% of cap.
  🔎 `.env.example`'s `KEEPALIVE_ENABLED` note carried the same false "on STARTER, never idles"
  line and was corrected 2026-09-06.
- **🔴 KEEP-ALIVE IS FULLY DISABLED for StockPulz (Aug 11) — all THREE mechanisms, disabled not deleted.** On Starter the service never spins down, so every ping woke something already awake.
  1. `webhook._keep_alive_loop` — gated by **`KEEPALIVE_ENABLED`** (default OFF); the loop returns before issuing any request. Guard: `test_the_loop_returns_without_pinging` asserts NO request is made, not merely that a flag is False.
  2. `.github/workflows/keepwarm.yml` — `schedule:` commented out, `workflow_dispatch` kept. It was firing ~27×/day and cluttering the Actions history enough to help hide a failing `Tests` run.
  3. cron-job.org job `7746621` — `enabled: false`.
  - **To restore after a downgrade to Free**: set `KEEPALIVE_ENABLED=1`, optionally `KEEPWARM_HOURS_ET=6,7,8,9,10,11,12,13` to narrow it, uncomment the `keepwarm.yml` schedule, and re-enable job `7746621`. **Any window MUST cover the 7 AM ET morning relay with buffer** — delivery is not idempotent, so a relay landing on a cold server means no picks that day.
- **🔴 RE-MEASURED Aug 19 — the free-tier arithmetic below is STALE. `stock-agent`, `Paywise` AND `PriceDrop` are ALL on STARTER now; **QuizMania is the only FREE service on the account**, so it alone draws on the 750 h pool — and it exhausted them and was **suspended for billing on 2026-08-18** (same as Jun 20 → resumed Jul 1, i.e. it resumes when the cycle rolls over). Every instance-hour calculation further down was written when PiQValet/Paywise and pricedrop were free and no longer describes this account. **Re-read plans from `GET /v1/services` before doing this arithmetic again** — that endpoint works with the read-only key.
- **🔴 StockPulz is on Render's STARTER (paid) plan. It NEVER spins down and draws NOTHING from the 750 h free pool.** Everything below about keep-warm windows is therefore DORMANT for StockPulz — the pings, the `keepwarm.yml` schedule and the `_in_keepwarm_window()` gate are all no-ops while it is paid. **Only PiQValet and pricedrop (both free) consume the pool: ~380 h/mo of 750 (51%), ~370 h headroom.** There is no budget pressure.
  - **Proven empirically, not assumed** (Aug 11, same account, same night): PiQValet went cold after 20 min silence (**60.6 s** cold start), pricedrop likewise (**41.8 s**), StockPulz stayed warm through **45 minutes of total verified silence** (0.38 s) with every schedule closed and the self-ping gate live in a deploy-verified commit. Two free services idled exactly as documented; the paid one never did.
  - **If StockPulz is ever downgraded to Free** (listed elsewhere as a post-launch option), all of the keep-warm machinery becomes live again and the arithmetic below starts to matter. Re-read it then; do not act on it now.
  - ⚠️ Costly lesson: an entire evening of window tuning, four invalidated experiments and two rounds of cutting PiQValet's availability came from never checking the instance type. **Check the plan BEFORE modelling instance hours.**
- **🔴 Window arithmetic MUST use the union of keep-warm AND every trigger — a naive `hours_a + hours_b` is wrong and was off by 1.4 h/day here.** StockPulz's out-of-window triggers (price_alerts to 19:00 UTC, close_check, pre_earnings, eod_summary, macro_alert, friday_wrap, the 03:00 UTC prescreener relay) each wake Render ~15 min. Compute with the interval-union script pattern, never by adding window lengths.
- **Account budget as of Aug 11 2026 (31-day month): StockPulz 379 + PiQValet 372 + pricedrop 8 = 758 h vs the 750 cap — ~8 h OVER in 31-day months, ~734 h (under) in 30-day ones.** Owner's call, made knowingly. Levers if it bites: PiQValet or StockPulz to 11 h (−31 h), or disable the REDUNDANT cron-job.org `/trigger/prescreener` relay (job `7727066`, −6 h — `daily_run.yml` already runs the prescreener natively on GH, so the relay adds nothing). **The 750 h are per ACCOUNT: two warm apps do not comfortably fit, and $7/mo on ONE service removes it from the free pool entirely, freeing all 750 for the rest.**
- **Every scheduled trigger wakes Render for ~15 min, so crons cost instance-hours too.** StockPulz's 17 cron-job.org trigger jobs alone hold it up **~5 h/weekday (~111 h/mo)** with no keep-warm at all — measured, not estimated. This is why the keep-warm window is cheaper than it looks (most triggers fall inside it) and why "turn keep-warm off" never means zero.
- **cron-job.org job `7746621` (`StockPulz-keepalive`, `/health`) is the real keep-warm.** Narrowed Aug 10 2026 from `hours=[-1]` (every hour, 24/7) to the 18-hour window `[0,1,2,3,10..23]` UTC at `:00/:15/:30/:45`. Patch it via `PATCH https://api.cron-job.org/jobs/7746621` with `{"job":{"schedule":{...}}}` and `Authorization: Bearer $CRONJOB_API_KEY` (key is in `.env`, git-ignored). The morning relay is job `7726933`, hour 7 `America/New_York` — the window opens an hour ahead of it in both EDT and EST.
- **🔴 Render's 750 free instance-hours are per ACCOUNT, shared across every FREE service on it — not per service. Paid (Starter) services are excluded from the pool entirely.** The same cron-job.org account also keeps **PiQValet** (`paywise-cg8z.onrender.com`, ~496 h/mo) and **pricedrop** (~31 h/mo) alive. If those sit on the same Render account, the free budget was being asked for ~1,240 h against a 750 h cap, and StockPulz's window alone does not fix it — total after the narrowing is ~1,085 h. **Verify in the Render dashboard whether these share an account before concluding StockPulz is the cause of a bill.**
- **`traffic_tracker.py` + the admin "Traffic by hour" card answer whether the cold window costs anyone anything** — the input to a future "upgrade Render" decision. `@app.before_request` in webhook.py counts real interactions per UTC hour into `traffic_hours.json`.
- **🔴 `/health` MUST stay excluded from the count** (`_TRAFFIC_SKIP_PREFIXES`). It is the keep-warm ping itself, firing 4×/hour around the clock — counting it would make every hour look busy and destroy the whole measurement. `/trigger/*` is excluded for the same reason (crons, not people). Guard: `TestKeepWarmPingIsNeverCounted`.
- **🔴 The Full Sweep was 99.8% of the traffic card (found 2026-11-14).** It drives the real Flask app in-process as the admin, so `before_request` counted every request — and each run is a fresh process under 90 s old, so every one was flagged a COLD START. Measured: 42 runs × 33 requests = **1,386 of November's 1,389 "interactions"**, all under the owner's id, all cold; the real figure was 3 hits, 2 of them cold. **The tell: every hour's count was a multiple of 33.** `full_sweep._mute_traffic()` now switches `record`/`flush` off before the first request (same two lines as `dev_server.py`). **Rule: anything that drives `webhook.app` in-process — a monitor, a script, a dev server — must mute `traffic_tracker` first; `/health` being excluded does not cover it.** Counts stored before 2026-11-14 are still polluted (not cleaned); read any month up to and including 2026-11 with the owner's row subtracted. Guard: `TestTheSweepIsNotCountedAsTraffic` drives the real `main()`, with a control proving the same request IS counted without the mute; 4 of 4 mutations caught.
- **🔴 Then the DEPLOYS turned out to be the rest of it (2026-11-15).** With the sweep cleaned out,
  November showed 13 "cold-start interactions", all `anon`. They lined up one-for-one with
  deploys: 03h 1 deploy/1 hit, 04h 3/5 (2 pre-existing), 05h 2/2, 06h 3/4, and the lone 14h hit
  matched the 11-12 deploy. Every boot is probed at the ROOT address, and a probe of a just-booted
  process is cold by definition. `webhook._is_user_traffic(path, method)` is now the ONE rule: the
  skip prefixes, plus `/` matched EXACTLY (as a prefix it would skip everything), plus HEAD and
  OPTIONS. **I had told the owner those hits were real users each waiting a minute for a sleeping
  server — wrong, and it would have fed the paid-plan decision.** Honest reading of November: no
  identified real user recorded at all. Hits stored before this fix still include one `anon` cold
  hit per deploy; they were not cleaned. *The probe evidence is the timing match; the request
  itself was never seen (Render logs were not readable in that session).* Guard:
  `TestDeployProbesAreNeverCounted`; 3 of 3 mutations caught.
- **🔴 And the sweep was also stamping the OWNER as active (2026-11-15).** /admin read
  "1 active today" with the owner last seen at 00:01 UTC — the sweep. Each run drives 16 bot
  commands through the real `handle_incoming_command`, which stamped `last_seen` and appended a
  `command` event to the activity log: **~18 writes to the live store per run, three times a day,
  from a monitor whose header says READ-ONLY**, and an owner activity log full of sweep commands.
  The recording is now the module-level `bot_commands._record_activity(chat_id, text)`, and
  `full_sweep._mute_activity()` replaces it before the first command. Real users are unaffected
  (pinned). **Third thing the sweep was writing under the owner's id — traffic, cold starts,
  activity. Rule: anything that drives the app as a real account must be checked for every
  SIDE EFFECT of the paths it drives, not just the one that surfaced.**
  ⚠️ `fs.main()` leaves these mutes on for the life of the process; `tests/test_full_sweep.py` has
  an autouse fixture that restores them, or the next test inherits a silenced recorder.
- **Cleanup of the stored pollution (2026-11-15): `scripts/clean_traffic.py` via the manual
  `clean_traffic.yml`.** Attribution is by EVIDENCE: the GitHub API gives every Full Sweep run's
  start time, and a run made 33 counted requests (measured). Per UTC hour it removes at most
  33 x the runs that started there plus the previous hour's unused capacity (a run at :59 spills
  over), and only the owner's COLD hits. Warm hits, other users and any owner activity beyond that
  stay. (An exact-multiple rule was tried first and left 21 polluted hours.) Dry run by default;
  refuses any store but Supabase. Guard: `tests/test_clean_traffic.py`.
- ✅ **APPLIED 2026-11-15 (run 43679862624): 10,251 sweep hits removed** (Aug 2,825 · Sep 2,971 ·
  Oct 3,069 · Nov 1,386); owner hits 10,460 → 209. November is now 8 hits, none from the owner.
  What remains for the owner in Aug-Oct (170 / 13 / 26) is activity the runs cannot account for —
  real use, or Aug sweep runs that made more than 33 requests — and is deliberately kept. Backup:
  Supabase document `traffic_hours.before_cleanup_2026-11-15.json`.
- **The workflow was DELETED after the run, on purpose.** Re-running it would attribute later,
  genuine owner cold hits in those hours to sweep runs that ran before the fix. The script stays
  for the record; do not wire it to a trigger again.
- **🔴 `mutate_gist_file`'s mutator MUST return `(new_contents, result)` — a bare dict raises "not enough values to unpack", and `flush()` SWALLOWS it.** The traffic tracker shipped with `return _merge(...)` and therefore **never wrote a single row**; it was invisible because the failure is caught by design (telemetry must not break a request) and the canary/full sweep stayed green. Found only by reading a full-sweep log line, not by any test.
- **🔴 The test stub is what hid it: it did `self.data = mutator(self.data)`, accepting a bare return value — a CONVENIENT contract, not the real one.** This is the same class as the screener goldens stubbing `_alpaca_single_bars`. **Rule: a stub must enforce the real signature; if it is more permissive than production, it certifies bugs.** The corrected `_Store.mutate` unpacks the 2-tuple and takes `default=` — verified it FAILS 5 tests against the broken code.
- **🔴 COLD hits flush IMMEDIATELY; warm hits batch.** The obvious design (count in memory, flush on a timer) loses exactly the data this exists to collect: a lone 3 AM tap wakes the server, increments a counter, and Render spins the process down ~15 min later — the count dies with the process. Isolated cold-window events are the MOST likely to be lost and they are the entire point. Cold hits are rare, so an immediate write is affordable. Guard: `TestColdHitsSurviveSpinDown`, incl. a simulated process death. **Never "optimise" the cold flush into the batch.**
- **🔴 …but the immediate flush is DEBOUNCED (`_MIN_COLD_FLUSH_GAP = 20s`).** `_PROC_START` makes EVERY request in the first `COLD_START_SECS` look cold, so a burst fired one gist PATCH per request. Observed live Aug 12: **6× `409 Conflict` on `traffic_hours.json` in one full sweep**, plus collateral 409s on `user_configs.json` and a trade log. That matters beyond noise — **rapid successive PATCHes to one gist are what tripped GitHub's secondary rate limit on Jul 3 and left the admin's alerts wiped** when the RESTORE was the blocked call. The FIRST cold hit still flushes immediately (a lone 3 AM tap must survive the spin-down); only bursts throttle, and a burst means the process is busy so it is not about to idle out. Guard: `TestColdFlushIsDebounced` — verified the burst test fails against the undebounced version.
- **Found by reading a GREEN sweep's log body**, not its `60/60`. Same lesson as the fenced-JSON and traffic-contract bugs: the pass count says every path returned 200, never that every feature worked.
- **The metric is cold STARTS, not hits during cold hours.** A 04:30 request landing on an already-warm server cost the user nothing and argues for nothing. `_PROC_START` is set at import; a request arriving within `COLD_START_SECS` (90s) of boot means the process booted to serve it. Only those justify paying.
- `flush()` subtracts exactly what it wrote rather than clearing, so a hit landing mid-write survives; a failed write KEEPS the counts for the next attempt (never silently discarded). `summarise()` merges unflushed pending counts so the card can't under-report while hits sit batched. **A test that bumps the counter before calling flush proves nothing** — the injection must happen inside the mutator.
- Card states two honesty caveats that must stay: an empty chart reads as **"no data"**, never "nobody uses it at night"; and the number is a **floor** — a cold `/start` dropped before Flask handles it leaves no request to count.
- `get_recent_stats()` in `performance_tracker.py` now returns both `avg_return` and `median_return`
- The morning message perf bar uses `median_return` (outlier-resistant) — a single large crypto return can make `avg_return` misleading (e.g. +441%)
- All other callers (cmd_market.py, cmd_trades.py, cmd_admin.py) still use `avg_return` — do not change those without checking the display context
- **Weekly-recap Avg-line dot = ALPHA, not absolute return** (`formatters._section`). When a benchmark (`spy`) is present the 🟢/🟡/🔴 reflects vs-S&P: 🟢 beat, 🟡 in line (within 1%), 🔴 trailed by >1%. Only falls back to absolute-return direction when there's no benchmark (e.g. the crypto section passes `spy=None`). A green dot next to a negative `(-x%)` alpha was the contradiction that prompted this. Guard: `TestWeeklyRecapAlphaDot` in tests/test_formatters.py.

### Commit discipline
- Always `git add` ALL changed files together — never leave related changes uncommitted
- Provide the full git command (add + commit + push) at the end of every change set

### Read before editing
- Always read the full function/block before modifying it — never edit blindly from grep results alone
- When a bug is in function X, also read all callers of X before deciding the fix
- When adding a field to an API response, read the frontend render function to confirm it actually uses it

### Full data flow verification
- For every change, trace the complete chain: user action → JS handler → API call → Python endpoint → storage → response → JS render
- If any link in that chain is missing or broken, fix the whole chain — not just the link you noticed
- When a feature "doesn't work", check all 5 layers before concluding where the bug is

### Error handling — every async path needs it
- Every `api(...)` call in the frontend must have a try/catch with visible user feedback (toast or inline message)
- Every Python endpoint must handle exceptions and return a meaningful error response, not a 500
- Loading states: every async section must show a spinner/skeleton while fetching and hide it on completion or error

### UI/UX standards
- Every action must give immediate feedback — button state change, haptic, or toast within 200ms
- Never leave a button enabled while its async action is in-flight — always disable + show loading text
- Empty states must be handled: if a list/section has no data, show a helpful message, not a blank space
- All overlays/sheets must close cleanly — reset all inputs, clear error states, re-enable buttons
- Mobile-first: all UI must work on a narrow 375px viewport with touch targets ≥ 44px

### Cache invalidation
- When server data changes (position updated, pick bought, watchlist changed), always call `_invalidatePortfolioCache()` or equivalent and set `loadedTabs[tab] = false` for affected tabs
- Never show stale data after a write — reload the affected tab/section immediately after a successful save
- **Watchlist tab is stale-while-revalidate cached** (`_WATCH_LS_KEY = 'sp_watch_v1'`, localStorage — survives app close; sessionStorage doesn't). `loadWatchlist` paints cached tickers+prices+sparklines INSTANTLY (no spinner/"…"), then live-refetches and updates in place; it only re-renders structure when the ticker SET changed (`_sameTickers`) so there's no flash on same-set reopen. Prices go through the extracted `_refreshWatchPrices(tickers)` (used by both `renderWatchlist` and the reopen path); sparkline draw is the extracted `_drawWatchSpark(t, closes)`. **Rule: any watchlist mutation (add/remove/add-from-pick) MUST call `_invalidateWatchCache()` so a removed ticker can't reappear on the next open** (mirrors the picks `_PICKS_LS_KEY` cache). Live price always overwrites the cached value within ~1s — cache is first-paint only, never a freshness downgrade. Cache is dropped after 24h.

### pandas 2.x compatibility — always use StringIO
- `pd.read_html(string)` and `pd.read_csv(string)` no longer accept raw HTML/CSV strings in pandas 2.x — they try to open the string as a file path and raise `[Errno 2] No such file or directory`
- Always wrap response text: `pd.read_html(StringIO(resp.text))` / `pd.read_csv(StringIO(resp.text))`
- When touching any file that calls `pd.read_html` or `pd.read_csv` with response content, grep all call sites and verify they all use `StringIO`
- Every module that makes external HTTP calls and parses the response must have at least one mocked response test

### Syntax check before declaring done
- After editing any Python file, run `python -m py_compile <file>` mentally or literally — never skip this
- After editing index.html JS, run `python scripts/check_js.py` (or `pytest tests/test_frontend_js.py`) — no exceptions
  - This catches: Node.js syntax errors, TDZ bugs (let/const used in IIFEs before declaration), blocked Telegram APIs
  - The TDZ bug class is SILENT at parse time — `node --check` does not catch it, only this checker does
  - Root cause: a `let`/`const` variable assigned inside a top-level IIFE before its declaration line crashes the entire script at runtime (ReferenceError = blank page). Always move such assignments inside the `_appReady` listener
- A change is NOT done until syntax is verified

### Daily canary — synthetic E2E monitor (catches what mocked tests can't)
- `scripts/canary.py` is a live-data "fake user" run daily by `.github/workflows/canary.yml` (12:30 UTC) that exercises the whole app AS THE ADMIN and DMs a pass/fail report. It's the safety net for the class of bug the 649 mocked tests never see (cold starts, rate limits, stale/real data, delivery, live-price math). Run locally: `python3 scripts/canary.py --dry-run`.
- It checks: picks integrity+math, live price sanity (BTC/ETH ranges, CoinGecko cache), sizing math, backtest non-overlap, delivery/cron health (time-aware via `_expected_delivery_date`), `/health`, and MUTATING round-trips (paper buy → entry==per-share-price not the $ total; alert add→replace→remove; watchlist add) each wrapped in **snapshot→act→restore** so the admin's real data is byte-identical after a run.
- **`_check(name, ok, detail, fail_detail=...)`: `detail` is the PASS note (state the fact observed), `fail_detail` is the FAILURE note (state the consequence).** They used to be one field, so a warning-worded note printed on a PASS line — `price_guard` read "plausible_price lets a $0.01/spike through" while green, the exact opposite of what happened. **Rule: never write a canary note as a warning unless it's `fail_detail` (or the check is a hardcoded `ok=False` branch).** Guard: `TestCanaryHelpers` in tests/test_canary.py.
- **Rule: when you add or change a user-facing feature or a calculation, add a matching canary check** — that's how a real-world regression gets caught automatically instead of the owner finding it in a screenshot. Keep every mutating check snapshot/restore-safe.
- **Canary checks must tolerate state the synthetic-user bot leaves on the admin account.** Both run on the admin; the synthetic bot holds persistent real+paper positions (ETH, VERX, APD…). A canary check that assumes a CLEAN slate will false-alarm — e.g. `paper.crypto_fractional` bought $200 of ETH and asserted `entry within 2% of live`, but the synthetic bot's pre-existing ETH made `paper_buy` aggregate (correct) so the weighted-avg entry drifted >2%. Fix pattern: assert on the **delta of this action** (shares added ≈ 200/price) and bound aggregates by first principles (a weighted-avg entry always sits between the old entry and the new buy price), NOT `≈ live`. **Rule: any canary check that buys/logs a ticker the synthetic bot might also hold must be delta-based / pre-existing-position-safe, never assume the position starts empty.**
- **Canary crypto checks must test the USER path, not the upstream API.** `prices.btc_sane`/`eth_sane` called `cg_prices()` directly (raw CoinGecko, no fallback), so a transient CoinGecko blip failed the canary while the app was fine — `market_data.get_live_price` falls back to yfinance `-USD`. They now use `get_live_price`. **Rule: a canary check should fail when USERS would be affected, not when a third-party API hiccups.**
- **`prices.cg_cache` was a FALSE PASS.** It compared `cg2.get(id) == btc`; when CoinGecko returned nothing both were `None` and `None == None` PASSED — the check was greenest when crypto pricing was completely broken. It now requires a real positive price AND stability. **Rule: an equality-based check must assert the value is VALID, never just that two reads agree — two failures agree too.**
- **Canary PAPER buys must top up cash first — the synthetic bot drains it.** The synthetic-user bot paper-buys daily and never resets, so the admin's paper cash slid from $15,888 → $271 across 33 positions. `paper_buy` correctly REJECTS a buy it can't afford and stores nothing → `paper.entry_is_price` false-failed with "position not stored after paper_buy". Fix: both paper round-trips (AAPL $1000, ETH $200) call `paper_add_cash(...)` when cash is short; the snapshot restores `user_paper.json` so real cash is unchanged. **Rule: any canary check that spends paper cash must ensure funds first (top up inside snapshot/restore), never assume the account can afford the test.** NOTE: the synthetic bot's own paper-buys now fail on low cash (coverage degrades) — acceptable since the account is reset before real use; give it a periodic paper top-up/reset if continued paper-path coverage is wanted.
- **Delivery/freshness checks accept a WINDOW `[expected, today]`, not `== expected`.** The app delivers crypto picks on WEEKENDS too (crypto 24/7), stamping the weekend date — which is fresher than the prior-weekday floor from `_expected_delivery_date()`. A rigid `==` false-alarmed on Sat Jul 18 (saved 07-18, floor 07-17). `_delivery_fresh(actual, expected)` now checks `expected <= actual <= today` — accepts weekend delivery, still catches a genuinely stale file (older than expected) or an impossible future date. **Rule: a delivery/freshness assertion must model that the latest legit stamp can be today (weekend crypto) OR the prior weekday — bound a window, never pin one date.**

### Local-only false alarm: yfinance fails TLS on this Mac (curl_cffi), `requests` does not
- Running `scripts/canary.py` or `full_sweep.py` **locally** can fail `alert.add` ("Could not fetch price for MSFT") and `/api/miniapp/news/<T>` with `curl: (60) SSL certificate problem: self signed certificate in certificate chain`. **This is not a code bug.** There is a TLS-intercepting proxy on the dev machine: `requests` (certifi + system store) connects fine, but **yfinance uses `curl_cffi`, which bundles its OWN CA and does not see the proxy's root cert**. Telegram sends from the same box fail with `SSLEOFError` for the same reason.
- Tell-tale: `prices.stocks` PASSES (that path is `requests`-based) while a yfinance-backed check in the SAME run fails. Also `_current_price("MSFT")` logging `MSFT-USD` is BY DESIGN — the plain symbol is tried first and its failure is swallowed; the `-USD` retry is the documented "catch crypto not in `_CRYPTO_SYMBOLS`" fallback, not a crypto-suffix bug.
- **Rule: before treating a local canary/full-sweep failure as real, re-run it on GitHub Actions** (`gh workflow run "Daily Canary"` / `"Full Sweep"`, then `gh run watch <id>`). CI has clean TLS and is the authority. Verified Aug 5: local 31/32 + 59/60 → CI **34/34 and 60/60** on the same commit.

### Synthetic-user bot — accumulating stabilization tester (`scripts/synthetic_user.py`)
- Distinct from the canary (which round-trips + restores). This one behaves like a real active user on the ADMIN account and LEAVES its activity so time-based bugs (P&L drift, alerts firing, position tracking over days) surface. Scheduled by `.github/workflows/synthetic_user.yml`: `--phase open` at 12:00 UTC (8 AM ET) logs REAL "I Bought This" positions + paper-buys from the day's picks, sets target alerts, watchlists them; `--phase manage` HOURLY 14:00–20:00 UTC (10 AM–4 PM ET) sells its winners at target / cuts at stop (real via `close_trade`, paper via `paper_sell`). `open` always DMs a report; `manage` reports ONLY when it actually sells/cuts/errors (`phase_manage` returns actionable-only events; empty list → `main` stays silent) so the hourly cadence doesn't spam the admin — the full run is still in the Actions log. Both phases are per-ticker try/except so one bad ticker never aborts the run; `open` records state the instant a position is logged + saves in a `finally` so a logged position is never orphaned (a `manage` error keeps tracking the ticker + surfaces the error).
- **`open` tops up paper cash when low** (`< _MAX_PAPER*_PAPER_USD + 200`) via `paper_add_cash` before the paper buys, so the accumulating bot doesn't drain cash to the point `paper_buy` starts silently rejecting (it hit $271/33 positions). `paper_add_cash` bumps `starting_cash` too, so the paper return % stays honest. This keeps the paper-buy path exercised daily; the account is still reset before real use.
- **SAFETY (do not break): it tracks ONLY the tickers it opened in a PER-ACCOUNT Gist state file and manages only those — it must NEVER close positions a human opened.**

### Test-account split + pick evaluation (Jul 29, 2026 — owner's decision)
- **The synthetic bot trades on a VIRTUAL test account**, not the owner's: `_TRADE_ID = SYNTHETIC_CHAT_ID or config_manager.DEFAULT_TEST_CHAT_ID ("900000001")`. Reports still DM `_OWNER_ID = TELEGRAM_CHAT_ID`. The id is a storage identity only — no real Telegram user behind it.
- **The test id is deliberately NOT in `allowed_users`.** That single fact gives the exclusions for free: no broadcasts, and it's excluded from `build_community_stats` / `get_performance_context` (both iterate allowed users) — so **a robot's mechanical fills can never steer real users' picks or inflate the community numbers they see.** Do not "helpfully" add it to the allowlist.
- **🔴 A PHANTOM ID SAT IN `allowed_users` FOR AN UNKNOWN TIME AND BROKE EVERY FAN-OUT
  (found + removed 2026-09-06).** `999888777` was in the allowlist and is **not** a test id —
  `get_test_users()` returns only `{900000001, 900000010, 900000011}` (DEFAULT_TEST_CHAT_ID +
  ARM_CHAT_IDS + `$SYNTHETIC_CHAT_ID`, and that env var is **not passed to `daily_run.yml`**).
  So `is_test_user("999888777")` was False, `_skip_test_user` did not skip it, and **every
  broadcast attempted a real Telegram send to a dead chat_id**:

        confirmation:  1 user(s) had a failed send: ['999888777']
        weekly_recap:  1 user(s) had a failed send: ['999888777']
        friday_wrap:   1 user(s) had a failed send: ['999888777']

  🔑 **The hazard is the one the `_skip_test_user` docstring already names** — a permanent
  "chat not found" in the logs **masks a REAL user who blocked the bot**. The guard existed and
  simply did not cover this id, because the rule below is written about the SYNTHETIC id while
  nothing watched for a stale or mistyped one.
  ✅ Fixed with the purpose-built `/removeuser 999888777` (admin-gated, owner-protected, and it
  touches `allowed_users` ONLY — trades and paper data are untouched, so it is reversible with
  `/adduser`). Verified: `'allowed_users': ['8602468968']`.
  ⚠️ **HOW TO VERIFY THIS, because two obvious checks are both wrong.**
  `owner_only=1` NARROWS the recipient list, so the "failed send" line cannot appear whether or
  not the id was removed — that check passes for the wrong reason. And a mode that writes no
  config (e.g. `watchdog` on a weekend) prints **no config dump at all**, so grepping for the
  id returns 0 because nothing was printed. **Use a mode that stamps `cron_last_*`** (e.g.
  `vix_check`) and assert the dump IS present before reading the list:

        gh workflow run daily_run.yml -f run_mode=vix_check -f owner_only=1
        # then grep the log for  'allowed_users': [...]   — and check the line EXISTS

  ✅ **RESOLVED, and it was correct behaviour.** Recipient counts read one HIGHER than
  `allowed_users` (3 vs 2, then 2 vs 1) because **`get_allowed_users()` always prepends
  `TELEGRAM_CHAT_ID`** if it is not already in the list:

        if owner and owner not in users: users.insert(0, owner)

  So the owner is a SEPARATE chat_id from the `8602468968` entry in the allowlist. Nothing to
  fix — but worth knowing before anyone reads "2 user(s)" against a one-entry list as a leak.
- **`telegram_api._skip_test_user()` short-circuits every send** (send_message / send_inline_keyboard / send_photo) to a test id. Required: a dead chat_id returns HTTP 400 "chat not found", which misses the 429/parse-entity branches and burns ~10s of retries **per send** across 37 per-user sites plus every fired alert — and would log "chat not found" forever, masking a REAL user who blocked the bot. `config_manager.is_test_user()` is the one definition (env+constant, no Gist read, safe on the hot path).
- **🔴 The state file MUST stay per-account** (`_state_file()` → `synthetic_state_{chat_id}.json`). Before the split there was ONE global `synthetic_state.json`; reusing it across accounts makes `manage` look up account A's tickers in account B's log, not find them, and **silently erase them from state — permanently orphaning real positions that then never sell at target or stop** (12 real + 20 paper were live when this was caught). The owner's legacy `synthetic_state.json` is **wound down, never added to**: `phase_manage` manages the test account AND the legacy owner state, so the switch can't orphan them. Guard: `TestTestAccountSeparation`.
- **`open` paper-buys EVERY pick** (`_MAX_PAPER=20`) + up to 4 real. Paper is free and each pick is one independent sample — that is what makes the evaluation reach a meaningful N.
- **Paper buys MUST pass `stop_loss`/`target_price`.** `paper_buy` accepts them but the bot wasn't passing them, so every paper position stored `target_price=None` → `manage`'s paper branch (`if tgt and px >= tgt`) could **never fire**. Paper positions accumulated forever, never exercised `paper_sell`, and drained the paper cash (38 stale positions before this was caught). Verified live: after the fix a paper AMBA sold at target.
- **Levels must bracket the ACTUAL fill, not the pick's entry** (`_levels_for(px, stop, target)`). A pick's stop/target are relative to the pick's entry; if the live price has since moved past one, inheriting it blindly creates a position **born already stopped-out** — the next manage run closes it instantly and books a fabricated loss. Seen live: a paper FICO filled at `$1,177.74` carrying the pick's `$1,290` stop. `_levels_for` keeps valid pick levels and otherwise falls back to ±5%/8% of the real fill. Guard: `TestLevelsBracketFill`. **Rule: any code that copies pick levels onto a position filled at a different price must re-validate `stop < fill < target`.**
- **`_save_state` MUST verify the HTTP response and retry.** It was fire-and-forget; GitHub rate-limits (409/403) rapid successive PATCHes to the same gist and a manage run does several writes (close_trade → paper_sell → state × 2 accounts), so a throttled save failed **silently**. Symptom caught live: AMBA was sold on both paths but stayed listed in `synthetic_state_*.json`. Sells self-heal next run (`if not pos: continue`), but on the **open** path a silent failure ORPHANS a live position — the exact bug class the `finally`-persist was added to prevent. Now retries 5× with backoff, returns bool, and the report says `⚠️/🚨 STATE SAVE FAILED`. Guard: `TestStateSaveIsVerified`. **Rule: any Gist write in `scripts/` must check the response — never fire-and-forget.**

### Synthetic trades are TAGGED, never deleted (Aug 3, 2026)
- **`trade["source"] == config_manager.SYNTHETIC_SOURCE`** marks a trade opened by the synthetic bot. `add_holding(..., source=...)` sets it; `close_trade` spreads `**trade` so it carries into the closed record automatically. **`manual` cannot be used for this** — `add_holding` sets `manual=True` for bot AND human (it's the "I Bought This" path).
- **`config_manager.human_trades(trades)` is the ONE filter**, applied at all 4 pooling functions: `performance_tracker.get_recent_stats` + `build_community_stats`, `performance_context.get_performance_stats` + `get_performance_context`. Filtering at the pool fixes every downstream consumer (morning perf bar, `/community`, `/stats`, mini-app Performance tab, and the LLM prompt) at once. **Rule: any new aggregate over closed trades must call `human_trades()`.**
- **Why it matters**: the bot's Jul run produced 22 closed trades at **13.6% win / −4.03% avg while SPY was +1.53%**. Those were (a) shown to users as the community track record and (b) injected into Claude's stock-picking prompt, whose "BOT TRACK RECORD" block emits directives like *"raise minimum threshold"* — so a robot's crude stop-outs were steering real picks. Tagging (not deleting) keeps the record honest and complete while stopping both harms.
- **Honesty floors on public stats**: `_MIN_COMMUNITY_TRADES = 10`, `_MIN_RECENT_TRADES = 5` → below them the function returns `None` and callers render their empty state. Added because after excluding bot trades the community panel briefly read **"100% win rate" off 3 winners** — far more misleading to a prospective user than showing nothing. **Rule: never render a win rate/return from a handful of trades.** Guard: `tests/test_synthetic_trade_exclusion.py`.
- **🔴 Storage gotcha found doing this**: writing user A then user B back-to-back **silently lost A's write**. `_update_user_keyed_file` re-reads and merges only its own uid, but GitHub's read-after-write lag served it a STALE copy, so it wrote that back over A. The per-file lock does not protect against the API lag. **Rule: after two rapid writes to different uids in the same file, VERIFY the first landed (re-read + retry) — don't assume the merge protected it.**

### 🔴 The prompt's performance feedback loop — sample gates raised (Aug 12)
- `performance_context.get_performance_context()` is injected into the STOCK-PICKING PROMPT, so anything it says steers what real users are shown. **Its directive gate was `>= 2`**: once five trades closed, the model would receive instructions — *"raise minimum threshold"*, *"prioritise high-conviction setups"* — derived from **two samples per conviction bucket**. That is the same closed loop cut in July (when the synthetic bot's 22 mechanical trades were steering real picks), reintroduced accidentally at a smaller sample size. Dormant today only because 0 human trades have closed in 30 days.
- Now `_MIN_DIRECTIVE_N = 30` (matches `evaluate_picks._MIN_N`) and `_MIN_CONTEXT_TRADES = 10` (matches `performance_tracker._MIN_COMMUNITY_TRADES`). **Rule: if 30 is the bar for calling something conclusive in a report the OWNER reads, it is the bar for telling the MODEL to change its behaviour.** Descriptive stats may still render below that; an INSTRUCTION may not.
- Guard: `tests/test_performance_context_gates.py` pins both constants to their siblings, asserts the `>= 2` literal cannot return, and checks BOTH directions — a dozen losing trades produce stats but no directive, while 30 does produce one (raising a gate must not silently kill the feature). Verified 3 tests fail against the old gate.

### Daily engine findings — `scripts/analyze_engine.py` → `analysis/ENGINE_FINDINGS.md` (Aug 23)
- **The synthetic bot's whole point is improving the recommendations, and nothing was synthesising its output.** This does: a daily job (22:00 UTC, after EOD) that writes a ranked, evidence-backed agenda and commits it, so a session opens with the agenda instead of re-deriving it. **Read `analysis/ENGINE_FINDINGS.md` at session start.**
- **🔴 The rule that makes it safe: engine changes are NEVER recommended from the bot's WIN RATE.** Its trades are mechanical fills; in July 22 of them were shown to users as the community record AND injected into the pick prompt, so a robot's stop-outs steered real picks. Anything needing n≥30 is **HELD** with the date it clears.
- **Tiers, rendered ACT → MEASURE → HOLD so an actionable item is never buried**: ACT = binary/integrity, one instance is enough; MEASURE = descriptive and legitimate at small n; HOLD = below the gate.
- **What it measures instead of win rate**: integrity violations, levels geometry (the bot fills mechanically at published levels, so this is the ONE direct read on stop/target sanity), reachability vs the published entry window, stop tightness vs the noise threshold, and the exit-reason mix.
- **First run found two ACT items**: 2 of 48 fills outside the promised entry window (a TRUST defect — no win rate shows it), and a 2.99% stop inside the 3% noise threshold.
- **🔴 The ledger is YEAR-SHARDED and lives on the Gist regardless of the storage backend.** Reading `pick_ledger.json` alone saw **0 rows instead of 172**. It goes through `evaluate_picks._load_ledger()` — never a fork, or the analysis silently scores a different set than the report.
- **✅ The exit-reason mix is no longer confounded (Aug 23).** `_levels_for` returns `(stop, target, source)` — `pick` | `stop` | `target` | `both` — recording WHICH leg was substituted. It threads through `add_holding` and `paper_buy` onto the position, and `paper_sell` carries it into history (a sold trade that drops it silently reverts the analysis to `unrecorded`). **Only the `pick` slice speaks to the ENGINE's published levels**; the rest is the ±5%/8% fallback, which is a different question — levels drifting from the live price by delivery time.
- **Positions opened before 2026-08-23 report as `unrecorded`, never folded into `pick`** — folding them would overstate what the engine's own levels have actually been measured on.

### Unwinnable picks are DROPPED before delivery (Aug 23)
- **A long pick whose `target <= entry` can only close at a loss**; one whose `stop >= entry` is born stopped-out. Two AMBA picks (entry 82.67 → target 78.54) reached the synthetic account on 2026-08-03 and `position_audit` caught them only AFTER delivery. **Verified: they still survived `_validate_and_clean_picks` on Aug 23** — it checked tickers and backfilled stops but never compared the levels.
- Now dropped there, loudly. **ABSENT levels are NOT a violation** (long-term picks carry no stop by design) and an **unparseable** level is not grounds to drop — only a level we can actually compare is. Guard: `TestUnwinnablePicksAreRejected`, 3 of 6 verified failing pre-fix.

### 🔴 A FLAT stop-tightness threshold was wrong in BOTH directions (Aug 23)
- `actionability.TIGHT_STOP_PCT = 3.0` flagged KMI at **2.99%**. But the engine's stop is **`1.5 × ATR%`** (`screener.suggested_stop_pct`) — already volatility-scaled — so 2.99% implies ATR ≈2% and is **correctly outside that ticker's noise**. **The proposed "add a floor" fix would have widened stops on exactly the low-volatility names where a tight stop is right.**
- It also **missed** a 3.0% stop on a 6%-ATR name, which IS inside the noise — false negatives as well as false positives.
- Now `TIGHT_STOP_ATR_MULT = 1.0` against the position's own `atr_pct`; **no ATR ⇒ reported as `not assessed`, never flagged** — unmeasurable is not a violation.
- **Method note: the finding named a fix, and the fix was wrong.** Checking the engine's definition before implementing is what caught it. A worklist item is a hypothesis, not an instruction.

### 🔴 Anything the WEB SERVICE writes must live in STORAGE, never a repo file (Aug 23)
- I first put `findings_state.json` in `analysis/` beside the generated report. **Render's filesystem is ephemeral**, so an approval made on `/admin` would vanish on the next deploy — and the daily GitHub Actions job, running on a different machine, would never see it either.
- The store is now `engine_findings_state.json` via `config_manager.get_finding_dispositions` / `set_finding_disposition`, the **same mechanism `audit_dispositions` already used**. The generated REPORT stays in the repo (it is regenerated output, committed by the job); the DECISIONS do not.
- **Rule: a repo file is fine for generated output. It is never a store for anything a user or the web service writes.**

### Approving findings belongs on `/admin`, not a Telegram button (Aug 23)
- **A one-tap approve on a phone notification is assent, not review** — it would feel like a control while being a rubber stamp, which is worse than no control because it stops you looking.
- The dashboard shows the proposed change, the files and the evidence, behind OAuth. **Telegram keeps the NOTIFICATION; the decision happens where it can be read.** The card states that approving clears implementation and **does not deploy**.
- **Approving something never PROPOSED returns 409** — otherwise "approved" attaches to a title rather than a concrete change.
- A `resolved_UNAPPROVED` violation is **reported with no button** — it must not be dismissible with a click.
- **Two bugs caught before shipping**: the route used `dt.date.today()` with `dt` NOT importable in webhook.py (would have `NameError`d on every approve — the same class as the two never-imported names found the day before), and the button markup hit the documented escaping trap where a single backslash is consumed by Python and emits a bare quote. **`scripts/check_js.py` caught the second — run it after ANY admin-page edit.**

### Approval workflow — `scripts/findings.py` (Aug 23)
- **I claimed an approval step that did not exist.** `findings_state.json` held a status and a note, but nothing recorded that the OWNER sanctioned anything, and a finding I implemented looked identical to one that resolved on its own.
- **`propose` → `awaiting_approval` → `approve` → `approved` → implement → `resolved`.** `propose` records the intended change AND the files; `approve` stamps a date + note. **Re-proposing after approval is refused, and a changed proposal clears stale consent** — a different plan must not inherit old permission.
- **🚨 THE INVARIANT that makes it more than an honour system: a finding whose condition DISAPPEARS while still `awaiting_approval` is marked `resolved_UNAPPROVED`**, surfaced under its own heading, and **never auto-cleared**. It never passed through `approved`, so it was implemented without consent.
- **Say plainly what this is: a RECORD and an AUDIT, not a lock.** Nothing can technically stop an agent editing a file. Making the violation DETECTABLE is what converts an unenforceable promise into a checkable one.
- `awaiting_approval` stays in the WORKLIST (it waits on the owner); `approved` leaves it (the decision is made). Guard: `tests/test_findings_approval.py`, 13 cases.

### Findings reach the owner two ways — pull at sign-in, push only for NEW ACT (Aug 23)
- **PULL (primary):** the session-start ritual — read `analysis/ENGINE_FINDINGS.md` BEFORE answering the first request, present open findings with evidence + fix + file, then ask which to implement. **Check the regenerated timestamp: >36h means the daily job did not run**, so say the agenda may be stale rather than presenting it as current.
- **PUSH (narrow):** `analyze_engine.py --notify` DMs on **NEW ACT findings only** — never a digest, never MEASURE/HOLD, never a re-send, and **no "all clear" when there is nothing**. Exactly-once via `notified_on` in the state file, not "first seen today", so a second run the same day cannot re-send. A failed send does NOT mark it notified, or the alert would vanish.
- **`--notify` is opt-in and only CI passes it** — running the script by hand cannot DM the owner.
- Guard: `TestNewActNotification` — 10 cases covering every way it could become spam.

### Findings are a WORKLIST, not a report — `analysis/findings_state.json` (Aug 23)
- The daily analysis detected well but could not be WORKED: regenerated from scratch, so a finding already ruled on returned identical forever. **That is the cry-wolf failure** — it trains you to skim the one file memory says to read first.
- **FINDINGS vs METRICS.** Only addressable items get an id and a disposition; a standing measurement (reward:risk, exit mix, maturity) is a metric and is never "complete". Mixing them makes "address every finding" impossible.
- **Every finding names the FILE to change** (`formatters.entry_window_pct`, `screener.suggested_stop_pct`, `ai_analyzer._validate_and_clean_picks`). "Consider reviewing" cannot be actioned at sign-in.
- **🔁 A finding marked `fixed` that is STILL PRESENT is REOPENED** — `position_audit`'s rule, because otherwise "fixed" silently means "hidden" while the defect is live. A finding whose condition DISAPPEARS auto-resolves; that is the intended path and needs no bookkeeping.
- **Decided (`acknowledged`/`wont_fix`) leaves the WORKLIST but stays visible** in its own section — neither nagged about nor forgotten.
- **🔴 Integrity ids come from `position_audit`'s own `_fid`, never a second scheme.** Mine collided: two distinct broken AMBA positions shared one id, so resolving one would have silently resolved the other — the exact bug that file already fixed. Same rule as inheriting `evaluate_picks._load_ledger`.

### Pick evaluation — "are the recommendations beneficial?" (`scripts/evaluate_picks.py`)
- **Separate from the pick engine on purpose. It tunes nothing and is never injected into the LLM prompt** — measuring the engine must not contaminate it (that's the loop `performance_context` already feeds; this is not that).
- Daily it appends every pick to `pick_ledger.json` (deduped by date+ticker) — **signal quality is judged on every pick, traded or not**, so the sample isn't biased by execution. After `_HORIZON_DAYS` (30) it replays daily bars: first touch of target = win, stop = loss (stop checked FIRST, the conservative assumption so the engine is never flattered), else mark-to-market — and scores **alpha vs SPY over the same window**.
- **Honesty gate (do not weaken):** below `_MIN_N` (30) matured picks the report says **NOT CONCLUSIVE — do not tune the engine on this**, and always prints a 95% Wilson CI (n=7 → 36–92%, i.e. useless; n=100 → 45–64%). Unmatured picks are never scored (that would bias toward fast winners). Guard: `tests/test_evaluate_picks.py`.
- **Cadence: RECORD daily (silent `--quiet`), REPORT weekly (Sat)** — `.github/workflows/evaluate_picks.yml`. Daily verdicts would invite reacting to noise. **Rule: tune the pick logic only on evidence that clears the honesty gate, and log every change so before/after is attributable.**

### Pick provenance — record WHY each pick was picked (Aug 5, instrumentation only)
- **The problem it solves**: Claude's response returns only ticker/entry/target/stop/conviction — every screener feature that justified the candidate is DROPPED. So the evaluator could say *"picks won X%"* and nothing else: not whether conviction correlates with outcome, not whether the hand-set score weights mean anything, not which strategy works. **And it cannot be backfilled** — `screener_cache.json` has a 1-day TTL and stores survivors only.
- **🔴 The join MUST include ETF and commodity candidates.** It originally passed `stock_candidates + crypto_candidates` only, so ETF/commodity picks carried NO provenance and were silently absent from every `setup_type` and score-band slice — a whole asset class missing from the evidence base. Found live: on 2026-08-10, XLB was the only pick without a `screen` blob. Also note the ETF and commodity screeners name volume `vol_ratio`, not `volume_ratio` — `_SCREEN_ALIASES` maps it, and without that the signal is dropped even once the candidate is in the join. Commodities have no `score` at all, which is fine; never invent one. Guard: `TestEtfAndCommodityProvenance`.
- **`ai_analyzer._attach_screen_provenance(picks, candidates)`** re-joins the features onto each pick as `_screen` at the one point where both the candidate and the final pick are in scope (right after `_backfill_allocations`, before `return picks`). Wrapped in try/except — instrumentation must never break the morning run. `scripts/evaluate_picks.record_today` copies it to the ledger row as `screen`.
- **🔴 Rule: `_screen` is measurement, NEVER input. It is never sent back to the model and must never influence selection** — the evaluator exists to grade the engine, and feeding it back is the contamination `evaluate_picks` was explicitly built to avoid. Guard: `test_attach_is_measurement_only_and_changes_no_pick` asserts attaching may ONLY add the `_screen` key.
- **`_setup_type()` — the finding that motivated this.** Measured on live cache data: RSI-in-band (+25) and `breakout_today` (+15) are scored as if additive but **never co-occur** (COR 67.8/breakout, VAC 78.2/breakout, PRAX 67.7/breakout vs MTSI 53.8/no, SMTC 52.4/no — perfectly anti-correlated). They are two different strategies — buy-the-pullback vs buy-the-breakout — collapsed onto one scale. `setup_type` tags each pick so the evaluator scores the regimes separately.
- **The score also saturates**: 4 of 5 survivors tied at 95, and the rubric's components sum to ~175 despite the "out of 100" docstring. At the top the score stops discriminating, so the LLM is choosing among ties. `_score_band()` slices by score so this is measurable rather than assumed. **Do not re-weight the rubric until the Sep 8 evidence exists** — that is tuning on zero data, which is what `_MIN_N` exists to prevent.
- **Every slice carries its own n + `(low n)` tag below `_MIN_N`**, and the report states how many matured picks predate the instrumentation, so a partial slice can't read as covering everything.
- **⚠️ Ledger growth**: `screen` adds ~250 bytes/pick → **~700 KB/year** at 8 picks/day, against the Gist's ~1 MB truncation wall. Values are rounded and `market_cap` stored as `mcap_b` to halve it. The canary `check_storage_headroom()` tripwire at 700 KB will fire on `pick_ledger.json` within ~1 year — **that is expected, not a bug**; it is the signal to move the ledger to the row store (which the ~50-user migration would do anyway).

### Score saturation — fixed with a BOUNDED tie-break, not by re-weighting (Aug 9)
- **Measured cause, not assumed**: every component is all-or-nothing and every weight a multiple of 5, so across 400 candidates the ST score took only **19 distinct values**, and the top 20 held just **6 — 14 of 20 were ties**. It was never a cap (the ST score has none; components sum to 195). Ties were then resolved by **whatever order the list happened to be in**, and that arbitrary order decided which names reached Claude and so the user. It also creates cliffs: RSI 54.9 scores 25, RSI 55.1 scores 0.
- **`screener._tiebreak(metrics, strat)` returns [0, 5)** and is added to the base score. Among equally-qualified candidates it prefers stronger signals (deeper into the RSI band, heavier volume, better RS vs SPY) using metrics already computed. Result: **19 → 361 distinct scores, top-20 ties 14 → 0.**
- **🔴 Normalisers must be ASYMPTOTIC, never clamped — learned on the first live run.** v1 used `min(vr/3, 1)`, which saturates at any `vr >= 3`: TWLO (4.03), CART (5.08) and DOCS (9.94) all pinned to 1.0 → identical `4.9` tie-breaks → **TWLO and CART were still tied at 99.9**, i.e. the original defect one level down. It only showed on real data because synthetic frames rarely produced high volume ratios. Now `vr/(vr+3)` and `0.5*(1+tanh(rs/20))` — monotonic, never reaching 1. **Note volume ratio is frequently the ONLY input** (`rs_vs_spy` is None on every live candidate and RSI is usually outside the band), so a ceiling there disables the whole mechanism.
- Precision matters: the tie-break and the total both round to **6 dp**. At 4 dp extreme values rounded back up to exactly 4.9 and re-collided.
- **🔴 THE SAFETY ARGUMENT — this is deliberately NOT tuning.** No weight and no threshold changed. The bonus is bounded BELOW 5, and the smallest gap between two different base scores IS 5, so it is *mathematically incapable* of reordering candidates whose base scores differ. Verified over 160,000 ordered pairs: **0 violations**. It also cannot push a candidate across `ai_analyzer`'s `score >= 50` enrichment gate. Both invariants are tested — **if the tie-break is ever widened to ≥5 those guarantees are void.**
- `metrics["base_score"]` keeps the raw rubric total; **the golden tests pin BASE, not the total**, so "the default rubric is unchanged" is still enforced exactly.
- **`import math` was MISSING at module level and nothing caught it** — `py_compile` passed, `import screener` passed, and every test passed, because the `tanh` branch only runs when `rs_vs_spy` is populated, which it never currently is. It would have raised the first time that metric started working. Guard: `test_math_is_importable_where_the_tiebreak_runs`.
- Fixed en route: a NaN in `rs_vs_spy` passed `isinstance(x, float)` and made the whole SCORE NaN, silently corrupting the ranking — same class as `_is_pos`/`plausible_price`. `_fin()` now rejects NaN/inf/bool.
- Also removed the false **`/100`** denominator from the near-miss line in the morning message; the score has never been out of 100.
- **`_RateLimiter.acquire()` now RETURNS its grant time.** The old test timed itself after acquiring, which under full-suite load measured thread scheduling rather than the limiter and failed spuriously — and a flaky failure here **triggers self-heal, which auto-merges and deploys**. Timing tests in this repo must measure the event, not the observation.

### 🔴 The entry-window promise has ONE definition: `formatters.entry_window_pct()` (Aug 8)
- The morning message says **"Enter within 2% — skip if above $X"**. That number lived in THREE places — `formatters._entry_window` (2%/3%), a hardcoded `gap_pct >= 3.0` in `agent._build_premarket_gap_warnings`, and again in `actionability`. They drifted, and the drift reached users: a SHORT-TERM pick promises 2%, but the gap check only warned above 3%, so a pick could **breach its own published rule in silence**. Measured on live fills — **ANET +2.43% and NWSA +2.15% produced no warning at all**, while the message told users to skip anything above 2%.
- Fix: `formatters.entry_window_pct(is_long_term, is_crypto)` is the ONE source (2.0 / 3.0 percent). `_entry_window` renders from it, the gap check tags each pick with `_window_pct` and warns on `gap_pct > window`, and `actionability` derives its table from it. **Rule: never re-hardcode 2 or 3 for an entry window — import it.**
- Guard: `TestEntryWindowIsOneDefinition`, including a test that the RENDERED line matches the constant (the number a user reads must be the number the code enforces) and one asserting the flat `>= 3.0` cannot come back.
- Root cause worth remembering: the morning run builds from the **midnight screener cache**, so `entry_price` is anchored to a price ~8 hours before the message is sent and ~10 before the market opens. Overnight gaps are therefore normal — the fix is to WARN correctly, not to widen the window.

### Actionability — is a pick TRADEABLE, separate from whether it is RIGHT (Aug 8)
- **`actionability.py` + the admin card** answer a question the evaluator cannot: *could a user have acted at the price we published?* Win rate needs ~1,500 observations; these are DESCRIPTIVE, so a few dozen fills already inform. They also separate two failures a win rate conflates: a pick that was **wrong** vs one **stopped out by ordinary noise** — opposite fixes.
- **🔴 First real finding: 3 of 20 picks (15%) filled OUTSIDE the entry window the morning message promises.** COHR published $328.25 → filled $346.15 (**+5.45%** against a 3% long-term promise); ANET +2.43% and NWSA +2.15% against a 2% window. The message says *"skip if above $X"*, so a user who obeyed the instruction would have skipped picks our own bot bought. **That is a trust bug, not a performance one**, and no win rate would ever show it.
- **One observation per PICK, not per fill.** The bot holds the same ticker as both a real and a paper position and both join to one pick; counting both weighted whichever picks it happened to buy twice (31 → 20 observations once deduped). Reachability is a property of the pick.
- Filling BELOW the window is never a breach — a cheaper fill is a better one, only `slippage > window` counts.
- Inverted stops are skipped here rather than counted as 0% — those are an INTEGRITY problem (`position_audit`), and folding them in would drag the median toward nonsense.
- **Exit reason gap — FIXED (Aug 8).** `close_trade` hardcoded `outcome="manual"` for EVERY caller, so the synthetic bot's target/stop sells were indistinguishable from a human clicking sell, and stop-vs-target was unmeasurable. Now `close_trade(..., outcome=...)` validated against `VALID_OUTCOMES = ("manual","target","stop","expired")` — an unknown value falls back to `manual` so free text can never poison an aggregate that groups by it. The bot passes `"target"`/`"stop"`; the Mini App sell flow keeps the default because it genuinely IS a human decision. **Rule: `manual` means a HUMAN chose to sell — never use it as a catch-all, or the reason becomes unmeasurable again.** Guard: `TestExitReasonIsRecorded`, including one test that the bot actually PASSES a reason (the capability existing while the caller ignores it was the original bug).
- Every figure carries its `n`, and a `sample_warning` appears below 30 matched fills.
- **🔴 A closed position must STAY in the denominator.** COHR was the worst breach on record (+5.45% vs a 3% promise); the moment the bot sold it the observation vanished and the headline "improved" 15% → 8.7% with nothing having got better. Two causes: `paper_sell` wrote a history record with `closed_date` only — **dropping `bought_date`, so a sold paper trade had no ledger join key at all** — and `_build_actionability` never passed `paper["history"]` in. Real closes were always fine (they keep `opened_date` + `entry_price`). Fixed at both ends; paper history also carries `stop_loss`/`target_price` now. **Rule: a metric about a PROMISE must not get quieter as trades close — that fails in the flattering direction.**
- **`closed_date` is NEVER a fallback join key.** Joining a sale date to a pick date silently matches the wrong pick whenever a ticker is picked more than once. Rows with no open date are counted as `undated` and reported in the card — an unjoinable breach must be visible, not dropped. The 4 pre-fix history rows (COHR among them) are unrecoverable and show as `undated`.
- `stop_distances` dedupes on `(ticker, open date, entry, stop)` — once history feeds in, a closed paper trade and its former open record are the same position (live n went 40 → 31).

### Position integrity audit + admin worklist (Aug 8) — turning bot data into fixes
- **`position_audit.py`** checks arithmetic that must hold for ANY long position regardless of strategy: `target <= entry` (cannot win), `stop >= entry` (born stopped-out), `target <= stop` (inverted), missing/NaN entry (every %-based alert and P&L is dead), non-positive shares. Found by hand on live data first: **two AMBA positions with target BELOW entry**, and it independently re-found the documented FICO case (fill $1,177.74 carrying the pick's $1,290 stop).
- **This is the pattern for using synthetic-bot data.** Its value has been entirely as a BUG DETECTOR — three defects so far (paper `target_price=None` so positions could never sell, paper cash drained to $271, inverted levels), none of which a win rate or a mocked test could ever surface, because each only appears when a real position is built by the real path against live prices. **Do NOT compute performance statistics from bot trades** (n=5 closed) and never feed them to the prompt.
- **🔴 A finding's id must include the LEVELS, not just (check, account, ticker, date).** The bot scales into the same ticker twice in a day routinely (it did exactly that with AMBA on 2026-08-03), and the first version collided — two distinct broken positions became one row, so resolving one silently resolved the other. If a level is later corrected the id changes, which is correct: that is a different finding and the old disposition must not carry over.
- **🔴 Findings are DERIVED fresh every load; only the owner's DISPOSITION persists** (`audit_dispositions.json`). Persisting findings would rot into a stale worklist that nobody reads. A **LIVE** finding marked resolved that is still present next load returns as **REOPENED** — otherwise "resolved" silently means "hidden" while the defect is still in production. Historical findings (closed trades) cannot be fixed retroactively, so acknowledging them is final.
- **Canary `positions.integrity` fails on LIVE findings only.** Historical ones are counted in the note but never fail — failing daily on immutable history trains the owner to ignore the check.
- Admin dashboard has a **Position audit** card with resolved/ignore/reopen buttons (`POST /admin/audit/<id>`). `_build_audit_findings()` is per-account try/except so one unreadable account can't hide the rest, and never raises so the dashboard always renders.
- **⚠️ Admin-dashboard JS lives inside a Python `"""…"""` string: escape quotes as `\\'`, not `\'`.** A single backslash is consumed by Python and emits a bare quote, silently breaking the whole `<script>`. `scripts/check_js.py` catches it — run it after ANY admin-page edit.

### Social sentiment (StockTwits + Reddit) REMOVED — Aug 12 2026
- **Deleted `sentiment_analyzer.py` and its one consumer** (`ai_analyzer` enrichment + 2 prompt lines). Both feeds were dead — StockTwits' parser crashed on `"sentiment": null` (23/30 live messages carry it; `dict.get(k, {})` returns the default only when the key is ABSENT, not when the value is null) and Reddit has 403'd since it closed the unauthenticated JSON API. Nothing scored on them; the prompt explicitly ranked the signal **"weight LEAST"**, and the mini-app never displayed it. Cost of keeping: two failing HTTP calls per candidate per cache miss during the morning run, for zero signal.
- **Professional analysts do not use retail social sentiment** — WSB mention counts are among the most heavily arbitraged retail signals there are. Repairing them would have restored an input the engine was already told to ignore.
- **Insider signal shares the same 5-day `signal_cache` and is UNTOUCHED** — it is alive (openinsider HTTP 200). The cache still carries a `sentiment` key on older entries; it is simply never read.
- **🔴 Congressional was deliberately NOT cut in the same sweep.** It is **dormant, not broken**: `congress_score` is always 0 so the `+8/+4` LT bonus never fires, but the fetcher works and sends `Authorization: Bearer $QUIVER_API_KEY` — one env var away from live, at zero runtime cost. **Deleting it would mean rebuilding an integration to restore a paid feature.** Dormant ≠ rot.

### Congressional signal is DORMANT — no free source exists (verified Aug 8 2026)
- **Do not "fix" this by hunting for another endpoint — all of them were checked:**
  * **House Stock Watcher** — domain no longer resolves; its public S3 buckets (`house-stock-watcher-data`, `senate-stock-watcher-data`) return **403**. Project shut down. REMOVED from the code.
  * **Finnhub `/stock/congressional-trading`** — **403**, premium tier only (our key is otherwise valid and at 100% coverage for profile/metrics).
  * **Official House Clerk** (`disclosures-clerk.house.gov`) — **alive (200)**, but the annual ZIP holds only filing METADATA (member, filing type, date, DocID). Ticker-level trades live in thousands of individual PDFs, and disclosure lags up to **45 days by law**, so even parsing them yields a stale signal.
  * **Quiver Quantitative** — works, but **paid**. This is the only realistic route.
- **The code was calling Quiver with NO credentials (guaranteed 401) and then the dead domain (DNS failure + retries) on EVERY screener run** — two futile round-trips whose only effect was a log line nobody read. Now: no `QUIVER_API_KEY` → returns `[]` in 0.00s with one clear log line. **Set `QUIVER_API_KEY` and it lights up again with no other change** (sends `Authorization: Bearer …`, which the old code never did).
- **Impact if restored**: `congress_score ≥ 6` → +8 to the LT score, `≥ 3` → +4 (out of 100). A modest bonus, LT only.
- **🔴 Dormant ≠ broken in the data-quality report.** `dq_set("congressional", n, 0)` when unconfigured, and the canary renders `total == 0` as **`n/a (not configured)`** rather than `0%` — reporting a dormant feed as 0% coverage sends the owner chasing a breakage that does not exist. Guards: `TestCongressionalDormant`, and the canary case asserting `0.0%` never appears for it.

### Data completeness — every monitor checked LIVENESS, none checked COMPLETENESS (Aug 8)
- The Finnhub bug ran on every production run for weeks with canary, full sweep, synthetic bot and evaluator **all green**, because they all verify things RESPOND, never that the data behind them is COMPLETE. A degraded input silently corrupts every number downstream and nothing was watching.
- **🔴 The SCREENER records coverage; the canary does NOT probe.** This distinction is the whole point: the failure was a RATE limit, so a canary probing a single ticker would have succeeded and reported green. Only the run itself knows what it actually got. `screener.dq_record/dq_set/dq_snapshot` (threadsafe — enrichment is parallel) → `_publish_data_quality()` writes `data_quality.json` at the end of `run_screener`, wrapped in try/except so telemetry can never break a run that otherwise worked.
- **`canary.check_data_completeness()`** FAILS only on **fundamentals** (`finnhub_*` coverage < 80%) because they carry ~90% of the long-term score — missing them makes LT picks close to arbitrary, i.e. users are affected. **Optional feeds (congressional, sentiment) are printed in the note but never page** — a flaky third party is not a reason to cry wolf (the crypto-check lesson). Congressional is at **0%** live right now and will show in the note daily.
- No report yet, or an unreachable gist → prints **`NOT VERIFIED`** and passes; a green line must never mean "the check could not run".
- **Rule: when adding a new external data source to the engine, add a `dq_record` for it.** An input nobody counts is an input that can silently vanish. Guards: `TestDataQualityAccounting` (screener) and the `data.completeness` cases in `TestCanaryHelpers`, incl. a replay of the exact 35%-coverage failure.

### 🔴 Finnhub rate limiting — a semaphore is NOT a rate limit (fixed Aug 8)
- **The live daily prescreener was making 96-98 Finnhub 429s on EVERY run**, leaving **51 of 79 candidates (65%) with no fundamentals at all**. Long-term scoring is ~90% fundamentals (P/E 30, revenue growth 25, net margin 20, debt/equity 15), so LT picks for real users were being chosen largely on *which tickers happened to slip through the limit* — close to arbitrary. This ran unnoticed for as long as the logs go back; it was found only because A/B arms doubled the load and made it obvious.
- **Root cause: `threading.Semaphore(4)` with the comment "stays under 60/min".** A semaphore bounds CONCURRENCY, not RATE — four workers issuing ~100ms requests is ~2,400 calls/min. Demonstrated in a test: the semaphore permits >180,000 calls/min.
- **Fix: `screener._RateLimiter`** — a real token bucket over a rolling window that BLOCKS until a slot frees, applied via `@_finnhub_ratelimited` **beneath `@_memoised`** on all five fetches, so a memo hit costs no budget and no call site can forget it. Cap `_FINNHUB_MAX_PER_MIN = 50` (free tier is 60).
- **Rule: a concurrency bound is not a rate bound.** If an API documents calls-per-minute, the guard must be time-windowed. Guards: `TestFinnhubRateLimit` pins the misconception, the per-window cap, that it does NOT throttle under the cap, and the decorator ORDER.
- Cost: ~278 calls at 50/min ≈ 5.6 min of throttling; prescreener goes ~3 min → ~9 min against a 30 min timeout. If that ever gets tight, the real lever is caching fundamentals across days (they change quarterly), not raising the cap.

### Strategy parameters — the foundation for A/B arms (Aug 8, step 1 of N)
- **`screener.Strategy`** (frozen dataclass) holds every short-term scoring weight/threshold that used to be a hardcoded literal; **`DEFAULT_STRATEGY` IS the live engine** and `run_screener(..., strategy=DEFAULT_STRATEGY)`. All three production callers (agent ×2, run_prescreener) pass no strategy, so real users are served by the default — verify that stays true.
- **🔴 The load-bearing guard is `TestStrategyDefaultsAreUnchanged`**, which pins 12 golden scores captured from the code BEFORE any literal was extracted, plus a field-by-field assertion. Turning weights into config is only safe if the default reproduces the engine exactly; verified a one-point change to `w_rsi` fails 2 tests. **Never "tidy" a default value — that silently changes what real users are recommended.**
- **`STRATEGIES` registry**: `default` / `breakout` (momentum only — `w_rsi=0, w_bb_bounce=0`) / `pullback` (mean-reversion only — `w_breakout=0, w_near_high=0`). Arms are deliberately FAR APART: only picks where arms DISAGREE carry information, so near-identical variants need more data than we will ever have. Guard `test_arms_actually_disagree` requires ≥8/12 differing scores.
- **Why arms at all**: comparing "v1 in July vs v2 in August" measures July vs August. Arms run on the SAME days, removing the regime confound. They do NOT shrink the sample requirement — ~1,533 picks/arm to separate 55% from 60%, ~164/arm for 55% vs 70%. Arms only pay off for LARGE differences, which is why the chosen split is the one with measured evidence (breakout and pullback signals never co-occur, 5/5 on live data).
- **Prompt parameterisation (Aug 8)**: `Strategy.prompt_directive` is injected into the pick prompt so an arm changes Claude's SELECTION, not just screener ranking — without it the arms differ far less than their names suggest. **It MUST stay `""` for default**; a golden SHA pins the production prompt byte-identical (`None` and `DEFAULT_STRATEGY` both reproduce it exactly).
- **`scripts/run_arms.py` + `.github/workflows/ab_arms.yml`** (Aug 8): screen → analyse → paper-buy every pick into the arm's own account → ledger tagged `arm`.
  - **PAPER ONLY, own account, never writes picks.json.** Tests scan the source (via AST call sites, not prose) to keep it that way: no `add_holding`/`close_trade`/`save_picks`.
  - **🔴 The "is this a real account?" guard must NOT use `is_test_user()` — that is CIRCULAR.** `get_test_users()` is DERIVED from `ARM_CHAT_IDS`, so anything listed there is a test user by definition and the check can never fire. The independent fact is the ALLOWLIST (a real user is one who receives messages); the runner refuses via `SystemExit` *before* doing any work. Guard: `test_refuses_to_run_an_arm_aimed_at_a_real_account` asserts the screener never ran.
  - **Ledger key is `(date, ticker, arm)`** — without the arm, the same ticker picked by two arms dedupes to one row and the comparison silently measures nothing. Guard: `TestLedgerIsArmAware`.
  - Arms run SEQUENTIALLY: three concurrent 600-ticker screens invite rate limiting, and an arm on degraded data measures the API, not the strategy. `_ensure_cash` tops up so a broke arm doesn't quietly stop buying (that already happened to the synthetic bot at $271/33 positions).
  - **Workflow is `workflow_dispatch` ONLY — no cron, deliberately.** Until the Sep 9 report says whether breakout and pullback actually differ, a daily run spends API budget measuring a difference we have no evidence exists. **Add a schedule only after that report justifies it.**
- **`_long_term_score` is parameterised too (Aug 8)** — golden-pinned at `[65, 50, 40, 35, 35, 40, 65, 50]`. The Aug 8 dry run measured arms sharing **4/5 long-term picks** while short-term overlap was **0/5**: half of every arm was a duplicate, so half the experiment measured nothing. **The LT golden must pin the 200MA leg** (`_alpaca_single_bars` stubbed) — that leg fetches bars, and on a machine behind a TLS proxy the fetch fails and silently scores 0, so an unpinned golden disagrees between laptop and CI.
- **🔴 `screener._memoised` / `clear_fetch_memo()` — arms are only affordable because the Finnhub fetches are memoised per run.** The Aug 8 dry run produced **196 Finnhub 429s** with just two arms: each arm re-fetched the same fundamentals. An arm running on degraded fundamentals measures the API, not the strategy — silently corrupting the comparison the arms exist to make. The memo returns a **deep copy**, because screener code flattens metrics up into candidates and handing out the cached object would poison every later read of that ticker. Guard: `TestFetchMemo`, incl. a check that all five fetches are still wrapped.
- **STILL TO DO**: the evaluator records `arm` but does not yet SEGMENT the report by it. **Do NOT claim A/B results until the report segments arms.**

### Control group — the runners-up we did NOT pick (Aug 5)
- **Why**: a bare "60% win rate" is unreadable — it might just be the market that month. The screener already emits `near_misses` (top 3 ST + 3 LT that ranked but lost the final cut), so `record_today` ledgers them as `control: True` rows. That answers what the headline cannot: **did the final selection step — dedup + Claude's choice — beat the alternatives it passed over?**
- **Capture widened 3 → 5 per timeframe (Aug 12): `screener.NEAR_MISS_CAPTURE_N`.** Controls ARE the answer to "did the final selection beat the alternatives it passed over" — the one question the Sep report can settle about Claude's judgment.
  - **Why 5, not 20**: the variance of the picked-vs-control DIFFERENCE is dominated by the smaller sample, and picks run ~5/day, so past ~2× the pick rate extra rows buy almost nothing. They are not free — ~250 B each in a year-sharded ledger with a ~1 MB wall, so 20/day would pull the canary's 700 KB tripwire forward by months for no statistical gain.
  - **🔴 CAPTURE ≠ DISPLAY.** `formatters.NEAR_MISS_SHOW_N` stays **3**; the daily message is already ~80% of Telegram's 4096 limit, so capturing more evidence must never make the message longer. Guard: `TestNearMissCaptureWidened` asserts `CAPTURE > SHOW`, that the screener uses the constant rather than a `[:3]` literal, and renders 5 to confirm only 3 reach the message. **Do not "helpfully" sync these two numbers.**
- **🔴 Controls must NEVER enter the headline, the slices, or any user-facing number.** `build_report` splits them off before anything is aggregated. Mixing them would dilute the engine's record with trades it never recommended. Guard: `test_controls_never_enter_the_headline_or_the_slices` injects −99% controls and asserts they can't reach the headline.
- **Compared on `mtm_pct` (mark-to-market at the horizon), never `ret_pct`.** A pick can exit early at its target; a control has no levels at all, so comparing `ret_pct` would flatter whichever had levels. `score_pick` now emits `mtm_pct` + `mtm_alpha_pct` for every row — the one basis that means the same thing for both.
- **Scope limit to state whenever quoting it**: this grades the SELECTION step only. It says nothing about whether the 600-ticker screen surfaced the right pool. The report prints that caveat itself.
- Below `_MIN_N` on either side the edge prints as "NOT a finding yet"; a negative edge is stated plainly ("selection is not adding value") — never softened.

### 🔴 pick_ledger is YEAR-SHARDED — a Gist file is unreadable past ~1 MB (Aug 5)
- Picks (~700 KB/yr) + controls (~370 KB/yr) cross the ~1 MB truncation wall **inside one year**. Past it GitHub returns `truncated:true` and partial content, which on the evaluator's swallowing read path looks like an EMPTY ledger — it would re-record every pick ever made.
- **Fix**: `_load_ledger()` merges every `pick_ledger*.json` shard for reads; writes touch only `pick_ledger_{YYYY}.json`. The legacy `pick_ledger.json` is **read-only history and is never rewritten**, so it cannot be clobbered. `record_today(shard, known=...)` dedupes against keys in the OTHER shards, so a year rollover can't re-record a pick.
- **`_save_ledger` VERIFIES the write and retries** (5× backoff, returns bool). It was fire-and-forget, which is worse here than anywhere else in the project: `record_today` only ever reads TODAY's `picks.json`, so a throttled PATCH loses that day's picks **permanently — no later run can backfill them**, and a lost day correlates with the busy morning window, quietly biasing the sample the launch decision rests on. On failure it DMs the owner and **exits non-zero** so the workflow goes red and self-heal sees it. Guard: `TestLedgerSaveIsVerified`.
- `_content(meta)` refetches via `raw_url` when truncated — the same guard as `storage._gist_content`, needed because this script talks to the Gist API directly instead of going through storage.py. **Rule: any NEW script that reads a gist file directly must use the truncation guard, not `meta["content"]`.**

### Bug: near-miss reasons were identical boilerplate (fixed Aug 5)
- `screener._add_near_miss_reason` read the NESTED `st_metrics`/`lt_metrics` key, but candidates reaching it are FLATTENED (`_flatten_short`/`_flatten_long` spread those metrics to the top level). So `m` was always `{}` and every near-miss in the morning message rendered the same text — *"no MACD crossover · below EMA20"* — regardless of why it actually missed, including for candidates that DID have a crossover. Now falls back to the flat candidate. Guard: `TestNearMissReason` asserts two opposite candidates get different reasons.
- **`screener.setup_type(m)` is the ONE definition** of breakout-vs-pullback (rubric's owner); ai_analyzer and evaluate_picks both import it. Don't re-fork it.

### Full sweep — exhaustive surface exerciser (`scripts/full_sweep.py`, 3-day hardening window)
- Third leg alongside canary (verifies MATH/delivery) and synthetic-user (real lifecycle): this one verifies the **whole user SURFACE responds without 500/crash**. In ONE run it drives every GET `/api/miniapp/*`, every informational **bot command** (via `handle_incoming_command`), the inline-button **callback dispatcher** (via `handle_callback_query`, prompt-only callbacks), and the **LLM** endpoint (`/define`, every run per owner's choice). Scheduled by `.github/workflows/full_sweep.yml` ~3×/day (13:00/17:00/20:30 UTC).
- **READ-ONLY by design — do NOT re-add a mutation sweep.** The first version exercised every MUTATING POST too, inside snapshot→restore. That did ~20 rapid gist PATCHes → tripped GitHub's **secondary rate-limit (403)**, and when the *restore* PATCH was the blocked one it **lost the admin's data** (clear_alerts wiped all alerts, paper_reset wiped paper — recovered from gist revision history, but only just). Lesson: never batch many gist writes against one gist in seconds, and never make data-safety depend on a final restore that shares that rate limit. Mutation round-trips belong in the **canary** (curated few writes + retrying restore), NOT here.
- **Mini-app auth in the in-process Flask test client**: set `MINIAPP_AUTH_DISABLED=1` BEFORE importing webhook, then authenticate each request with a `chat_id` param (prod is unaffected — separate process). This is the pattern for any test-client mini-app call.
- **Telegram muter**: `_mute_telegram()` monkeypatches `requests.post/get/Session.request` to stub only the SEND methods on `api.telegram.org` (sendMessage/sendPhoto/…) so driving dozens of commands never DMs the admin; **read-only `getMe` passes through** (needed for bot-username resolution → mini-app deep-link buttons, else share_link + /positions/etc. falsely 500). Gist/github.com + price APIs pass through. NOTE: `broadcast_all` uses aiohttp (not requests) so it would bypass — the sweep deliberately never triggers broadcast paths.
- **Reporting**: loud DM on ANY failure (forward-to-Claude); on green stays silent except one end-of-day summary (`utcnow().hour >= 20`) → ~1 green DM/day. **Runs daily with NO end date** (owner asked to keep it running until they say stop — Jul 3; the earlier 2026-07-06 `_SWEEP_END` self-retirement was removed). To stop it: disable/delete `full_sweep.yml`. Its FIRST real run (Jul 3) caught 8 production bugs (the shadow-import class below).

### Who watches the watcher — `canary.check_selfheal_health()` (Aug 8)
- **self_heal.yml is the safety net for every other monitor, and NOTHING watched it.** On Aug 6 a self-heal run died at "Set up job" with `Failed to resolve action download info: Service Unavailable` — GitHub's own action registry, before a line of our code ran — and nobody noticed. A broken net is worse than no net, because you stop looking.
- Lives in the **canary**, not a new weekly workflow: one API call, an existing DM channel, and it is itself covered by self-heal. A separate weekly job would be one more thing that can rot unobserved — the exact failure being fixed.
- **It reports to the OWNER, not to self-heal.** Asking a broken self-healer to heal itself is not a plan.
- **Fails only when the net is DOWN NOW**: the latest concluded run failed, OR ≥3 failures in 7d (chronic). A single resolved transient prints `(N failed earlier in 7d, since recovered)` and stays green — going red for a week over a GitHub blip is how a canary trains you to ignore it. Same lesson as the crypto checks: **fail when USERS/the system are affected, not when a third party hiccupped.**
- `skipped` is the NORMAL self-heal outcome (the monitor it watched passed) and is never counted as a fault; in-progress runs (null conclusion) are ignored.
- If the API can't be reached it prints **`NOT VERIFIED this run`** and passes — a green line must never imply a check that didn't actually run (the `prices.cg_cache` false-pass trap).
- **Bug the tests caught, worth remembering: `_check(..., fail_detail=...)` is evaluated EAGERLY.** The first version built `fail_detail` with `bad[0]`, which `IndexError`s on the COMMON path (no failures). It passed live only because that week happened to have two failures. **Rule: never index a possibly-empty list inside a `fail_detail` expression — build it conditionally.** Guard: `TestCanaryHelpers` self-heal cases.

### Self-heal — autonomous fix→merge→deploy on monitor failure (`.github/workflows/self_heal.yml`)
- **Triggers on `workflow_run` failure of the four monitors** (matched by NAME: "Daily Canary", "Synthetic User", "Full Sweep", "Pick Evaluation" — NOT filename; the monitors must be on `main` for `workflow_run` to fire). Runs **Claude Code headless via the CLI** (`npm i -g @anthropic-ai/claude-code`, then `claude -p "$(cat /tmp/prompt.txt)" --model claude-sonnet-5 --max-turns 30 --dangerously-skip-permissions`) to diagnose + fix on a new branch. **Deliberately NOT `anthropics/claude-code-action@v1`** — that action requires the Claude Code GitHub App installed on the repo (an owner-only browser step); the CLI authenticates with just `ANTHROPIC_API_KEY` and needs no app. The prompt tells it to read `/tmp/failure.log` + CLAUDE.md, classify FALSE-ALARM (fix the check in `scripts/`) vs REAL BUG (fix app code + add a test), and make NO commit if not confident.
- **🔴 PR-GATED since Aug 23 2026 (owner's call) — NOTHING self-heal writes reaches `main` or production without a human.** A green fix is pushed to a branch and PROPOSED: `gh pr create`, falling back to a one-click `compare/main...$BR` link when the repo setting *"Allow GitHub Actions to create and approve pull requests"* is off (`can_approve_pull_request_reviews: false` today). **The fallback is deliberate — granting Actions PR create/approve rights is broader than this needs.** Guard: `tests/test_self_heal_gated.py` asserts no path pushes to main.
- **Every outcome DMs the owner**, including the ones that produce nothing, so silence is never ambiguous. The proposal message states plainly that the change was written with no human in the loop.
- The post-deploy `/health` commit check is **dormant** while PR-gated (nothing merges). Re-enabling auto-merge restores it — do not delete it.
- **Historical, for context: FULL AUTO-MERGE + DEPLOY on green (owner's choice, Jul 29 — validated end-to-end with a deliberate `selfheal.demo` canary failure).** If `pytest tests/ -q` AND `check_js.py` both pass, it **pushes the commit straight to `main`** (`git push origin HEAD:main`) → Render `autoDeploy` ships it live in ~1-2 min. **🔴 autoDeploy was found OFF on 2026-08-11** — every commit that day sat undeployed until the owner re-enabled it, and the duration it had been off is UNKNOWN. While off, self-heal still merged fixes to `main` and still DM'd `✅ merged & deployed`, because its post-deploy check only asserts `/health` returns **200 — which stale code also returns**. It was structurally incapable of detecting a non-deploy. `/health` now reports `commit`, so that check should compare it to the merged SHA rather than just the status code. Ship detects the fix by **`git diff origin/main HEAD` (HEAD vs main), NOT `git diff --cached`** — the prompt tells Claude to COMMIT its own fix, so a staged-changes check falsely reports `nofix` and never deploys (this exact bug was caught by the Jul 29 controlled test, where Claude correctly removed the demo check + committed but Ship saw an empty staging area). **NOT via a PR** — `GITHUB_TOKEN` can't create PRs by default ("GitHub Actions is not permitted to create or approve pull requests"), and full-auto doesn't need one. A **post-deploy `/health` smoke-check** DMs a loud `🚨` if the deploy broke the app (roll back in Render). DMs the admin `🔧 fixing` at start and `✅ merged & deployed` / `🚨 health down` / `⚠️ pushed to branch (tests red)` / `🧪 test fix` / `⚠️ couldn't fix` at the end.
- **🔴 The post-deploy check compares `/health`'s `commit` to the merged SHA (wired Aug 11) — it used to assert only HTTP 200, which STALE CODE RETURNS TOO.** With Render autoDeploy silently off, self-heal merged fixes to `main` and DM'd `✅ merged & deployed` for an unknown period while nothing shipped. Four distinct outcomes now: `ok` (commit matches — genuinely live), `stale` (responding on a DIFFERENT commit after 6 min → **the fix is not deployed**, check autoDeploy/build logs), `unverified` (no commit field or `unknown` — cannot tell, say so rather than claim success), `bad` (not responding). **`git rev-parse --short=7` is pinned deliberately** — git auto-extends the abbreviation as a repo grows while `/health` hardcodes `[:7]`, and that drift would make every SUCCESSFUL deploy report `stale`, which is how a false alarm trains you to ignore the alert.
- **The 676-test suite is now the ONLY gate between an LLM's fix and your live users.** So: **never weaken/skip the test gate, and any new user-facing calc/feature MUST have test coverage** — an uncovered bug can now auto-deploy. Two accepted risks (owner chose full-auto over PR-for-approval after being warned twice): (1) a wrong fix that still passes tests reaches prod; (2) the fixer is EAGER — pointed at canary failures already resolved in current code it still made a passing 2-file change, so it can auto-deploy *unnecessary* (not just wrong) changes. The post-deploy health check catches breakage, not unnecessary-but-passing changes.
- **"Pick Evaluation" added Aug 8** so an evaluator failure is caught durably instead of depending on someone watching. Its ONE transient failure mode is spelled out in the fixer's prompt: a `LEDGER SAVE FAILED` is GitHub rate-limiting a gist PATCH, the retry/backoff already exists, and the exit-1 is deliberate — **make no code change**, or the eager fixer auto-deploys an unnecessary edit. Note the lost day itself is NOT recoverable in code (`record_today` only reads TODAY's picks.json).
- **A MANUAL `workflow_dispatch` NEVER deploys** — `AUTO_MERGE` is gated on `github.event_name == 'workflow_run'`; a manual run REPORTS the fix (`🧪 test`) without pushing. Use `gh workflow run self_heal.yml -f failed_run_id=<id>` to validate the loop safely. To revert to human-review: set `AUTO_MERGE: 'false'` permanently (manual path already does this) or gate merge behind a PR (needs the repo setting "Allow GitHub Actions to create and approve pull requests" enabled). To stop entirely: disable/delete the workflow.

### Coverage: 49% — read it by BLAST RADIUS, not as one number (Aug 12)
- **Why it matters here specifically**: self-heal auto-merges an LLM's fix to `main` and Render deploys it, gated ONLY by this suite. Uncovered code can auto-deploy. So the target is the paths where a silent breakage reaches users or money — not the percentage.
- **The percentage is a poor headline.** 27k statements, of which `webhook.py` alone is 2,388 — the number lives in Flask routes that **`full_sweep` already drives in production-like conditions** (60 paths, every GET endpoint + bot command + callback) without counting toward pytest coverage. 49% understates what is actually exercised.
- **`storage.py` has a structurally low ceiling**: `SupabaseBackend` is **49% of the file** and is DORMANT by design (`SUPABASE_*` deliberately unset), so it can never be covered until a migration runs. Judge it on `GistBackend` + `StorageBackend`, not the file total.
- **Covered on Aug 12** (`test_money_paths.py`, `test_delivery_paths.py`, `test_storage_guards.py` — 51 tests): `plausible_price` against the Jul 3 holiday feed, crypto endpoint routing, the 15s price cache, CoinGecko batching/cache, Telegram 429 `retry_after` (body beats header, capped), the synthetic-account short-circuit, the >1MB truncation refetch, and Supabase staying dormant unless BOTH env vars are set. `market_data` 43→57%, `price_checker` 34→37%, `telegram_api` 49→50%.
- **⚠️ `conftest._mock_prices` is `autouse=True`** — every test gets FAKE_PRICES. To exercise the REAL `get_live_price`, capture it at module import (collection runs before fixtures) and `monkeypatch.setattr` it back, or you will silently test the stub.
- **Found writing these: `plausible_price` accepted `inf`.** The docstring promised "a positive, FINITE number" but the check was `p == p and p > 0` — `p == p` rejects NaN, and `inf` passes `> 0`. An `inf` quote poisons every aggregate it touches instead of failing loudly. Same family as `_is_pos` and the NaN-in-`rs_vs_spy` score corruption. **Rule: a finiteness claim in a docstring must be enforced by `math.isfinite`-equivalent code, not by `== self` alone.**

- **Aug 13: `price_context` 4→90%, `options_flow` 7→21%** (41 tests). Both were verified ALIVE first — testing dead code is worse than useless. Both have a pure core (`get_price_context(hist=…)`, `_compute_signal(raw)`), so the tests drive logic without network or market-hours flakiness. `options_flow` stops at 21% because ~200 of its 282 statements are Polygon/yfinance chain-fetching; the signal maths is now fully covered.
- **🔴 Found writing them — `price_context` volume balance was NaN-broken.** `recent_20.loc[mask, "Volume"].mean()` on an EMPTY selection returns **NaN**, and every comparison against NaN is False — so a 20-day window with NO down-days (or no up-days) fell through to `"neutral volume"`, **losing the accumulation/distribution signal exactly when it is strongest**. Same family as `_is_pos`, `plausible_price` and the NaN-in-`rs_vs_spy` score corruption: NaN does not announce itself, it just makes conditions quietly false. Guard: `TestVolumeBalance`, verified it fails against the pre-fix code.

### Test suite — mandatory before every commit
- Run `python -m pytest tests/ -q` before every commit, no exceptions
- A commit is NOT done until all tests pass
- When fixing a bug in a critical path (agent delivery, picks sending, etc.), write a regression test FIRST that reproduces the failure, then fix it
- When adding a function that handles user-facing delivery or state, add a test that asserts the output lands in the right place
- Scope isolation bugs (function referencing caller-scope variables) are NOT caught by py_compile — only tests catch them

### Tests must travel with every code change
- Every code change must be accompanied by a test update in the same commit — no exceptions
- Adding a new function → add tests for the happy path, error path, and at least one edge case
- Changing a function signature or behaviour → update every test that calls it
- Fixing a bug → add a regression test that would have caught it BEFORE applying the fix
- Deleting a function → delete its tests in the same commit
- If a change touches config_manager, formatters, trade_logger, telegram_api, or position_sizer,
  open the corresponding test file and verify coverage still reflects the updated behaviour
- Never commit "I'll add tests later" — later never comes

### Proactive bug hunting
- After fixing any bug, grep for the same pattern across the whole codebase and fix all occurrences
- When a feature is reported broken, check if the same feature has a parallel implementation (e.g. Telegram bot command + mini app UI) and fix both
- When adding a new field/feature, check if any existing tests need updating

### Always ask before coding
- Before making any code change, present the plan and wait for approval
- State exactly which files will change and why — never just start editing
- If the fix requires touching more than 2 files, list all of them upfront

### Verification before declaring done
- After every change, mentally walk through the complete user flow end-to-end
- Explicitly state what was checked: "verified: X works, Y works, Z edge case handled"
- Never say "done" without confirming syntax is clean and the chain is unbroken

### Feature parity — bot + mini app
- Any feature that exists in both the Telegram bot commands AND the mini app must be kept in sync
- When fixing a bug in the mini app, check if the same logic exists in bot_commands.py and fix it there too
- When adding a bot command, check if the mini app needs a matching UI element

### Telegram WebView constraints
- `window.confirm()` and `window.alert()` are blocked — always use `tg.showPopup()` for confirmations
- `window.open()` may be blocked — use `tg.openLink()` for external URLs
- Keyboard appearance changes viewport height — UI must not break when soft keyboard opens

### Never introduce regressions
- Before changing shared utility functions (api(), showToast(), openOverlay(), etc.), grep all call sites first
- When refactoring, verify every existing call site still works with the new signature
- If changing a Python function signature, update all callers in the same commit

### Completeness check before closing a task
- Does the feature work on first load (cold start)?
- Does it work after app close and reopen (state persistence)?
- Does it handle the empty state (no data)?
- Does it handle the error state (API failure)?
- Does it work if the user does it twice (idempotency)?

### Loyal users first — every change must be zero-impact on UX
- This app has active users who trust it for real trading decisions. Any change that degrades their experience — slower loads, spinners where there were none, stale data, layout shifts — is unacceptable regardless of how clean the code is.
- Before any backend change: verify the API response shape is identical. Never rename, remove, or reorder fields that the frontend consumes.
- Before any frontend change: ask "does this cause a flash, a re-render, or a spinner that didn't exist before?" If yes, find a way to make it silent (in-place DOM update, background fetch, stale-while-revalidate).
- Performance improvements must not compromise data freshness. Users watching live positions expect prices to be real-time. A cache that makes the tab feel faster but shows a stale price is worse than a slow load with a correct price.
- Decouple structure from data: load stored data (positions, picks, watchlist) instantly, then overlay live prices asynchronously. Never block the render on a live API call.
- Auto-refresh timers must be silent: no spinners, no full re-renders, no innerHTML swaps that reset scroll position. Use targeted DOM updates (getElementById, textContent, style.width).
- If a background job (refresh, sync, price update) fails, swallow the error silently. Never surface a background failure to the user as an error state.
- When in doubt: do less. A conservative change that improves load time by 20% with zero UX risk beats an aggressive change that saves 60% but has a 5% chance of a visible flash.

### cron-job.org management
- CRON_SECRET contains `#` — must always be URL-encoded as `%23` in cron-job.org job URLs or Render receives the wrong secret
- cron-job.org has a REST API: `GET/PATCH https://api.cron-job.org/jobs/<id>` with `Authorization: Bearer <key>` — use it for programmatic fixes instead of saying "I can't access that"
- To fix a broken cron job: fetch job details, patch the URL, set `enabled: true`

### Memory updates — do it as you go, not just at the end
- Update project_state.md after every significant change, not just at session end
- If a new bug pattern is found mid-session, add it to CLAUDE.md immediately
- "Updating memory" is not optional cleanup — it is part of every commit

### External service access — always ask for API keys first
- Before saying "I can't access X", check if X has a REST API and ask the user for an API key
- cron-job.org, Render, GitHub — all have REST APIs accessible via Bearer token
- One API call saves multiple manual steps for the user

### 🔴 A control that renders nothing is indistinguishable from one that was never built (Aug 23)
- The `/admin` **Engine findings** card returned `''` when nothing was awaiting approval. The owner opened the dashboard, saw no card, and said *"i dont see it admin browser though"* — the correct reading of an empty screen. **An empty state must SAY it is empty.** It now always renders and reports how many findings were already decided, so "nothing pending" cannot be confused with "the store was silently wiped". Decided items are still never LISTED — that is the cry-wolf failure the worklist exists to avoid.
- **🔴 A store that moves must bring its DATA, not just its code.** Moving dispositions from `analysis/findings_state.json` to storage left the 5 existing records behind, so the store read empty and every finding already ruled on — 2 `entry_window`, 2 `integrity`, 1 `stop_tight` — would have returned as `open` on the next daily run. Migrated from git history and read back. **Rule: after repointing a store, verify the OLD contents are present in the NEW one before the first run that reads it.** Same family as "wired is not working".
- **Why the store had to move at all: Render's filesystem is EPHEMERAL.** An approval written to a repo file vanishes on the next deploy, and the GitHub Actions job runs on a different machine and would never have seen it. **Rule: a repo file is fine for GENERATED OUTPUT (`ENGINE_FINDINGS.md`), never for anything the web service WRITES.**
- **A vestigial monkeypatch is worth investigating, not deleting on sight.** Removing the dead `STATE` constant broke 16 tests that were still patching it. That patch had pointed at nothing since the move — and a monkeypatch that silently stops applying is exactly how a test once wrote to the LIVE gist (the `uid 999` / ticker `ST` incident). **Verified these did not**: `_apply_state` takes the state dict as an argument, `_notify_new_act` only mutates the dict it is given, and `_save_state` is reached solely from `main()` — asserted by AST, not by reading.
- Guard: `TestCardIsVisibleWhenEmpty`, verified failing when the early return is restored.

### 🔴 The whole `/admin` page was 500ing, and 20 green tests said otherwise (Aug 23)
- The findings card used `'\uD83D\uDEA8'` for an emoji. Correct in JS source — but this JS lives inside a **Python triple-quoted string**, so Python read it as two **LONE SURROGATES** rather than combining them. Flask cannot encode those to UTF-8, the response died with `UnicodeEncodeError`, and the dashboard served a **500 for every request** since `6caca59`.
- **The symptom was identical to the missing-card bug fixed an hour earlier** — the owner saw nothing at `/admin` either way. The empty-state fix was still correct, but it was NOT why they saw nothing. **A second explanation that fits the same symptom is not confirmation of the first.**
- **Why every test stayed green: they all asserted on the JS SOURCE STRING.** Not one fetched `/admin` with a session, so nothing ever ran the encode step. Same family as the usage counter, where server-side tests could not see a client-side calling-convention bug. **Rule: a page nothing ever FETCHES is untested, however many assertions read its source.**
- **⚠️ Writing an emoji into `webhook.py` with an editing tool re-encodes it AS surrogate escapes** — the comment explaining the fix reintroduced the bug. **Keep emoji out of the admin HTML string; use an HTML entity (`&#128680;`), which is inert to Python.**
- Guard: `TestAdminPageActuallyRenders` — fetches with a session, asserts 200, forces the encode, and scans for the CLASS (any lone surrogate escape in webhook.py). 4 of 4 verified failing when restored.

### 🔴 Supabase returns an OFFSET, and it broke every relative date on `/admin` (Aug 23)
- `age()` appended `Z` unless the string already ended in `Z`. Supabase/Postgres returns `...+00:00`, so it built `...+00:00Z` — an **invalid date**. That does not throw, so the `catch` never fired; `NaN` failed every `<` comparison and fell through to the final branch, rendering **`NaNd ago`** on users, cron health, pending approvals and feedback alike.
- Introduced by the migration: the Gist stored naive/`Z` stamps, Postgres does not. **"Wired" was not "working" — again.** **Rule: when a storage backend changes, check every CONSUMER of a stored timestamp, not just the read path.**
- Fixed by testing for any zone (`/(Z|[+-]\d{2}:?\d{2})$/`) and appending `Z` only when there is none, plus an `isFinite` fallback that shows the raw stamp — **a bad date must never render as a number.**
- **🔴 The first version of the test read `webhook.py`'s SOURCE and reported the fix broken.** The JS is inside a Python string, so `\\d` in the file is `\d` by the time the browser sees it. **Rule: to test JS that lives in a Python string, extract it from the SERVED response, never from the source file.** Guard: `TestRelativeDatesSurviveSupabaseTimestamps` runs the served `age()` under node across all four stamp formats and pins that the offset and `Z` forms give the SAME answer — non-NaN alone would pass a parser that silently dropped the zone. 4 of 6 verified failing when reverted.

### 🔴 FOURTH wrong-store mistake, and a reconciler that silently did nothing (Aug 23)
- I migrated the 5 finding dispositions out of the repo **from a local shell**, whose `.env` carries no `SUPABASE_*` — so `get_storage_backend()` handed me **GistBackend** while production and the daily GH Actions job both read **Supabase**. Symptom: `/admin` said "Nothing awaiting your approval" with **no decided count**, and tonight's `analyze_engine` run would have read an empty store and **reopened all 5 findings already ruled on**. The rule against this is already written in this file; writing it down was not enough. **Before writing OR reporting any stored value, state which backend you are on.**
- Fixing it exposed a worse one: **`scripts/reconcile_storage.py` has been a NO-OP since `7fee123` (Aug 22)** — it printed nothing and exited 0. `_sb_read` had been inserted into the **middle of `main()`**, so `main()` became three statements that parse argv and return None, while the real logic sat after `_sb_read`'s `return`, unreachable. `main()` went 22 body statements → 3. **Same family as the decorator gotcha: never insert a helper `def` into the middle of an existing function.** `py_compile` cannot see it, and **a workflow that only checks the exit code reports SUCCESS.**
- **Found because a dispatched dry-run produced NO OUTPUT AT ALL.** A silent success is a symptom — read the log body, not the green tick. Same lesson as the fenced-JSON and traffic-contract bugs.
- **The compare step in that same run is the reassurance: Supabase IS the more complete store** (gist-only keys = **0** on every file; supabase-only = 4 alerts + 1 config), so the Aug 22 reconciliation landed *before* this broke. Nothing was lost.
- **`--only <files>` added, and a blanket run is NOT safe today**: `picks.json` is `GIST_WINS` but the Gist copy is the **SMALLER** one (2222 vs 14935 bytes), so applying everything would destroy data. Reconcile one file at a time unless the compare says otherwise.
- Guard: `tests/test_reconciler_is_not_a_noop.py` — `main()` has a real body, opens both backends, **no statements after a `return`**, and the helper stays at module scope. 3 of 8 verified failing when `main()` is re-broken the same way.

### 🔴 The canary was monitoring the ROLLBACK COPY, and its restore undid nothing (Aug 23)
- `canary.py` read every file through `_gist_all()` (the raw Gist API) while production and CI resolve to **Supabase**. **A monitor that reads a different store than the app is not monitoring the app.**
- **Consequence 1 — a false alarm that fired self_heal.** `data.completeness` FAILED on a `2026-08-19` stamp while Supabase held `2026-08-21`. After the fix the same check reads **2026-08-21 and passes**. A monitor that cries wolf is worse than none.
- **Consequence 2 — the restore was a no-op.** `check_mutations` snapshotted the GIST while its paper buys, alert round-trips and watchlist writes went through the app to SUPABASE, so it restored a store it had not touched. Consistent with the measured diff: Supabase's `price_alerts.json` has **10 keys to the Gist's 6**, including a synthetic **`999000999`** — the same shape as the documented `uid 999` / ticker `ST` residue.
- **🔴 Rows do not vanish the way a whole-file rewrite made them vanish.** On the Gist, restoring rewrote the entire blob so any chat_id the run CREATED disappeared for free. On a row backend that key survives, so **added rows must be TOMBSTONED explicitly** (write an empty record — the same convention `get_pending_users()` already filters for). Verified after the fix: the key count did not grow.
- **`check_storage_headroom` deliberately still reads the Gist** — it measures GitHub's per-file API limit, a property of the Gist alone, and the Gist's headroom still decides whether a rollback is possible. Its note now says **`GIST:`** so a green line cannot imply it graded production.
- Guard: `tests/test_canary_reads_the_live_store.py` — an AST scan asserting `_gist_all()` is called from **`check_storage_headroom` and nowhere else**, plus row-vs-document routing and the tombstone. All 5 mutations caught. **The 4 existing stubs were repointed at `_store_read`; stubbing `_gist_all` would have pinned the old wrong path.**

### 🔴 A split-brain closed by CONFIGURATION reopens silently — `canary.check_storage_surfaces()` (Aug 23)
- Measured: every Supabase `cron_last_*` frozen at **2026-08-19** while the Gist's ran to that morning — `cron_last_week_ahead` was stamped 12:00:41 UTC on Aug 23 and **no GitHub Actions run existed at 12:00**, so Render wrote it, to the Gist. Meanwhile GH Actions wrote Supabase (`data_quality` 08-21, a `user_trades` position opened 08-22 present only there). Four days, two stores, no alert.
- **This is the SAME split-brain as Aug 19 (`d11a1c9`), which was declared closed.** It reopened because closing it was a configuration act with **no monitor behind it**. The new check compares the backend the canary process resolves to against what `/health` reports; they must agree. Unreachable service or an unusable answer prints `NOT VERIFIED`, never a pass.
- **Rule: when a fix is a configuration change, ask what would detect it silently reverting.** `/health` already exposed `storage` for exactly this and nothing was reading it.
- **⚠️ The CAUSE of Render being on the Gist is UNCONFIRMED** — it needed the env or logs, and **`RENDER_API_KEY` now exists (2026-09-14)** — but Render retains only ~7 days, so this specific Aug-23 cause can never be confirmed. Leave it unconfirmed; do not write a cause that was not measured. It could be the Aug 19 rollback vars not re-set until a restart, or a failed Supabase verification falling back silently. Do not write a cause into memory that was not measured.
- **A weekend `picks.json` is legitimately SMALL** — Saturday is crypto/commodities only (2222 B vs a weekday's 14935 B). That size gap is CONTENT, not truncation; do not read it as data loss. Saturday's SUI + GLD were ledgered correctly.

### 🔴 The PROPOSE half of the approval workflow had no Supabase surface (Aug 23)
- The flow is *I propose → owner approves on `/admin`*, but `scripts/findings.py propose` run from a laptop resolves to the **GIST** (a local `.env` carries no `SUPABASE_*`), so a hand-made proposal was **invisible to `/admin` by construction**. Same wrong-store trap that left five dispositions in the rollback copy the same evening. `analyze_engine.yml` writes the store on its daily run; there was no manual path.
- Fixed with **`.github/workflows/findings.yml`** — `workflow_dispatch` only, actions `status | propose | approve | reject`, carrying the same four storage secrets. Confirm the log says `[storage] Using SupabaseBackend.` before believing a proposal landed.
- **Why the owner had never seen Approve/Decline: nothing had ever been PROPOSED.** All five findings that day were decided directly (`acknowledged`/`resolved`), which skips `awaiting_approval` entirely, so the buttons had no content to render. **An empty control is not evidence of a broken one — check whether the state it renders has ever existed.**
- **Never self-approve.** Approving a finding on the owner's behalf makes the whole mechanism theatre; the `resolved_UNAPPROVED` invariant exists precisely to make that detectable.

### The approval loop ran end-to-end for the first time (Aug 23)
- `propose` (CI, Supabase) → **owner clicked Approve on `/admin`** → implement → verified → auto-`resolved` by the next `analyze_engine` run (`approved` is in `ACTIVE_STATUSES`, and a finding no longer derived is marked resolved). **Nothing to mark by hand.**
- **`StorageBackend.delete_user()` is new** — default `False`, real on Supabase. **Writing an empty record is a TOMBSTONE: the key survives and still shows in a store comparison.** Pruning garbage needs an actual delete. (The canary's restore still tombstones deliberately — it is restoring a snapshot, not pruning.)
- **`scripts/prune_alert_junk.py` — the safety rails ARE the feature, because it deletes production data.** It removes exactly two things: keys where `_history_` appears **more than once** (recursion artifacts) and **NAMED** synthetic accounts. It never touches a `get_allowed_users()` id, the test account, or their `_history_` keys, and **the protected check runs LAST so no rule can override it**. It **refuses to run** when the allowlist is unreadable or empty — with no allowlist every key looks unprotected. **An UNKNOWN chat_id is KEPT, not deleted**: a real user not yet on the allowlist must not lose their alerts to a "looks synthetic" heuristic. Dry run by default, and it **reads back** — a "deleted N" line is not evidence of deletion.
- Result: 10 keys → **6**, all protected intact. 7 orphaned history entries went with the malformed keys; they were unreachable by the app (which reads `_history_<uid>`) and had no Gist copy — **stated before deleting, not after**.
- Guard: `tests/test_prune_alert_junk.py` (12), all 3 mutations caught incl. the dangerous one — deleting any unknown chat_id.

### 🔴 A finding must be readable by the person APPROVING it, not by me (Aug 23)
- The first real proposal rendered its TECHNICAL description as the whole card — `_history__history_*`, "iteration site is already guarded", `get_allowed_users()`. The owner asked *"does this say findings in simple wordings?"*, which is the right question. **The entire argument for approving on a dashboard rather than a one-tap Telegram button was that the change could be READ before consenting. An unreadable proposal makes the review a rubber stamp — the failure the dashboard exists to prevent.** I built the mechanism and then defeated its purpose with the copy.
- **`propose --summary` is now the plain sentence that LEADS the card** — no function names, no file paths. The technical text, the files and the id sit behind a `Technical detail` disclosure. Internal statuses are translated (`Waiting for your decision`, not `awaiting_approval`). Missing summary falls back to the technical text, so older proposals never render blank.
- **The disclosure is styled as a CONTROL** (surface, border, declared `min-height:44px`, theme token, pressed state) — the mini-app's Analysis toggle was styled as a label and the owner said it did not look clickable. Same mistake, same fix.
- **⚠️ Wiring a CLI flag is not wiring the FEATURE.** `--summary` reached `findings.py` but not the workflow `inputs`, so every CI proposal would still have rendered the technical text. Add the flag at EVERY layer it travels through.

### 🔴 Backslash escapes written for CSS/JS are eaten by Python FIRST — three variants now (Aug 23)
- All three happened in the same admin HTML string, in one session:
  1. **Lone surrogates** — `'\uD83D\uDEA8'` is an emoji in JS source but TWO unpaired surrogates in Python; Flask cannot encode them and the WHOLE page 500s.
  2. **Octal** — `content:'\25B8'` in CSS is a chevron, but `\25` is a Python OCTAL escape, so the page rendered the literal text **`B8`** next to "Technical detail".
  3. **Quotes** — a single `\'` is consumed by Python and emits a bare quote, silently breaking the whole `<script>`.
- **Rule: never put a backslash escape in the admin HTML string. Use an HTML ENTITY** (`&#128680;`, `&#9656;`), which Python passes through untouched. `scripts/check_js.py` catches (3); only a test that FETCHES the page catches (1) and (2).
- **⚠️ And the comment explaining the fix must not contain the artifact** — a scan for `B8` flagged its own CSS comment. **That self-flagging trap has now appeared FOUR times; anchor such assertions on RENDERED markup, or tokenise.**

### Findings carry a CATEGORY: technical bug vs decision-engine change (owner's call, Aug 23)
- **The two are not alike and must never be read as one list.** A **bug** restores intended behaviour and changes no strategy — ONE instance is enough to act on. An **engine** change alters what real users are told to buy, so it needs OUTCOME evidence accumulated over time (`MIN_N` = 30) and **never the synthetic bot's win rate** — that is the loop cut in July when a robot's mechanical fills started steering real picks. Reading them together is how an engine change gets waved through on a single observation.
- **🔴 A category is REQUIRED — there is no default (revised Aug 23, same day).** The first version defaulted to `engine`, argued as fail-safe because it demands closer scrutiny. **That reasoning was wrong**: a default does not demand a look, it INVENTS a classification the author never made, and the card then states it as fact — which is how `/admin` came to claim a storage cleanup *"changes how picks are chosen"*. Constructing an addressable `Finding` without one now RAISES, naming the finding. Metrics need none; they are measurements, not decisions. A STORED record with no category renders **unclassified** and asserts nothing.
- Classification is a JUDGEMENT, so it is explicit per construction site and pinned by test — never inferred from the tier:
  - `integrity/*` → **bug** (arithmetic that shipped; a pick that cannot win)
  - `entry_window/*` → **bug** (a published promise not honoured; binary, one breach is enough)
  - `stop_tight/*` → **engine** (stop placement decides when a thesis is abandoned)
- Both surfaces show it. Report: `### [ACT] [DECISION-ENGINE CHANGE] …` — **the TIER stays first**, because an existing guard parses it from that header to assert an ACT finding is never buried below a HOLD. Card: a chip plus a basis line that names the sample size and says plainly when it is **below the 30 needed to be conclusive**.
- **🔴 `_apply_state` did `state[f.id] = {...}`, REPLACING the record** and dropping `proposed_change` / `proposed_summary` / `proposed_files`. The night after proposing a fix for a DERIVED finding, the card would have rendered "(no description recorded)" — the owner could not have seen what they were approving. It now `update`s. **Rule: a nightly job that rewrites a record must merge, never replace — another writer owns some of those keys.**
- Guard: `tests/test_finding_categories.py` (16), all 5 mutations caught incl. flipping the default and re-breaking the record replace.

### 🔴 A fail-safe DEFAULT must not invent a fact (Aug 23)
- The `/admin` card said **"Changes how picks are chosen or levelled"** about a **storage cleanup**. That record predated the `category` field, so it fell to the `engine` default and the card asserted something the data does not support.
- **The default was wrong in KIND, not in value.** For a NEW finding written in code, defaulting to the answer that demands closer scrutiny is right — the author sees it and must choose. For a **stored legacy record** it fabricates a claim. **Fail-safe means demanding a closer look, never inventing a fact.** A false statement on an approval screen is worse than an absent one: it turns the review into a rubber stamp on something untrue.
- Three states now. **Unclassified** renders a neutral slate chip saying exactly that and makes NO claim about picks; only an explicit `engine` prints the picks-and-levels line. **Rule: any renderer that maps an absent value to a meaningful one must be checked for what it ASSERTS, not just for not crashing.**
- **`findings.py reclassify` (+ workflow action)** corrects a category or a badly-worded summary IN PLACE and deliberately **does not touch status** — re-proposing would clear the owner's consent and demand it again for a change that has not moved.
- **🔴 `reclassify` was registered as a parser but never dispatched** — it parsed cleanly and silently fell through to `status()`. THIRD instance in one session of wiring a flag without wiring the feature (`--summary` reached the CLI but not the workflow; `--category` the same). Guard is now an **AST check that every registered subcommand reaches a function**.
- **🔴 A mutation initially PASSED**: the chip-colour test scanned a 140-char window and matched the BORDER while the background went amber. **An assertion that accepts the wrong answer is not a guard** — anchor on the exact declaration, not a window.
- **⚠️ Backticks inside a double-quoted `git commit -m` are EXECUTED by the shell.** A message mentioning `` `findings.py reclassify` `` committed as "Adds  (+ workflow action)". Use `git commit -F -` with a quoted heredoc for any message containing backticks.

### `ENGINE_FINDINGS.md` reads like the `/admin` card (Aug 23)
- The same two defects applied to the report: engineer-facing text led every entry, and a finding with no category would still be asserted as one. **Both surfaces must agree, or the app tells the owner two different stories about one finding.**
- **The plain sentence leads; evidence, fix and where are DEMOTED into a collapsed `<details>` block — never dropped.** This file is also the agenda read at session start, so the raw markdown still carries everything.
- **The engine evidence-bar caveat stays ABOVE the fold** — it is a caution, not detail, and hiding it defeats the point. A `bug` states plainly that it changes nothing about how picks are chosen.
- Every derived finding carries a `plain=` line: what happened, in words that do not name a function. An **AST sweep** asserts every `Finding` declares both `category` and `plain`, so a new one cannot skip it.
- **Deleted `test_the_default_is_engine_not_bug` rather than relaxing it** — a test that contradicts current intent is worse than no test. Same rule that retired the obsolete watchlist-sparkline guard.

### Findings workflow trimmed — 4 actions, not 7 (owner's call, Aug 23)
- `findings.yml` is now **`status | propose | approve | reject`**. `reclassify` and the two `prune-*` actions were removed as overhead: each had run exactly once.
- **Everything else is unchanged** — the daily analysis, `ENGINE_FINDINGS.md` with plain wording + bug/engine labels, the dispositions worklist, the `/admin` card with Approve/Decline, and the new-ACT DM all stay. The trim was ceremony, not capability.
- **⚠️ `scripts/findings.py reclassify` and `scripts/prune_alert_junk.py` are now reachable only from a shell**, so they must be run WHERE `SUPABASE_*` IS SET — a local `.env` has neither and `get_storage_backend()` hands back the Gist, which is the rollback copy. Both docstrings say so. **Rule: unwiring a CI entry point turns it into a wrong-store footgun; say so at the entry point itself.**
- If either is needed regularly again, re-add it to `findings.yml` rather than running it locally.

### ✅ The long-term score CAN be backtested — SEC EDGAR, free (Aug 24)
- **The blocker was Finnhub, not the world.** `backtest_walkforward` excludes the LT score because Finnhub serves CURRENT fundamentals only, so scoring a 2024 pick with 2026 P/E is look-ahead. That left the leg carrying **~90 of the LT rubric's ~100 points** (P/E 30, revenue growth 25, net margin 20, debt/equity 15) never validated. I had recorded this as untestable; that was wrong.
- **`sec_fundamentals.py`** reads EDGAR's `companyfacts` API, where **every figure carries the date it was `filed`**. Taking only rows with `filed <= as_of` reproduces what the market actually knew. Verified against AAPL: as of 2024-06-30 it returns FY2023 revenue $383.3B (filed 2023-11-03), NOT FY2024 — and the reported figures match the filings, including the FY2023 revenue decline.
- **🔴 DEVIATION to restate with any number it produces: this uses the last ANNUAL (FY/10-K) figure filed, not TTM.** Assembling TTM from XBRL means stitching quarters and inferring Q4 from FY minus Q1–Q3, which adds more error than it removes. So a backtest on this measures the **RUBRIC**, not the exact live pipeline.
- **🔴 MEASUREMENT, never INPUT.** Nothing may import it into the screener or the pick prompt — that is the contamination `evaluate_picks` exists to avoid. Guard asserts `screener.py` / `ai_analyzer.py` / `agent.py` never import it.
- **A debt-free filer is scored 0, not skipped.** Measured: VRTX and PRAX tag no borrowings at all (their "debt" concepts are all *AvailableForSaleDebtSecurities* — investments, not liabilities). Reading absence as "unknown" skips the leg and **penalises exactly the balance sheets the rubric prefers**. XBRL requires material debt to be tagged, so absence on a filed balance sheet means none — but it is an INFERENCE, so it sets `debt_inferred_zero=True` and must be counted, never hidden.
- **Coverage measured on 22 real picks**: SEC knows 19; the 3 misses are ETFs (SPY, XLF, TLT) which file no 10-K and have their own screener. A `pe_ratio` of None is usually CORRECT — VRTX/COHR/WDC each posted a net loss in the relevant year, and a loss-making company has no meaningful P/E.
- **SEC requires a contact User-Agent and throttles ~10/s** — `SEC_USER_AGENT`, documented in `.env.example`. The limiter is time-windowed, not a semaphore; that misconception already cost this project 65% of its Finnhub coverage.
- **STILL TO DO (phase 2):** wire it into a walk-forward run. Do it by **monkeypatching `screener._alpaca_single_bars` to the point-in-time slice and calling the REAL `_long_term_score`** — the golden tests already use that seam. Re-implementing the rubric in the backtest would fork it, and the 200MA leg would otherwise read LIVE bars and reintroduce look-ahead.

### 🔴 FIFTH occurrence of the clock class — a test that passed all week and failed on Sunday night (Aug 24)
- `test_friday_wrap_delivers_wrap_then_nudge_then_lesson` stamped its closed trade with **`date.today()`** (the LOCAL date) while `run_friday_wrap` filters on **`datetime.now(ET).date()`**. Once ET rolled into Monday, `week_start` moved to the new week, the Sunday-stamped trade fell outside `week_start <= closed_d <= today`, no nudge was emitted, and `order.index("nudge")` raised `ValueError`.
- **It was pre-existing and reproducible on the previous commit** — it had simply passed every earlier run tonight. **A suite that goes red on a calendar boundary blocks self_heal**, whose merge gate is `pytest tests/ -q`.
- Fixed by PINNING the clock to Friday 2026-08-21 (mid-week, so the trade is always inside the window) rather than stamping from whatever clock the runner happens to have. The neighbouring tax-harvest test already froze `et_today`; this one had been missed. **Rule restated: a test must stamp dates on the SAME clock the code reads, and must FORCE the condition rather than wait for the calendar.**

### 🔴 FIRST LONG-TERM RESULT (Aug 24) — no detectable edge there either
`scripts/backtest_longterm.py`, TRAIN window, **296 tickers · 18 rebalances · 5,328 ticker-dates scored · 180-day horizon**:

| bucket | n | win | 95% CI | median | alpha vs SPY |
|---|---|---|---|---|---|
| top-ranked | 90 | **55.6%** | 45.3–65.4 | +2.67% | **−4.74%** |
| mid-ranked | 90 | **57.8%** | 47.5–67.5 | +3.68% | **−4.79%** |

**EDGE −2.2 points — within noise.** The LT rubric does not rank better than arbitrary selection from the same eligible pool, which is the same verdict the short-term score got on Aug 12 (−1.6 points, n=510). **Two independent legs of the engine, both showing no ranking advantage.**
- **Both buckets have alpha of about −4.75%**, i.e. the whole eligible pool trailed SPY over 180 days in this window and the ranking changed nothing. That the two alphas agree to 0.05 points is itself the finding: the score is not sorting.
- n=90/side clears `MIN_N`, but the CIs are ±10 points and overlap heavily — this is failure-to-detect, **not proof of no edge**. A real 3-point edge would not reliably show at this n.
- **Restate with any quote: ANNUAL figures not TTM** (so it grades the RUBRIC, not the live pipeline), today's universe (survivorship flatters it), and **no stops** — LT picks carry none by design, so outcome is mark-to-market plus alpha.
- **Do not tune the LT weights on this.** It says the weights are unlikely to be where the value is, which is a reason to look elsewhere, not a direction to move them.
- **The 200MA leg is the subtle part**: `_long_term_score` fetches its own bars, so the backtest patches `screener._alpaca_single_bars` to a point-in-time slice. Without that patch the one leg that *looks* like price data reads TODAY's price and quietly reintroduces look-ahead. Guard pins it.
- **🔴 The first run printed `CI[4530.0-6540.0]`** — `wilson()` already returns percentages and I multiplied again. A garbled confidence interval is the single worst number to get wrong, because it is the one that decides whether to believe the rest. Guard pins the format and bans `lo*100`.
- SEC facts cache is **~65 MB** at 296 tickers → `.gitignore`d; refetchable, and one fetch per TICKER (not per date) because the same filings serve every decision date.

### 🔴 THE NUMBER THAT MATTERS MOST: the eligible pool LOST to SPY (Aug 24)
Both buckets in the LT backtest were drawn from the same eligible pool, so comparing them to each other could never answer *"is any of this better than buying the index?"* Measured over the same 18 windows / 180-day horizon:

| | median |
|---|---|
| **SPY buy-and-hold** | **+6.61%** (report) / +7.43% (wider date set) |
| mid-ranked bucket | +3.68% |
| eligible pool, unranked | +2.98% |
| top-ranked bucket | +2.67% |

Only **43% of screened tickers beat SPY**, and the top-ranked bucket was the WORST of the three stock groups.
- **This is now printed by `backtest_longterm.py` on every run** — a comparison nobody remembers to make is a comparison that does not happen. Guard pins it above the bucket table.
- **🔴 Do NOT read this as "the screener is broken."** In a narrow-leadership bull market the median stock trails a cap-weighted index BY CONSTRUCTION — a handful of mega-caps carry the index. That is a property of markets, not evidence of a bad rubric.
- **The 18 windows OVERLAP heavily** (21-day steps, 180-day holds), so they are nowhere near 18 independent observations. It is one market regime looked at repeatedly. Survivorship also flatters the pool — and it still lost, which makes the direction more credible than the magnitude.
- **What it does establish**: in the only window measurable, stock-picking from this universe did not beat indexing, and the ranking did not help. Three independent measurements now agree (ST edge −1.6, LT edge −2.2, pool vs SPY −3.6).
- **Still genuinely open: Claude's final SELECTION.** Every test to date grades the SCREENER'S RANKING. The model picks from the ranked pool and that step has never been measured; the live ledger settles it ~Sep 10-12. It is the last place an edge could hide.
- **Product implication, and it is the owner's call, not a code change**: "these picks beat the market" is not a claim the evidence supports. "A disciplined daily routine with real risk levels and alerts that work" is supportable today. A third option worth weighing — show picks ALONGSIDE SPY in the app, so a user learns the truth from us rather than from their statement.

### 🔴 self_heal's test gate could NEVER pass — no fix was ever proposed (found Aug 24)
- `self_heal.yml` installed only `pip install -r requirements.txt`, but **pytest is not a runtime dependency and is not in that file** — `test.yml` has always installed it separately (`… requirements.txt pytest`). So the hard gate died with `No module named pytest`, set `green=false`, and every run fell to `outcome=branch`. **`proposed` requires green, so a PR was never opened and structurally could not be.**
- **Measured across five consecutive runs (Aug 21 13:23, Aug 21 13:48, Aug 22 13:06, Aug 23 13:08, Aug 24 13:28): all `green=false`, all `outcome=branch`.** Three real fixes sat unreviewed on `auto/self-heal-*` branches — `storage.py`, `config_manager.py`, and `scripts/canary.py` + its tests. **Diff a branch against its MERGE-BASE, not against current main** — main had moved so far that a naive diff listed 40+ files and hid what the branch actually changed.
- **The DM blamed RED TESTS that had never run.** A gate that cannot pass is not a gate, it is an off switch that reports as caution. **Rule: separate "the gate could not RUN" from "the tests FAILED"** — the workflow now probes `pytest --version` first and reports `gate=unrunnable` distinctly. `a && b` also hid which of pytest/check_js failed; they are captured independently now.
- **🔴 The notifier could not report its own failure.** It ended `>/dev/null || true`, discarding Telegram's response, and sent `parse_mode=Markdown` — and this repo is full of **snake_case filenames**, so an odd underscore count makes Telegram reject the whole message with a 400. Silently. Same class as the usage counter that recorded nothing for a week. **Rule: no `parse_mode` on operational alerts — delivery beats bold text — and always check the HTTP code.**
- The opening DM promised *"I'll merge + deploy it and confirm"* long after the PR gate made that impossible, so **the first message a human sees was false**.
- **`/admin` now has a "Self-heal fixes awaiting review" card.** It **links out to the GitHub diff rather than offering a merge button**: merging deploys to production, and a button beside a one-line summary invites approving without reading — the exact failure the findings card already hit. Branches with `ahead_by == 0` are hidden (already merged). Cached 120 s with per-call try/except so GitHub being down cannot take `/admin` down.
- **🔴 `canary.check_selfheal_unmerged()` MUST NEVER FAIL, and the reason is structural: a canary failure TRIGGERS self_heal, which writes another branch.** A failing "you have unmerged branches" check would manufacture the very condition it reports, every day, forever. It is informational by construction and silent when nothing is waiting.
- Guards: `tests/test_selfheal_visibility.py` (12) + `TestTheGateCanActuallyRun` / `TestTheNotifierCanReportItsOwnFailure`. All 8 mutations caught.
- **⚠️ Two existing tests used FIXED BYTE WINDOWS (`src[i-900:i+120]`) and broke when an unrelated block was inserted above the anchor.** Re-anchored on declarations. That trap appeared repeatedly — **anchor on a declaration or a unique marker, never on a character offset.**

### self_heal's three orphaned branches: every diagnosis was CORRECT (Aug 24)
Checked before deleting. All three found REAL bugs, and all three were later fixed by another route — the diagnosis was never the weak link, the delivery was.

| branch | found | outcome |
|---|---|---|
| `storage.py` (Aug 20) | Supabase schema probe passes while every WRITE is denied by RLS (SELECT under RLS returns fewer rows, not an error) | **Superseded by a BETTER version.** Main's `_verify_write_access` deletes-then-reinserts so the INSERT is always a genuine attempt; the branch used insert-if-absent, which passes once then silently stops testing. |
| `config_manager.py` (Aug 22) | `dict(before)` is shallow, so an in-place mutator lands in `before`, the change-guard reads "unchanged", and the alert is never persisted | **Identical fix already in main** (`_copy.deepcopy(before)`). |
| `scripts/canary.py` (Aug 23) | the canary reads the GIST while production reads SUPABASE | **Superseded by the broader fix** — the branch corrected one read site; main converts all six, makes the restore row-aware, and adds the surface-agreement check. |

- **Had the Aug 23 one been proposed, the wrong-store bug would have surfaced a day earlier** — and the false-alarm canary failure that fired self_heal *again* on Aug 24 would not have happened. That is the concrete cost of a gate that cannot pass.
- **Diff a branch against its MERGE-BASE, never against current main.** A naive diff listed 40+ files, because main had moved that far, and completely hid what each branch actually changed.
- All three deleted 2026-08-24 after verifying their content was in main. SHAs recorded in the commit message; leaving them would have made the new `/admin` card and the canary reminder cry wolf every day, which is exactly what those two were built to avoid.
- **⚠️ A `wc -l` of a FAILED command also returns 0.** The first read-back after deleting hit `Recv failure: No route to host` and would have been reported as "0 branches remain" — verify with an explicit `if out=$(…); then` so a network failure cannot masquerade as a clean result.

### 🔴 picks.json is the ONE file whose live store is the GIST, not the backend (Aug 24)
- `config_manager.save_picks()` and `load_picks()` **bypass `get_storage_backend()` entirely** and hit the Gist API with a hardcoded `https://api.github.com/gists/{id}` URL. So for this one file the Gist IS the live store; Supabase holds only a frozen copy from the Aug-19 migration that nothing ever updates.
- **I broke the canary with this on Aug 24.** Converting `_raw_picks()` from `_gist_all()` to `_store_read()` was correct for every OTHER file, and wrong for this one: it read Supabase's `_saved_date=2026-08-21` and reported stale picks while production was serving that day's correct 7 (GLD, NEAR, VTI, HCA, SCCO, `last_morning_run=2026-08-24T11:03`). A false alarm — and a canary failure fires self_heal.
- **The rule is sharper than "read the live store": READ THE STORE THE WRITER USED.** For every other file that is the backend. For `picks.json` it is the Gist, because the writer is hardcoded there.
- Readers audited: `evaluate_picks` and `synthetic_user` correctly use the Gist. **`scripts/input_audit.py` uses `cm._load_gist_file("picks.json")` → the BACKEND → the stale Supabase copy.** Pre-existing, and it is a manual diagnostic rather than a monitor, so it misreports rather than pages — but it is wrong and should follow the writer too.
- **Do NOT "fix" this by migrating `save_picks`/`load_picks` to the backend without a deliberate decision.** That is the morning delivery path, which this file already designates the highest-risk path in the app, and delivery is not idempotent. It also means picks.json will never migrate to Supabase — a real loose end, but one to close on purpose, not in passing.
- Guard: `tests/test_canary_reads_the_live_store.py` now uses a **reasoned allowlist** — a function may read `_gist_all()` only if it is listed AND its docstring explains why (>120 chars), because an unexplained allowlist is how a class re-opens quietly. Plus `test_picks_are_read_from_the_store_the_WRITER_uses`, which asserts the reader follows `save_picks`. All 3 mutations caught, including a new function quietly starting to read the Gist.

### 🔴 `input_audit`'s Gist probe was probing SUPABASE (fixed Aug 24)
- The row read `("GitHub Gist", p_gist, "CORE all storage", …)` but the probe called `cm._load_gist_file("picks.json")`, which resolves through `get_storage_backend()`. On production and CI — both Supabase — **it probed Supabase while the row said Gist**, so a green line said nothing about the Gist at all. Exactly the documented trap of probing Polygon's free reference endpoint and calling the paid options snapshot healthy.
- Compounded by picks.json being the one file whose live store IS the Gist, so it also read the frozen migration copy. Now a direct `api.github.com/gists` call: verified live, `_saved_date=2026-08-24` instead of Supabase's frozen `2026-08-21`.
- **The label was corrected too** — `"CORE picks.json + rollback copy"`. Saying "all storage" invited precisely the mistake the probe was making; a stale label is a bug in its own right.
- **⚠️ STILL MISSING: there is no Supabase row in `INPUTS` at all.** The primary store for everything except picks.json is not inventoried, which contradicts this file's own rule that a new external source gets a row. `scripts/verify_storage.py` and `canary.check_storage_surfaces` cover it, so it is watched — but the inventory is incomplete and says so nowhere.
- Guard: `tests/test_input_audit_probes.py` — scans the **AST**, not the source text, because the docstring explaining the fix names the very function it bans. That self-flagging trap appeared SEVEN times in one session; the durable answer is to tokenise or anchor on real code, never to grep prose. Also pins that every `INPUTS` row points at a probe that exists. 3 of 7 verified failing against the reverted code.

### ✅ Supabase is now inventoried — `input_audit` row added (Aug 24)
- The PRIMARY store had **no row at all**, while this file's own rule says every external source gets one. The Gist row was covering for it with the label "all storage" — which is precisely how a probe ended up testing Supabase while claiming to test the Gist.
- **`p_supabase` is a READ probe and says so.** RLS makes SELECT return FEWER ROWS, not an error, so a read probe **cannot** detect a write denial — that is exactly why the Aug-21 outage stayed invisible while schema checks passed. It reports reachability only and points at `scripts/verify_storage.py`, which does the real write round-trip. Claiming more would be the false pass this file exists to prevent.
- It reads BOTH table shapes — `read()` for documents and `read_all_users()` for per-user rows. Reading only one would miss the half that was denied.
- **A silent fallback reports DEAD, never ok.** Configured-but-resolved-to-Gist means construction failed and fell back — the split-brain that ran undetected for four days. `SUPABASE_*` unset reports DEAD too, with the reason, because a local shell genuinely runs on the Gist and saying "ok" would claim the primary store was verified when it was never contacted.
- **⚠️ Two guards initially PASSED against their own mutations**, both the same trap: `'"Supabase"' in src` matched a **commented-out** row, and `"return False" in body` matched the *other* branch's return. Fixed by importing the module and inspecting `INPUTS` for real, and by walking the AST to the specific `!= "supabase"` branch. **An assertion that matches text still present elsewhere is not a guard** — this is the recurring failure of the session and the reason to anchor on structure, not strings.

### 🔴 `.claude/settings.local.json` HOLDS LIVE SECRETS — never un-ignore it (Aug 24)
- **Claude Code stores the LITERAL command when you approve a `Bash(curl …)`.** So approving one curl that carries a secret **persists that secret to disk, permanently, in the permission allow list.** Found four in this repo's 257-entry list: the **cron-job.org** API key, the **Render** API key, `ghp_3MCR…`, and **`CRON_SECRET`**.
- **This repo is PUBLIC and the file was NOT gitignored**, while `Bash(git add *)` sat on the allow list — one `git add .` from publishing all four. Verified never tracked (0 commits), so nothing leaked. Now ignored, along with `.claude/*.bak-*`.
- **Rule: approve `-H "Authorization: Bearer $VAR"`, never a literal token** — then the stored approval is harmless. And never add `.claude/settings.local.json` to git, however convenient sharing the allow list looks.
- **Two allow entries were deleted as standing invitations**: `Bash(ls ~/.ssh/)` and `Bash(gh auth *)` — the latter is the wildcard behind the office-account switch. A broad allow outlives the task it was approved for.
- **⚠️ A backup of a secret file is a NEW exposure.** `settings.local.json.bak-*` was missed by an ignore pattern written for `settings.json.bak-*`. Worse, **`git check-ignore` said "ignored" while `git add -A --dry-run` still matched it** — the dry-run was right. **Verify with the dry-run, not `check-ignore` alone.**
- User-scope deny rules now refuse `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config/gh`, `~/.netrc`, `.gitconfig`, `git config --global/--system`, `security *` and `gh auth` mutations. **Verified by probe: `ls ~/.ssh/` is refused DESPITE its explicit allow — deny beats allow.** But `Bash()` rules match the command STRING, so this stops the accidental crossing, not a determined one; real enforcement is `sandbox.enabled`.

### Self-heal fixes are now MERGED FROM `/admin`, not from GitHub (owner's call, Aug 26)
- Owner: *"i dont want to merge through DM. dm is just a notification. can i manage everything from admin dashboard?"* The DM is a notification; the dashboard is the control plane. `POST /admin/selfheal/<path:branch>/<merge|discard>`.
- **🔴 The safety property that had to survive the redesign: a Merge button beside a ONE-LINE SUMMARY is a rubber stamp** — the exact defect the findings card had when it rendered raw function names at the owner. So `_build_selfheal_prs()` now carries the **full patch**, and the card renders it behind a `.fdet` disclosure. **Never reduce this card back to filenames.** Guard: `test_the_diff_itself_is_rendered_not_just_filenames`.
- **🔴 The branch allowlist is the load-bearing control, and it is SERVER-SIDE.** `<path:branch>` accepts slashes, so it also accepts `main` — without `startswith("auto/self-heal-")` the endpoint would merge or **DELETE any ref in the repo**. The UI only ever offers self-heal branches, but *a UI is not a permission check*. Verified by mutation: removing the guard fails the test.
- **Merging DEPLOYS.** main is what Render auto-deploys, so the button says `Merge & deploy` and the card says "Render deploys it to real users" — never a neutral "merge", which reads as a staging action.
- **A GitHub 403 must be LOUD (returns 502 + detail).** `GITHUB_TOKEN` dispatches workflows today, which *implies* merge scope but does not prove it — the Supabase RLS key passed every read probe while every write was denied. **The first real merge is the actual test.** Verified by mutation: returning `{ok:true}` on refusal fails the test.
- `discard` records the ref SHA **before** deleting and returns the restore command; the diff is capped (20 files × 4k chars) and **says when it truncated** — a silently partial diff beside a Merge button is worse than none.
- **⚠️ Newlines in this JS use `String.fromCharCode(10)`, never a backslash escape.** The admin JS lives in a Python triple-quoted string, so Python consumes `\n` and emits a REAL newline into a JS string literal — a syntax error that kills the whole script. Same family as the lone-surrogate emoji that 500'd the page and the `\25B8` octal that rendered `B8`. Reuse the existing `esc()` helper; diff content is arbitrary code and must be escaped.
- **An obsolete guard was DELETED, not relaxed**: `test_it_links_out_for_review_rather_than_merging_in_place` asserted the opposite of current intent. A test that contradicts intent is worse than no test — same call as the watchlist sparkline guard.

### The approve/deny loops — four gaps closed (Aug 26)
Audited both loops end to end after the self_heal gate outage. Loop A (self-heal) was sound; Loop B (engine findings) had a hole that made the whole approval mechanism silent.
- **🔴 PROPOSING A FIX REMOVED IT FROM THE NOTIFICATION PATH.** `_notify_new_act` filters on `status == "open"`, so the moment a finding became `awaiting_approval` it dropped out of the only channel that reaches the owner — **the one state that exists to ask them something was the one state that never asked.** That is why the Approve/Decline buttons went unseen until Aug 23. Fixed with `analyze_engine._notify_awaiting_approval`, tracked by its **OWN** key `proposed_notified_on` — sharing `notified_on` would silence the notice carrying the decision. A failed send does NOT mark it notified, or the ask vanishes.
- **`canary.check_findings_awaiting()`** is the standing reminder behind that one-shot DM (a missed notification is a decision lost). **MUST NEVER FAIL** — same structural reason as `check_selfheal_unmerged`: a canary failure triggers self_heal, which writes a branch, so a failing "you have decisions waiting" check manufactures work forever. Silent when nothing waits.
- **🔴 It shipped with a FALSE PASS and running it caught that, not its tests.** v1 called `get_finding_dispositions()`, which ends in `or {}` — an UNREADABLE store returned empty and the check reported a clean *"no decisions waiting"*, hiding pending approvals exactly when storage was broken. Now `get_storage_backend().read_strict(...)`, which raises on transport error and returns None only when the file genuinely never existed. **Rule restated: run a new canary check for REAL once; a check that has only run under a stub is how the weekly-relay check shipped with two NameErrors.**
- **`tests/…::TestMonitorNamesActuallyMatch`** — self_heal triggers on `workflow_run` by NAME. Rename a monitor and it silently stops firing forever, with no error anywhere. The test resolves every trigger name against the actual `name:` fields.
- **The DM now says whether a real PR exists.** `gh pr create` fails silently when the repo setting is off and the fallback is a compare LINK — no review thread, no checks, nothing in the PR list. `prkind=pr|compare` distinguishes them; reporting both as "proposed" is the same overstatement as `/health` asserting 200 while stale code served it.
- **⚠️ The self-flagging scan trap appeared for the EIGHTH time** — the test banning `get_finding_dispositions` tripped on the comment explaining its removal. It now TOKENISES (strips comments and strings) before scanning. **Any source scan whose subject is discussed in prose must tokenise; never grep prose.**
- Guards: 5 mutations verified failing (shared notify key, failed-send marking, reminder failing instead of reminding, a renamed monitor, and the swallowing reader).

### 🔴 A persistent failure produced ONE BRANCH PER RUN — self-heal now dedups (Sep 3)
- Branch names are `auto/self-heal-$(date +%s)`, unique by construction, and **nothing checked whether an unmerged branch already carried the same fix.** So any failure that is not promptly merged compounds: the deliberate `check_selfheal_demo` made **6 branches in 5 days**, and that is the GENTLE case — the canary runs 1×/day while **`synthetic_user` runs 8× a weekday** and `full_sweep` 3×, so a stuck failure there produces 8 near-identical branches *in a single day*, each with its own DM.
- **Dedup compares the FULL diff, hashed, and suppresses only an EXACT repeat.** Measured on the 6 real branches: four hashed identically (`789e176ffd0c`) while two differed **because they genuinely did more** — one added a CLAUDE.md note, one fixed a second real bug. **Matching on filenames would have swallowed both.** Both sides are measured from their own `git merge-base origin/main`, because main moves under old branches and a two-dot diff would include unrelated drift and never match.
- **The check runs BEFORE the push** — a duplicate creates no branch at all. Detecting it afterwards would leave exactly the litter this removes.
- **A duplicate sends NO Telegram message, deliberately.** The identical fix is already on a branch the owner was ALREADY DM'd about, and `canary.check_selfheal_unmerged` reminds daily. Messaging per run just moves the spam from branches to Telegram. The notifier now skips the curl entirely when `MSG` is empty — guard: `test_an_empty_message_is_never_curled`.
- **`check_selfheal_demo` did its job and must never have been left in the registry.** It fired once as intended, then went red on every later run for a check that asserts nothing about the app. **If a "fire once on purpose" demo check is added again, delete it in the SAME session it proves its point.**
- Guards: `TestDuplicateFixesAreNotReProposed` (7 tests). 3 mutations verified failing — comparing filenames instead of the full diff, sending a DM on a duplicate, and removing the empty-message guard.

### 🔴 RENDER NEVER RUNS agent.py — the last 16 spawn sites converted (Sep 3)
- **The OOM class, finally closed.** `morning` was relayed to GH Actions in Jul 2026 and `weekly` in Aug 2026, each after a live incident. **The other 16 of 19 trigger modes were left behind**, plus the `/admin` "run agent" button — all still doing `subprocess` on Render. A Render OOM alert on 2026-09-03 is what sent me looking.
- **Measured, not assumed: `import agent` alone costs ~121 MB** before a single unit of work — it pulls `screener`/`ai_analyzer`/`etf_screener`/`chart_generator` at module level, and with them pandas, numpy, yfinance, matplotlib, on top of the pandas copy gunicorn already holds. Every mode paid that, however trivial its actual job.
- **The failure mode is a SILENT MISS, not an error.** Render OOM-kills the run mid-flight, which sets `cron_last_<mode>` while never delivering, and the per-day guard then blocks the retry.
- **Both routes now `_relay_to_github(...)`**: the generic `/trigger/<mode>` and `webhook.admin_run_agent`. The admin button was the worse of the two — it fires whenever the owner clicks it, so an OOM there looks like "the dashboard killed the service" with no cron entry to correlate against.
- **⚠️ Two inputs had to be carried or the conversion would have been a silent regression**: `owner_only` (the local path set `OWNER_ONLY=1` via subprocess env; dropping it would **broadcast a manual test run to EVERY user**) and `mock_data` (losing it makes a button labelled *test* fire a REAL run — screeners, Claude, live sends). Both are now declared inputs on `daily_run.yml` AND passed through to `agent.py`'s env — a declared input that is never passed is a no-op, so the guard asserts both halves.
- Guards: `tests/test_no_local_agent_spawn.py`. **The spawn scan is AST-based, not grep** — the comments explaining this fix name `subprocess.Popen` and `agent.py`, so a text scan flags itself. That trap appeared for the NINTH and TENTH time while writing this, once inside the very file that warns about it. 3 mutations verified failing.

### ✅/❌ Two verdicts from the 2026-09-15 morning: the bot is fixed, the keep-warm is not

**✅ The synthetic `open` migration WORKS — first punctual buy in the job's history.**

    cron-job.org 8449904   12:00:12 UTC  http=204
    GitHub run             12:00:14 UTC  workflow_dispatch  --phase open
    [storage] Using SupabaseBackend.
    REAL APP @333.48 (target 368) · REAL DVA @189.64 (target 245)
    PAPER GOOGL/APP/DVA/XLM/UNG · watchlisted 5 · ZERO skips

Timestamp-matched dispatch → run, not inferred from a healthy status code. Seven picks handled an
hour after publication and **none breached its entry window**.
⚠️ **One run is not evidence.** At the historical ~10% breach rate, 7 picks would be expected to
yield ~0.7 breaches, so zero is unremarkable alone. It is CONSISTENT with the execution-lag
explanation, not proof. Watch the reachability denominator move over several days before treating
the entry_window findings as explained.

**❌ THE LAUNCH KEEP-WARM DOES NOT WORK — it MAINTAINS, it cannot ESTABLISH. Measured, not
inferred:**

    cron-job.org 7746621, every 15 min inside the window:
      12:00:16 http=503   12:45:07 http=503
      12:15:07 http=503   13:00:16 http=503
      12:30:12 http=503   13:15:08 http=503
    Render logs 10:45-13:20 UTC:  0 lines     (control window 08:00-08:30: 27 lines)

The job fires punctually; **Render's edge returns 503 in ~2 s and the instance never boots.** It
went cold at 08:07 UTC and stayed cold straight through the window opening at 11:00. This
reproduces the Sept 4-5 finding exactly, with a cleaner signature — a fast 503, not a timeout.
- **So enabling it bought nothing.** When it was switched on it was described as buying
  interactive responsiveness for a launch; on the evidence it cannot, because nothing wakes the
  instance first, and once a user has woken it they have already paid the ~45 s cold start.
- **It costs nothing either** — a 503 boots no instance, so the ~360 h/mo budgeted is not being
  spent. No budget harm, no benefit. **Do not quote that 360 h as real usage.**
- The lever that IS documented to work is `curl -m 30`, which boots the instance 2/2 where
  cron-job.org's client cannot. A GitHub Actions curl is the obvious home for it and a poor one:
  GH fires 1.6-6 h late, so it cannot hit 07:00 ET reliably. **Unsolved — do not bolt on a fix
  without deciding what actually guarantees the wake.**
- 🔑 The method that settled it: a CONTROL window (08:00-08:30, 27 lines) proved the log query
  works before reading 0 lines as silence, and the cron-job.org execution history separated
  "job did not fire" from "job fired and was refused". Those are different bugs.

### 🔴 The synthetic bot was BUYING 4-6 HOURS LATE — and that contaminated the findings (Sep 15)

Asked whether "Engine findings" works with the synthetic user active. The mechanism does: metrics
populate from live data (stop distances n=120, exit mix n=29, geometry n=29, ledger n=48),
dispositions persist, the card renders. **Its INPUT did not.**

    scheduled:  0 12 (open) + 0 14-20 (manage)  = 8 runs/weekday
    actual:     3 runs/weekday, never on the minute
    open ran:   Mon 09-14 17:53 UTC · Fri 09-11 16:04 UTC   (nominal 12:00)

**All 20 runs reported `success`, which is why nothing flagged it.** GitHub's scheduler was
dropping ~5 of 8 jobs a day and firing the rest hours late.

**🔑 Why this is a measurement bug, not just lateness.** `open` is the phase that BUYS. Running at
17:53 UTC means buying at **1:53 PM ET against an entry window published at 7 AM**. That does not
model a real user, so the `entry_window/*` ACT findings — including the 11.22% DOT breach — were
measuring **the bot's execution lag as much as the engine's levels**. It also explains why
reachability observations grew 98 → 99 in two days: since the Sep-13 obey-the-window fix the bot
correctly SKIPS out-of-window picks, and at 2 PM nearly everything is out of window.
**Re-read those five acknowledged findings in that light before treating them as engine defects.**
- **Fix: cron-job.org job `8449904`, 8:00 AM ET weekdays**, POSTing `workflow_dispatch` with
  `{"inputs":{"phase":"open"}}`. Same token, headers and endpoint shape as the other 19 — the
  Authorization header was COPIED from job 7726933 programmatically and never printed, so the
  rotation story stays "one token, N jobs".
- **ET-anchored at 8 AM deliberately**: it must stay one hour after the 7 AM ET delivery across
  DST. 8 AM ET is the SAME calendar day in UTC, so wdays do NOT shift — unlike the 23:00 ET
  prescreener, whose Mon-Fri landed Tue-Sat. `scripts/audit_cron_schedules.py` confirms no
  unacknowledged shift.
- **The `0 12` GitHub cron was REMOVED in the same change.** Leaving both means the bot opens
  TWICE a day — double positions, double cash drain, and a doubled denominator in every
  fill-derived metric. Same reasoning that keeps the morning relay off GitHub's scheduler.
  The `0 12` mapping stays in the PHASE RESOLVER (it reads `github.event.schedule`, the cron
  STRING) so a restored cron cannot silently run `manage`.
- **`manage` stays on GitHub** — it sells at target/stop, where lateness costs a little precision
  rather than corrupting a metric. It is still only firing ~3x/day against 7 scheduled; worth
  moving too if that precision starts mattering.
- ⚠️ **NOT verified by a TEST RUN, deliberately.** A cron-job.org test run IS a production run;
  firing `open` off-schedule would make the bot buy at the wrong hour — the exact defect being
  fixed. Verified instead by read-back, by `GET /actions/workflows/synthetic_user.yml` returning
  200 (URL typo check), and by the shape being byte-identical to 19 proven jobs. First real proof
  is tomorrow's 8 AM ET run; `canary.check_synthetic_user` already fails if no position carries
  today's date.
- Guard: `tests/test_synthetic_open_is_not_double_scheduled.py` (5 tests). ⚠️ Its dispatch-input
  assertion first read `"phase:" in text` — which **`nophase:` also satisfies**, so mutation 3
  passed against a renamed input. Now parses the YAML (`on` is the boolean `True` key under
  PyYAML). *An assertion that accepts the wrong answer is not a guard*, for the umpteenth time.

### The paper-trading routes are covered — 22 → 19 untested (Sep 15)

`tests/test_paper_routes.py` (17 tests) covers `paper_buy` / `paper_sell` / `paper_reset`. Chosen
because they MUTATE and because `paper_buy` has a history of defects a green suite never saw:
positions stored with `target_price=None` that could never sell, paper cash draining to $271 so
buys began failing with nothing stored, and `_live_price` resolving bare `BTC` to a $28
instrument. **8 of 8 mutations verified failing.**

What is pinned is the ROUTE's contract, not paper_trader's internals:
- **stop_loss / target_price are FORWARDED.** Dropping them is precisely how a position becomes
  unsellable, and this route is the mini-app's only way in.
- **All three are IDOR-tested** (parametrised): the authenticated chat_id is used, never one in
  the body.
- **A business rejection is a 200 with `ok:false`, never a 500** — insufficient cash and "no open
  position" are outcomes the mini-app renders.
- Junk levels degrade to `None`, never to `0.0`, which would read as a real level at zero.
- A missing `shares` on SELL means ALL, not 1.

**🔑 The subtle one, and the reason this was worth doing: the route infers success from
`not msg.startswith("❌")`, while `paper_sell` embeds `"✅" if gain >= 0 else "❌"` in the body of
that same message.** It is correct today *only* because the success template leads with `📄`.
Reorder that template so the emoji leads and **every sale at a loss starts reporting as a failure
to the user while actually having gone through**. `TestALosingSaleStillSucceeds` drives the REAL
paper_trader (buy at 100 via a patched `_live_price`, sell at 50) rather than a stub, so it breaks
if anyone touches the template. Mutating the route to `"❌" not in msg` fails it, which is what
proves the test is not vacuous.
- ⚠️ All 17 passed on the first run. This file's rule — *a new test passing immediately is a
  reason to mutation-check it, not to move on* — is why all eight mutations were run; two Aug-19
  tests were vacuous in exactly that situation.
- Remaining 19 untested routes are read-only market data (`analyst_ratings`, `markets`,
  `volume_spikes`, `sparkline`) plus the admin OAuth dance. `/admin/fix_ticker` and
  `/api/miniapp/update_exclusions` are the only mutators left.

### Route coverage re-measured — 30 of 86 untested, now 22 (Sep 15)

Re-measured the Aug-19 figure by ROUTE (the name-based heuristic undercounts Flask handlers,
which are exercised through URLs). **30 of 86 had no test hitting their path — barely moved from
33 of 84**: two routes added, three covered, in four weeks.
- **The count is not the finding. 11 of the 30 MUTATE state**, and this suite is the only gate
  between a self-heal fix and real users. A GET that renders a number wrong is a bug; a mutation
  that runs as the wrong user, or half-runs, changes data nobody can restore.
- Covered the four with the widest blast radius — `tests/test_admin_mutations.py`, 13 tests,
  **30 → 22 untested**. All 4 mutations verified failing:

        /admin/broadcast            messages EVERY allowed user, no undo
        /admin/user/<id>/approve    must grant access AND clear the pending row
        /admin/user/<id>/ban|unban  must revoke, and must RESTORE on unban
        /api/miniapp/unlog_bought   deletes a position — and is the IDOR surface

- **The load-bearing test is the IDOR one.** `unlog_bought` acts on a chat_id, so it pins that a
  body naming somebody else cannot steer the delete. Testing that needs `webhook._miniapp_auth`
  patched — the conftest bypass makes the request param *be* the auth, so without patching, the
  authenticated id and the client-supplied one are the same value and the test proves nothing.
- Two half-fix properties worth having pinned, both of which a careless edit reintroduces:
  approve that grants access but leaves the pending row (somebody waits ten days for access they
  already have), and unban that clears the flag without re-adding to the allowlist (unbanned and
  still locked out).
- ⚠️ **The measurement OVER-counts coverage, so 22 is a FLOOR.** Matching is on the static prefix
  before `<param>`, so one test mentioning `/admin/user` would mark all six sibling routes as
  covered. Read it as "at least 22 untested".
- ⚠️ A missing-ticker test first returned **403, not 400**, because an arbitrary `chat_id` fails
  the bypass. It would have passed a sloppy `!= 200` assertion for entirely the wrong reason —
  **assert the exact status a branch produces, not merely that it failed.**
- Remaining 22 are mostly read-only market data (`analyst_ratings`, `markets`, `volume_spikes`)
  plus the OAuth dance and the three paper-trading POSTs. **Paper trading is the next-best target**
  if this is picked up again: it mutates, and `paper_buy` has a history of silent defects.

### 🔴 THE APP PROMISED A DELIVERY HOUR IT DOES NOT KEEP (Sep 15)

Looking at "the product claim", the OUTCOME copy was already clean — onboarding describes
mechanism, both surfaces render vs-SPY, the footer says "Not financial advice". The defect was a
promise about TIME: the repo told users **both** hours at once. Seven files said 7 AM ET, **five
said 8 AM ET**, including the two that matter most:

    cmd_settings.py    the ONBOARDING card — the first thing a new user reads
    docs/index.html    the PUBLIC LANDING PAGE — "Every morning at 8:00 AM ET" (x2)
    cmd_market.py      "Check back after 8 AM ET" (x2)
    agent.py           the briefing label + the module docstring
    config_manager.py  the cache-age comment (its arithmetic was an hour out too)

**The rule was already in this file** — *"All user-facing strings must say 7 AM ET — never 8 AM
ET"* — and nothing enforced it, so it drifted for months. A user told 8:00 who gets picks at 7:00
has been handed a promise the app does not keep, in the same breath as the levels and alerts it
does. **That is the same class of trust defect as a fill outside the published entry window**,
which this project already treats as an ACT finding.
- **7 is correct year-round, and the mechanism is the reason: the morning trigger is cron-job.org
  job 7726933, `hours=[7] America/New_York` — ET-ANCHORED, therefore DST-safe** (11:00 UTC under
  EDT, 12:00 under EST). **`0 11 * * 1-5` in `daily_run.yml` is only a run-mode RESOLVER mapping,
  NOT an active `on.schedule` entry** — verified against the schedule block. If it ever became
  one, delivery would slide to 6:00 AM ET every winter and every string here would be wrong for
  four months. A test pins that it stays inactive.
- Guard: `tests/test_delivery_time_claim.py` (6 tests). It asserts the wrong hour is ABSENT **and
  the right one is PRESENT** on both pitch surfaces — absence alone would pass on a page that
  stopped saying when picks arrive at all. 3 mutations verified failing.
- ⚠️ The banned literal is built as `str(DELIVERY_HOUR_ET + 1)` so it never appears in the test
  file. The self-flagging trap has bitten this repo a dozen times; CONSTRUCTING the pattern is
  cheaper than tokenising the prose afterwards.
- 🔎 Method note: the outcome-claim audit came back clean and it would have been easy to stop
  there and report "nothing to fix". Reading the actual onboarding and landing-page STRINGS, rather
  than grepping for claim-shaped words, is what surfaced this.

### `/admin` now stops polling when nobody is LOOKING, not merely when hidden (Sep 15)

`document.hidden` closed the forgotten-background-tab case. It does **not** close the one that
actually happened, measured the same night: `/admin` left open and **VISIBLE** on a second
monitor, polling once a minute for **4.5 hours unbroken** (30 requests per 30-min block) —
straight through the hours the new keep-warm window deliberately leaves cold.

    22:00-23:00 UTC  window OPEN    4 cron-job pings at :00 :15 :30 :45   ← keep-warm works
    23:00-03:30 UTC  window CLOSED  0 pings, but 30 /admin/data per 30min ← the tab

**Sustained that is ~744 h/mo against a 750 h ACCOUNT cap shared with three other apps** — the
condition that suspended QuizMania in August. **Slowing the poll cannot fix it**: any request
inside Render's ~15-min idle timer resets it, so only STOPPING lets the service sleep.
- Now: `_tick()` returns early when `Date.now() - _lastActive > IDLE_MS` (30 min). Activity
  (`mousemove keydown click scroll touchstart wheel`, all `{passive:true}`) refreshes the stamp
  and resumes.
- **🔑 A paused poll ANNOUNCES itself** — `#ts` reads `Paused (idle) — last updated HH:MM:SS`.
  Freezing silently would leave a stale dashboard that looks live, the same failure as an empty
  card that does not say it is empty, or a bad date rendering as a number.
- **`_wake` MUST clear `_paused`.** Found by mutation: leaving it set lets the dashboard resume
  but never announce a LATER pause — it then freezes silently, which is precisely what the
  announcement exists to prevent. Guarded by `test_a_second_idle_period_announces_itself_again`.
- **An always-true branch was DELETED rather than tested around.** `_wake` originally re-checked
  `Date.now()-_lastLoad>60000` before refetching, but reaching that line means we were paused,
  i.e. already ≥30 min stale — the condition can never be false. A mutation that broke it changed
  no observable, which is the tell. Same call as the unreachable `position_sizer` guard: do not
  contort a test to cover dead logic.
- Guards: `TestThePollStopsWhenNobodyIsLooking` (6 tests) drives the SERVED JS under node with
  `Date.now` stubbed, so idleness is FORCED rather than waited for — the discipline the clock
  tests use. 6 of 6 mutations verified failing, including the hidden-tab non-regression.
- ⚠️ This does NOT make an open tab free. It makes an *unattended* one free. A dashboard actively
  in use still holds the instance up, correctly.

### 🟡 LAUNCH KEEP-WARM IS ON — 7am-7pm ET, and it MUST be turned off after (Sep 14)

Owner's call for the friends/group launch. The service is on Render FREE and sleeps, so the
**first person to tap a share link after an idle gap waits ~45 s or gets no reply** — the bot
webhook and the mini-app both land on Render. That is the single worst thing a new user can meet.

**What was changed — cron-job.org job `7746621` (`StockPulz-keepalive`, GET /health):**

    enabled : false -> TRUE
    schedule: hours [-1] (EVERY HOUR, 24/7)  ->  [7..18] America/New_York
              minutes :00/:15/:30/:45, every day
    cost    : 12 h/day -> 360 h/mo for stock-agent
    account : 60 Paywise + 49 PriceDrop + 1 QuizMania + 360 = ~470 h/mo
              63% of the 750 h cap, ~280 h headroom

- **🚨 NARROWING AND ENABLING MUST BE ONE PATCH.** The job was still on `hours: [-1]` from its
  24/7 era, so flipping `enabled` alone would have cost **~744 h/mo — 99% of the cap shared with
  three other apps**, which is the exact trap this file lists under "three re-enable instructions
  are now live and all three are traps". Verified by READ-BACK, not by the HTTP 200.
- **The in-process `KEEPALIVE_ENABLED` was deliberately NOT touched.** `KEEPWARM_HOURS_ET`
  defaults to ALL 24 HOURS, so setting the flag without also narrowing it is the same disaster by
  another route — and the two live on separate lines, which is how a hurried reader takes only the
  first. The external pinger is sufficient and is the one that measurably works.
- **ET-anchored on purpose** so the window cannot drift against the 7 AM ET morning delivery at a
  DST change. Safe here despite today's prescreener bug: that was a WEEKDAY shift, and this job
  runs every day (`wdays: [-1]`), so there is no weekday to shift.
- **`/health` is in `_TRAFFIC_SKIP_PREFIXES`**, so 48 pings/day cannot pollute the traffic-by-hour
  measurement. Do not remove that exclusion while this is running.

**✅ VERIFIED REACHING THE APP**: `18:45:09 UTC  ua=Mozilla/4.0 (compatible; cron-job.org; ...)`
in the Render access log, inside the window.

**⚠️ WHAT IS NOT YET VERIFIED, and it is the load-bearing half.** This file records that
cron-job.org's client gets REFUSED by Render's edge in ~500 ms against a SLEEPING instance
(dozens of observations, Sept 4-5), while a `curl -m 30` boots it 2/2. If that still holds, the
window can **MAINTAIN** warmth but cannot **ESTABLISH** it — so the 07:00 ET ping would bounce and
the service would stay cold until a real user wakes it. The service was already warm when the
ping above landed, so that observation proves maintenance only.
🔎 **The test is tomorrow's 07:00-07:30 ET window**: if `/health` 200s appear before any user
traffic, it establishes; if the first hit of the day is a user or the canary, it does not.
Even in the bad case the window is still worth it — ONE user eats a cold start per day instead of
one per idle gap — but **do not describe it as "no cold starts" until that is measured.**

### The win-rate gate is CORRECT and currently DORMANT — verified on the live store (Sep 14)

`_MIN_WIN_RATE_N = 30` was raised on 09-13 and verified against synthetic fixtures. Driving it
against the REAL store (`scripts/show_perf_bar.py`, dispatched on CI so it resolves to
**SupabaseBackend**, not the laptop's Gist) says it changes nothing today:

    8602468968   0 closed trades
    658547949    0 closed trades
    get_recent_stats -> None   -> the morning message renders NO performance bar at all
    build_community_stats -> None -> /community renders its empty state

- **The binding floor is `_MIN_RECENT_TRADES = 5`, not the new 30.** Both real users have zero
  closed trades, so the bar is absent rather than gated. The new floor only starts doing work once
  a real user closes 5+ trades: counts, median and vs-SPY appear, and the PERCENTAGE stays hidden
  until 30. **Do not describe the 30 floor as currently protecting anything.**
- **⚠️ The leak assertion in that script did NOT run.** It lives in the branch that needs stats,
  and there are none — so production has never exercised it. The synthetic-fixture tests
  (`tests/test_win_rate_honesty_gate.py`, both n=6 and n=40 rendered) are the only coverage that
  has actually executed. Say "dormant", not "verified in production".
- **The `0 synthetic, excluded` column is NOT evidence `human_trades()` ran.** The synthetic
  account is not in `get_allowed_users()`, so it never enters the recipient list at all — exactly
  as `agent.py` does it. The filter is a second line of defence here, not the one doing the work.
- **Consequence for a launch, stated plainly: a new user sees no track record, because there is
  none.** That is honest and correct. It is also the thing a "how has this performed?" question
  will hit first.
- `scripts/show_perf_bar.py` + `.github/workflows/show_perf_bar.yml` are a MANUAL read-only
  diagnostic (the `input_audit.py` family). It drives the REAL renderer rather than
  re-implementing the bar — a re-implementation can agree with itself while disagreeing with
  production — and it prints the backend it resolved to, because a laptop run reads the rollback
  copy. `TELEGRAM_BOT_TOKEN` is deliberately not passed, so it cannot send even by accident.

### 🔴 MONDAY NEVER HAD A PUNCTUAL PRESCREENER — an ET weekday lands on a UTC day (Sep 14)

`StockPulz-prescreener` (cron-job.org job **7727066**) was `23:00 America/New_York,
wdays Mon-Fri`. **cron-job.org evaluates the weekday in the JOB'S OWN timezone**, so those five
local nights land at 03:00 UTC on **Tue-Sat**:

    Sun 23:00 ET -> Mon 03:00 UTC    NEVER FIRED (Sunday is not in Mon-Fri)
    Fri 23:00 ET -> Sat 03:00 UTC    fired, and Saturday screens no stocks

**Measured across 8 consecutive Mondays (2026-07-27 → 09-14): ZERO 03:00 dispatches.** Every
Monday's screener cache came only from GitHub's own cron, which runs 1.6-6 h late — and twice
(07-27, 08-03) it landed at **10:49 against the 11:00 UTC morning run, an 11-minute margin** on
the path this file calls the highest-risk in the app. A slightly later GitHub queue and Monday
does a full live 600-ticker screen, ~10 min of delay on delivery.
- **Fix: `wdays [1,2,3,4,5]` → `[0,1,2,3,4]`** (Sun-Thu ET), verified by READ-BACK, not by the
  `HTTP 200`. Now lands Mon-Fri UTC; the wasted Saturday run is gone. First Monday coverage in
  the job's history is 2026-09-21.
- **DST-safe, and that is why it stays ET-anchored**: 23:00 ET is 03:00 UTC under EDT and 04:00
  under EST — always the NEXT calendar day, so the weekday mapping holds year-round.
- **🚨 DO NOT CUT A GITHUB PRESCREENER CRON.** That was the plan I proposed before measuring, and
  it was exactly backwards: the GH crons are the ONLY reason Monday ever had a cache. They become
  a genuine backup now rather than the sole Monday cover. Revisit only after
  `morning.cache_hit_rate` shows a stable rate across several Mondays — it had **4/5** mornings
  recorded on 09-14, so it cannot yet judge anything.
- **⚠️ The ~33% cache-miss figure quoted elsewhere in this file is PRE-MIGRATION** (Aug 27-Sep 4)
  and does not describe the current trigger set. Do not cite it as current.

**Guard: `scripts/audit_cron_schedules.py` + `tests/test_cron_schedule_audit.py` (10 tests).**
- It checks a SELF-MAINTAINING property — *does a job's local weekday set differ from the UTC set
  it lands on* — rather than a hand-written map of what all 19 jobs are for, which would rot the
  first time a schedule moved. Deliberate shifts go in `ACKNOWLEDGED` with a **≥120-char reason**,
  the reasoned-allowlist pattern from `test_canary_reads_the_live_store.py`.
- Silent on UTC-scheduled jobs (17 of them) and on `morning` (07:00 ET → 11:00 UTC, same day), so
  it does not cry wolf on a healthy fleet.
- Manual, like `input_audit.py` — it needs `CRONJOB_API_KEY`, which is not a CI secret.
- 3 mutations verified failing: no acknowledgement (live audit exits 1 naming the job), a token
  reason (2 tests + the audit), and a broken tz replay (6 tests).

**🔴 METHOD — my first scan produced FOUR FALSE POSITIVES and I nearly acted on them.** It flagged
`eod_summary`, `pre_earnings`, `macro_alert` and `friday_wrap` by assuming every job was
ET-scheduled and testing `hour >= 20`. **They are scheduled in UTC**, so nothing shifts. The tell
was `eod_summary`'s `lastExecution` at 20:15 UTC, which is impossible for a 20:00 **ET** job.
**Read each job's OWN timezone, and VALIDATE the prediction against `lastExecution` before
believing a scan.** Only one job was ever affected.
🔎 Two mutations of this guard also reported success while actually producing a **SyntaxError** —
a broken file exits non-zero for free. **A mutation must PARSE, or it proves nothing**; the
harness now `ast.parse`s and imports the mutant before running anything.

### ✅ ACCOUNT-WIDE FREE HOURS RE-MEASURED — ~150 h/mo of 750, 20% (Sep 14)

**All four web services are on FREE**, so all four draw on the shared 750 h/month pool. Every
instance-hour figure earlier in this file is from August, when three of them were on Starter, and
describes an account that no longer exists. **Re-read plans from `GET /v1/services` before doing
this arithmetic; do not trust a number in a doc.**

    service      wakes/7d   billed h/7d   h/month   note
    Paywise           46        14.1          60
    PriceDrop         21        11.4          49
    QuizMania          1         0.3           1    4 log lines all week
    stock-agent       11         9.4          40    TYPICAL days only (see below)
    ------------------------------------------------------------------
    ACCOUNT                                  ~150   of 750 (20%), ~600 h headroom

- **🔴 METHOD — "hours containing a log line" OVERSTATES by 3-4x and I published that first.**
  A 2-minute wake inside an hour counts as a full hour, so stock-agent read **31 h/168 → 133 h/mo**
  on the first pass and **22 h → 94 h/mo** when re-done properly. Render bills wall-clock RUNNING
  time, so the honest unit is the **wake EPISODE**: cluster log timestamps, split on a gap > 15 min
  (the spin-down threshold), bill each episode as `span + 15 min idle + ~45 s boot`.
  ⚠️ It still UNDERCOUNTS an instance awake but logging nothing. gunicorn logs every request, so
  the error is small — but say "estimate", never "usage".
- **🚨 THE 750 h METER ITSELF IS NOT READABLE FROM A SESSION** — it is dashboard-only, as this file
  already records. Everything above is a MODEL of it built from logs. **Never present it as a
  reading**; ask the owner for the real `X / 750`.
- **🔴 Sep 14 was 13.3 h on its own — MY OWN SESSION, against 1.0-1.9 h on every other day.**
  Six deploys, health polling, and an open `/admin` tab whose 60 s poll held the instance awake in
  just **2 wake episodes** all day. That is the poll defect measuring itself: a normal day wakes
  2-4 times for about an hour total. **An agent session is itself a load on the free pool — do not
  fold a working day into a baseline.** The typical-day rate is what the table quotes.
- **QuizMania draws ~nothing now** (4 log lines in 7 days, `autoDeploy: no`). It was suspended and
  resumed within 25 minutes on 2026-09-04 (`service_suspended` 20:00:34 → `service_resumed`
  20:25:04). It exhausted the pool in August; it is not the pressure today. **Do not assume the
  August story still holds.**
- **Consequence: there is no budget pressure, and the keep-alive still should NOT be restored.**
  600 h of headroom is not permission — a 24/7 warm instance is ~744 h/mo by itself, which
  exceeds the ENTIRE remaining pool for one service. Sleeping stays correct.

### ✅ RENDER LOGS ARE READABLE NOW — and they held three live defects (Sep 14)

- **`RENDER_API_KEY` + `RENDER_SERVICE_ID` + `RENDER_OWNER_ID` are in `.env`.** Three places in
  this file said "there is still no RENDER_API_KEY"; all corrected. `GET /v1/logs?ownerId=&resource=`
  works, `/v1/services/<id>/events` shows deploys, `/v1/services` lists plans.
  ⚠️ **Retention is ~7 days.** Anything older (the Aug-15 zero-alerts Saturday, the Aug-23 Gist
  split-brain cause) is permanently unconfirmable. Do not reopen those hoping to settle them.
  🔑 **A time-window query that returns zero can mean the parameter was rejected.** My first
  sweep read "0 lines" for five straight days and I nearly reported an outage; a CONTROL probe on
  a window known to hold data returned 42 lines and proved the zeros were real silence. **Always
  run the control before reading an absence.** Same for the per-hour sweep: it hit rate limits and
  printed errors that looked exactly like "asleep" until they were marked distinctly.

**What the logs SAY, measured 2026-09-14:**

    no OOM anywhere in 7 days      the Sep 3 conversion (d579cb7) holds
    zero /trigger/* requests       CORRECT -- all 19 cron jobs POST GitHub directly now
    awake 31 h of 168 (~133 h/mo)  2-3 short wakes on a quiet day; it sleeps as designed
    cold start ~45 s               16:30:33 gunicorn start -> 16:31:18 first 200
    4x commit_ignored              the skip-render tag works

- 🚨 **ZERO `/trigger/*` TRAFFIC IS THE HEALTHY STATE — do not read it as a dead scheduler.**
  `daily_run.yml`'s header still describes the old "cron-job.org -> Render /trigger/<mode>" relay,
  which has been false since the Sep 5 migration. Verify against cron-job.org's job list (all 19
  enabled, `lastStatus=1`), never against Render's access log.

**🔴 Defect 1 — every boot printed a false plan and the WRONG instruction.**
`webhook.py` logged *"Keep-alive DISABLED — Starter plan never idles… Set KEEPALIVE_ENABLED=1 if
this service is ever moved to the Free plan."* It HAS been on Free since 2026-09-02, it DOES
sleep (31 h/168 measured), and this file says explicitly **DO NOT restore the keep-alive**. So the
operational log asserted a false fact and recommended the one action the decision forbids.
`.env.example`'s copy of the same line was fixed 09-06; this one was missed.
🔑 **A stale operational message is a defect, not cosmetics** — this exact belief is what this
file already blames for making the Sept 5 outage unreadable. **When a plan/tier changes, grep for
every place that ASSERTS it, including log strings — not just the code that branches on it.**

**🔴 Defect 2 — the comment warning against backslash escapes CONTAINED one.**
`/* …never a CSS \ escape… */` inside the admin HTML string emitted
`DeprecationWarning: invalid escape sequence` on **every boot**. Harmless today; a **SyntaxError**
in a future Python, i.e. the app stops importing. The self-flagging trap, now in production
source rather than a test scan. Rewritten to carry no backslash at all.
🔎 **Two guards were needed, and mutation is what proved it.** The compile-warning scan catches
`\ ` but is BLIND to the historical `content:'\25B8'` bug — **`\25` is a perfectly VALID Python
octal escape**, so it warns about nothing and silently renders the literal text `B8`. The second
guard asserts **no control character survives into the parsed admin string**. A blanket backslash
ban is wrong: 152 of them are the correct doubled `\\'` form.

**🔴 Defect 3 — `/admin` polled `/admin/data` every 60 s unconditionally.**
Visible in the log as unbroken 60 s ticks for as long as a tab was open. On Render Free that
defeats the 15-min idle timer outright, so **one forgotten tab pins the instance awake ~744 h/mo
against a 750 h ACCOUNT pool shared with three other apps** — and, worse, **it MASKS every sleep
bug**, because nothing can go cold while it polls. This file already recorded the hazard on
Sep 4; the poll was never changed.
- Now `setInterval` runs `_tick`, which returns early on `document.hidden`.
- **A paused poll must not become stale data**: `visibilitychange` refreshes immediately on
  return, but only when the data is already older than one cycle — without that age check, every
  alt-tab is a fetch, which is worse than the 60 s poll it replaced.
- Guard: `tests/test_admin_poll_and_stale_plan.py` **DRIVES the served JS under node** with a
  stubbed `document`/`setInterval`, rather than scanning for a string — a source scan is what let
  the whole page 500 for 40 minutes with twenty green tests. 6 of 6 mutations verified failing.
- ⚠️ **My mutation VERIFIER was wrong twice before the mutations were.** It asserted the search
  string was gone, but two mutants legitimately KEEP it (prepending text). Both reported
  "PATCH DID NOT LAND" on patches that had landed perfectly. **Assert the MUTANT is present, not
  that the target is absent.**
- ⚠️ The self-flagging trap AGAIN (twelfth): the scan for "Starter" in the keep-alive branch hit
  the function's own docstring, which legitimately explains that "a service that never idles costs
  ~744 h/month". Anchored on the branch BODY, never the prose around it.

### `/admin` was never cold — its data endpoint was SERIAL (Sep 13)
- Owner: *"why this is not warmed up?"* **The server was warm the whole time** — Starter never idles, and unsandboxed `/health` answers in 0.12–0.23 s (DNS 4 ms, TLS 33 ms). The wait was `/admin/data`: ~10 distinct storage files fetched **one after another**, ~100 ms each from Render's region, on every open after the 20 s read cache expired. `/admin` itself is a static string; the JS fetch behind it is what you wait on.
- **🔴 The fix I first proposed was WRONG, and checking before building is what caught it.** "Memoize reads per request" duplicates `config_manager._gist_read_cache` (20 s, process-wide, invalidated by all four write paths) — duplicate reads inside one request were never the cost. Read the funnel before adding a cache in front of it.
- **Fix: `webhook._prefetch_admin_reads()`** warms the existing cache for every file in `_ADMIN_PREFETCH` **concurrently** (ThreadPoolExecutor), so the builders hit memory. No builder signature changes. **Must run AFTER `mark_feedback_read()`** — that write invalidates `feedback.json`, and prefetching first would cache the pre-write copy. Each fetch is isolated so one failing file cannot take the dashboard down.
- **The guard that matters: `test_every_file_admin_data_reads_is_in_the_prefetch_set`** wraps the funnel during a real `/admin/data` call and diffs against the tuple — a new builder reading a new file FAILS instead of silently reintroducing a serial round trip. 3 mutations verified failing (call removed, a file dropped, made serial).
- **🔴 Measurement traps, three in one hour:** (1) sandboxed `curl` showed 4–5 s first hits that were MY PROXY's DNS/TLS on `*.onrender.com` — already recorded, still cost three tool calls; **any Render latency claim is measured UNSANDBOXED first.** (2) My instrumentation counted 21 funnel calls, then a second layer counted 0 — because **conftest's autouse fixture REPLACES `_load_gist_file` with an in-memory store**, so the harness cannot time backend round trips at all; it can only count funnel calls. Two instruments disagreeing means the instrument is wrong, not the code. (3) An "idle threshold" experiment (5/20/45/75 s gaps, all fast) is what disproved the cold-server story — **falsify the hypothesis before measuring the cause.**
- **Separate finding, fixed in the same commit: the daily `analysis: refresh engine findings` commit REDEPLOYED the web service every night** at ~00:00 UTC for a markdown-only change the service never reads. Now `[skip render]` — Render-specific, GitHub Actions still run. Guard: `TestDocsOnlyCommitsDoNotRedeploy`, incl. that `[skip ci]` is NOT used (it would silence the test workflow too).
- **🔴 THE FIX SKIPPED ITS OWN DEPLOY.** The commit that ADDED `[skip render]` to the analysis job also *described* it — its body said "Now [skip render]." — and **Render scans the whole message**, so `ea21ca2` never deployed and `/health` sat on the previous commit for 200 s while I polled. Needed an empty trigger commit (`5cde59a`, same tree) to ship it. **Rule: the skip tag must never appear literally in a commit message unless you mean it — describe it as "the skip-render tag", never by its exact text.** The same applies to `[skip ci]`. (This docs-only commit carries the tag ON PURPOSE: CLAUDE.md is never read by the service, and a redeploy for it is the waste the tag exists to prevent.)

### 🔴 THE LAST STAGE IS MEASURED: Claude's SELECTION adds no detectable value (Sep 13)
The pick ledger cleared the honesty gate (n=48 matured; 46 picked vs 41 runners-up scored, 30-day horizon, `mtm_pct` — the one basis fair to controls, which carry no levels):

| | n | mean | sd |
|---|---|---|---|
| picked | 46 | **−0.01%** | 10.2 |
| not picked (runners-up) | 41 | **+4.73%** | 24.8 |

**Difference −4.74 pts, 95% CI [−12.89, +3.41], z = −1.14.** The interval includes zero — **not conclusive alone**. On alpha vs SPY: −5.51 pts, CI [−13.65, +2.63]. The controls' SD is 2.4× the picks' — a few big runner-up winners drive the gap, so read the *direction*, not the magnitude.
- **What IS established: all four stages of the engine are now measured and none shows a detectable edge** — ST ranking −1.6 (n=510), LT ranking −2.2 (n=90), eligible pool vs SPY −3.6, selection −4.74. Each is individually within noise; all four point the same way. Win rate 43.5% (CI 30–58%), 43.5% of picks beat SPY. **"These picks beat the market" is not a claim the evidence supports, at any stage.** That was written on Aug 24 as three-for-three; it is now four-for-four.
- **Do not tune anything on this** — n≈45/side cannot separate a real 3-point edge from noise, and the report says so. What it CAN say is that no stage has shown value yet, which is a reason to reconsider the product claim, not to move weights.
- **🔴 `--report-only` is NOT silent — it SENT a Telegram report.** It gates the ledger WRITE (`if not args.report_only`) but not the SEND; `--quiet` is the silencer. I sourced `.env` for the Gist creds, which also handed it the bot token, and the owner got a duplicate of Saturday's report. **"Read-only" ≠ "side-effect-free": before running any script with `.env` sourced, `unset TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID` unless a send is the point.** Same family as the monkeypatch that wrote to the live gist.
- **Local gotcha: `evaluate_picks.py` reads `GIST_ID`/`GH_GIST_TOKEN` from the environment and does NOT `load_dotenv`** — run bare, it reports `ledger=0 rows` and *"No picks have matured yet"*. **That is a READ FAILURE, not an empty ledger** (the wrong-store trap, fifth time). The ledger genuinely lives on the Gist, so `set -a; . ./.env; set +a` with `SUPABASE_*` unset IS the right store here.

### 🔴 CI has been RED since Sep 7 — the merge gate is dead again, same class as Aug 24 (found Sep 13)
- `tests/test_selfheal_triage.py` (added Sep 6) has a module-level `import yaml`; **`pyyaml` is not in `requirements.txt`**. `test.yml` runs plain `pytest tests/ -q` with no `--continue-on-collection-errors`, so ONE unresolvable top-level import aborts collection of the WHOLE suite. **Eight consecutive red Tests runs (Sep 7–14), including every commit of Sep 13 — local "2061 passed" runs meant nothing on CI**, and self_heal's gate (same command) could not pass. Aug 24 was a missing test RUNNER; this is a missing test DEPENDENCY.
- **self-heal diagnosed it correctly on Sep 7 (`auto/self-heal-1788709064`): adds `pyyaml>=6.0` + `tests/test_no_missing_test_deps.py`, an AST scan that every test module's top-level imports are importable.** It sat unmerged for 7 days. Diagnosis right, delivery failed — now **10 of 10** across three incidents. **Merge it from `/admin`; CI going green is the verification.**
- **Rule: a test file's top-level `import X` requires `X` in `requirements.txt` in the SAME commit** — or import it function-locally, which only fails that one test instead of aborting collection. **A green local suite is not a green CI suite; check the Tests workflow before believing a run.**

### 🔴 The bot now OBEYS the entry window it publishes — and a skip is an OBSERVATION (Sep 13)
- **The defect**: 10 of 98 fills breached the published window, up to **11.22% (DOT 2026-09-08)** and **8.98% (NVDA 2026-08-27)**. The message says *"enter within X% — skip if above $Y"*, so the bot modelled a user who IGNORES the instruction, and every one of those fills is a pick a real obedient user would not have owned.
- **🔴 The finding's OWN suggested fix was wrong, and checking the data is what showed it.** It proposed widening `formatters.entry_window_pct` "to match measured reality". DOT is in the canonical crypto map, so this is not the bare-symbol pricing bug — an 11% overnight crypto move and an earnings gap are REAL. Widening would legitimise the bad fill and quietly weaken the promise. **`scripts/synthetic_user._entry_breach()` obeys the rule instead.** *A worklist item is a hypothesis, not an instruction* — the same call as the flat stop-tightness threshold.
- **Only ABOVE breaches** (a cheaper fill is a better one) and an **unusable entry returns None** — unmeasurable is never a violation, and treating it as one would STARVE the bot, which is indistinguishable from a quiet market. Imports the ONE window definition; a re-hardcoded `2`/`3` fails a test.
- **🔴 THE HALF THAT IS EASY TO MISS: simply not buying would have BLINDED the metric that found this.** `actionability` measures reachability from the bot's FILLS, so obeying the rule makes the breach rate fall toward 0% while nothing improved — the exact flattering-direction failure that let a closed position erase the worst breach on record (COHR 15%→8.7%; *"a metric about a PROMISE must not get quieter"*). So every skip is **persisted to `synthetic_state_*.json` and counted by `entry_slippage(..., skipped=)`** as a breach observation with `fill: None`. It is also strictly BETTER evidence — it is the obedient user's outcome, which is the thing being measured. Deduped on `(date, ticker)` because reachability is a property of the PICK, and a fill plus a skip for the same pick must count once.
- Skips are stamped with **`et_today()`** — actionability joins by DATE and a UTC stamp rolls over at 7-8 PM ET (the clock class, sixth occurrence). Bounded to the last 500, because the gist has a ~1 MB wall.
- **The prefetch guard written hours earlier CAUGHT THIS CHANGE** — `/admin/data` began reading `synthetic_state_900000001.json` and the test named the exact file. That is what a structural guard is for; the filename is now derived from `DEFAULT_TEST_CHAT_ID`, never hardcoded.
- **Verified by DRIVING it, not only in tests**: `phase_open(dry=True)` against live picks (nothing breached — correct), then re-run with every price +12% (the DOT shape) → **2 skips, 0 buys.** An untriggered branch is an untested one. Guards: `tests/test_bot_obeys_entry_window.py` (16), 5 mutations verified failing incl. the metric going quiet and a fill+skip double-count.
- **⚠️ The 5 historical ACT findings do NOT disappear** — they are past fills and cannot be un-made. They stay `open` until acknowledged on `/admin`. **Acknowledging them is the owner's call, and only after a clean run proves the fix holds.**

### ✅ CI green again (Sep 13) — and the `/admin` MERGE BUTTON silently did nothing
- **Seven days red** (Sep 7–14, every push). `tests/test_selfheal_triage.py` imports `yaml` at module level and `pyyaml` was absent from `requirements.txt`; `pytest tests/ -q` has no `--continue-on-collection-errors`, so ONE unresolvable top-level import aborted collection of the WHOLE suite — which is also self_heal's own merge gate. **Aug 24 was a missing test RUNNER; this was a missing test DEPENDENCY.** Same outcome: the gate could not pass.
- **Verified by reproducing CI, not by trusting a local run**: fresh venv, `pip install -r requirements.txt pytest`, then `--collect-only` → **2087 collected** (was: abort). The merge commit's Tests run is **green**. A local suite passing proves nothing about CI when the difference IS the dependency set.
- **🔴 THE OWNER CLICKED MERGE AND NOTHING HAPPENED.** `main` was unchanged, the branch still existed (so Discard had not fired either), and `git merge-tree` showed the merge was **CLEAN — no conflict**, with `requirements.txt` untouched on main since the merge-base. The endpoint is designed to alert loudly on a non-2xx, so either it returned a failure the owner did not read, or the click never reached it. **Root cause NOT established — do not write one down.** Landed via `git merge --no-ff` instead so CI was unblocked.
- **What to check when it recurs** (the branch was 1 ahead / **25 behind**, `status=diverged`): GitHub's `POST /repos/{repo}/merges` returns **409 on conflict, 403 on permission** — and merge scope was PROVEN on Sep 3 (`06bb7cc`), so a 403 would mean the token changed. Reproduce with the browser console open and read the alert text; that string is the answer.
- **Self-heal's record is now 11 correct diagnoses, 0 successful deliveries across four incidents** (unproposable gate → orphaned branches → branch churn → a merge button that did not fire). **The engine has never been the weak link. Delivery has failed every single time**, and each fix has addressed a different link in that chain.

### 🔴 The worklist was INVISIBLE on the surface built to decide it (Sep 13)
- Owner: *"acknowledge the 5 findings on admin"* — **and the card could not render them.** `_apply_state` writes a disposition record for EVERY derived finding, but an untouched one has `status: "open"`, and the card filtered to `awaiting_approval | approved | resolved_UNAPPROVED`. So the five ACT findings existed in the store, appeared in `ENGINE_FINDINGS.md`, and were **absent from `/admin`** — the one place built for ruling on them. Worse than the Aug 23 empty card: the owner was directed to a button that did not exist.
- **`"open"` is now rendered. Decided items stay hidden — the cry-wolf rule is unchanged**, and that distinction is the whole point: open items ARE the worklist; acknowledged/wont_fix ones are noise.
- **An open finding offers "Acknowledge" and "Won't fix", NEVER "Approve".** Nothing has been PROPOSED for it, so there is no concrete change to consent to — `admin_finding_disposition` returns **409** for exactly that case, so an Approve button there would be a control that cannot work. Guard pins that `'approved'` never appears in the open-status branch.
- **`x.title` is the readable fallback.** With nothing proposed, `proposed_summary`/`proposed_change`/`note` are all empty, so every worklist row would have read *"(no description recorded)"* — the unreadable-proposal failure one step earlier in the flow.
- **`acknowledged` is safe against the consent invariant**: `_apply_state` converts only `awaiting_approval` → `resolved_UNAPPROVED` on disappearance; everything else → `resolved`. Acknowledging cannot manufacture a false "built without approval" alarm.
- **⚠️ I could not do this for the owner even if it were appropriate** — `scripts/findings.py` has NO acknowledge verb (propose/approve/reject/reclassify/status), `findings.yml` offers only four actions, and a local run resolves to the **GIST**, the rollback copy, because `.env` carries no `SUPABASE_*`. **The only correct surfaces are `/admin` (owner's browser) and the workflow.** Guards: `TestOpenFindingsCanBeDecidedOnAdmin` (7), 3 mutations verified failing, plus a check that the markup reaches the SERVED page — source scans were what let the whole page 500 for 40 minutes.

### 🔴 ROOT CAUSE of the silent Merge button: a blocking `confirm()` (Sep 13)
- **The narrowing that found it**: the owner acknowledged 5 findings on `/admin` and the card went empty — so **POSTs, auth, the store and `load()` all work.** The failure was specific to ONE handler. Diffing them:

      setFinding   -> straight to fetch                  ✅ worked
      selfhealAct  -> if(!confirm(msg)) return;          ❌ silent return

- **`confirm()` returning falsy is the ONLY silent path in that function** — everything downstream alerted loudly. A browser that suppresses dialogs (Chrome offers exactly that after repeated ones) or **Telegram's in-app browser, where `confirm` is blocked outright**, makes it return false. Click, nothing, no trace: `main` unchanged, branch untouched, merge provably clean.
- **This repo already knew.** *"`window.confirm()` and `window.alert()` are blocked — always use `tg.showPopup()`"* was written for the mini-app; I used a bare `confirm()` on `/admin` as the ONLY gate on a **production deploy button**. The lesson was one surface away and I did not carry it across.
- **Fix: two-step IN-PAGE arming.** First click re-labels the button `Confirm — deploys now` and explains what happens; a second click within 8s fires; it disarms itself after. **A browser cannot suppress it.** Friction is preserved — it is still two deliberate actions.
- **Results render in-page too (`_shMsg`), never `alert()`** — a suppressed alert would hide a GitHub 403 exactly as silently as the suppressed confirm hid the action. A failure re-enables the button and prints the status in red; a disabled button with no message is indistinguishable from success.
- **Rule: never gate an irreversible action on a browser dialog alone.** `confirm`/`alert` are suppressible; if the ONLY branch that stops the action is a dialog, its suppression is indistinguishable from a click that never happened.
- ✅ **THE HANDLER IS PROVEN (2026-09-18), and the proof is a FAILURE — which is the point.** First exercise since the fix: the owner clicked Merge and the card rendered, in red, in-page: `FAILED (HTTP 502): GitHub refused the merge (HTTP 409) {"message":"Merge conflict"…}`. POST reached GitHub, GitHub answered, the answer was surfaced with its own text. **Compare that to the defect it replaced: click, nothing, no trace.** A loud refusal is the designed outcome; do not "fix" it.
  🔎 The conflict was REAL and self-inflicted: `auto/self-heal-1789558366` adds a `_now_et` helper that `f03da25` had already landed on main WITH its caller, so `git merge-tree` exits 1 on the same region. **Verified before advising a discard** — the branch offers nothing main lacks.
  ✅ **DISCARD is proven too (2026-09-18) — it had never been exercised either.** The owner clicked it and the ref is gone; confirmed by read-back using `if out=$(git ls-remote …)`, because **a FAILED ls-remote also returns zero lines** and would otherwise masquerade as "0 branches remain" — the trap this file already records from the Aug-24 cleanup.
  ⏳ **Still unobserved: a SUCCESSFUL merge through the handler.** Sep 3's merge predates the `confirm()` bug. That needs a mergeable branch; keep the watch open rather than calling the loop closed.
- **⚠️ The self-flagging scan trap, ELEVENTH occurrence** — banning `confirm(` tripped on the comment explaining its removal, in the same file that warns about this. `_code()` now strips whole `//` comment lines before scanning (a `//` inside a string literal survives). Re-verified both mutations are still caught AFTER stripping — a laxer scan that no longer detects the offender is worse than the false positive.

### A win RATE is gated at n=30; the RECORD is not (Sep 13)
- **Prompted by the product-claim review, and the audit's first finding was that the app barely over-claims.** Onboarding is mechanical ("entry price, position size, stop-loss and target already calculated"), and **both surfaces already render the benchmark** — the morning bar shows `vs SPY` inline and the mini-app shows alpha. There was no "beat the market" copy to remove.
- **The real defect was the floor.** `_MIN_RECENT_TRADES = 5` gated the morning bar, so a percentage computed from FIVE closed trades was shown to every user every day as a track record. Measured 2026-09-13: the 95% CI on the pick win rate at **n=46 was 30.2-57.8%** — ±14 points, unable to separate a good engine from a coin flip. At n=5 it is noise presented as fact. The community panel's floor was 10, and a "community track record" is MORE claim-shaped than a personal one.
- **`performance_tracker._MIN_WIN_RATE_N = 30` — the SAME bar this repo already uses for "conclusive"** (`evaluate_picks._MIN_N`, `performance_context._MIN_DIRECTIVE_N`). The display layer was the outlier; a test pins the three together, so raising one without the others fails.
- **🔑 The split that matters: counts, median and SPY are FACTS and always render; only the derived PERCENTAGE is gated.** Blanking the bar would read as "no data" when there is some — the opposite error. Rendered proof:

      n=6   📊 3W/3L · median +1.2% · vs SPY +0.8%  (30d)
      n=40  📊 20W/20L · 50.0% · median +1.2% · vs SPY +0.8%  (30d)

- **`win_rate` is still COMPUTED and returned; a `win_rate_conclusive` flag decides rendering.** Removing the key would `KeyError` two live call sites and every admin view — the flag is additive, so no consumer breaks.
- **Applied at BOTH render sites** (`formatters` morning bar, `cmd_market` community line) — the scope rule: a fix goes everywhere the defect is, not just where it was noticed.
- Guards: `tests/test_win_rate_honesty_gate.py` (11). **The bar tests RENDER the real message rather than scanning source** — a source scan is how a page once 500'd for 40 minutes with every test green. 4 mutations verified failing, incl. hiding the facts along with the rate.
- **⚠️ What was deliberately NOT changed: conviction stars.** ★3 won 50%, ★4 36%, ★5 50% — but ★5 is **n=6**. That is no evidence they work AND no evidence they do not. Removing them would be tuning below the gate, which this file forbids. Revisit when the ledger supports it.

### 🔴 Somebody waited TEN DAYS for access — `canary.check_pending_approvals()` (Sep 14)
- **The notification WORKED.** A DM with one-tap Approve/Reject fires the moment someone requests access. It was sent, missed, and **never mentioned again** — the same one-shot failure as the unmerged self-heal branches and the awaiting findings, both of which already had standing reminders here. Pending approvals had none.
- **This one costs more than those two.** The requester is TOLD *"usually within a few hours"*, so the broken promise lands on a stranger trying the product, not on the owner. That is the only one of the three a real user experiences.
- **MUST NEVER FAIL, for two reasons**: a canary failure triggers self_heal (which writes a branch), and **self-heal cannot approve a user** — no code change can make it pass, so it would burn credits diagnosing something uncodeable. Also listed in `owner_only_checks.OWNER_ONLY_CHECKS` as defence in depth.
- **Three traps it had to avoid, all previously paid for:**
  - **`read_strict`, never `get_pending_users()`** — that helper ends in `or {}`, so an unreadable store would report a clean *"nobody waiting"*. The exact false pass `check_findings_awaiting` shipped with.
  - **Tombstones are not people.** On a row backend a removal writes an EMPTY record rather than deleting the row; counting those would report somebody approved days ago as still waiting. Mirrors `get_pending_users`'s own filter.
  - **Age is computed in UTC, deliberately** — `add_pending_user` stamps `datetime.now(timezone.utc)`. An `et_today()` comparison here would BE the mismatch, not the fix. *Read on the clock the WRITER used.*
- It names the oldest age, because "10 days" is what makes it actionable — a bare count is not. Silent when nobody waits.
- **⚠️ THE MUTATION-TARGETING TRAP, FOURTH OCCURRENCE, and it reported a FALSE PASS.** `oldest = f", oldest {max(ages)}d" if ages else ""` appears **three times** in `canary.py` (the three reminder checks share the idiom), so `source.replace(t, mutant, 1)` patched `check_selfheal_unmerged` instead and the guard looked useless when it was fine. **Slice the FUNCTION first, then replace within it — and confirm the patched line is gone before believing a MISSED.** Guards: `tests/test_pending_approval_reminder.py` (11), 4 mutations verified failing once correctly targeted.

### ✅ The CANARY moved to cron-job.org — and its 10-day red streak was all REAL (Sep 15)

**The monitors were left behind by the Sep-5 migration.** That migration moved the 17 *product*
triggers off GitHub's scheduler; `canary`, `full_sweep`, `evaluate_picks` and `analyze_engine`
kept their `schedule:` crons. Measured against a nominal **12:30 UTC**, the canary fired at:

    09-11 16:37   09-12 15:38   09-13 16:29   09-14 18:06   09-15 17:09

**Never once near its slot**, drifting 3-6 h, and on 09-14 it also ran at 05:33 — GitHub's usual
behaviour on this repo, now hitting the monitors.
- 🔑 **Lateness costs MORE here than it looks.** The 12:30 slot was chosen to sit ~30 min after
  the 7 AM ET delivery so `delivery.morning` / `picks.fresh` grade a window that is still open. A
  run at 18:06 grades one that closed seven hours earlier. And `check_endpoints` deliberately
  WAKES the free Render instance, so a random-hour run also pays a cold start nobody budgeted.
- **Now cron-job.org job `8454784`, 7:30 AM ET DAILY**, POSTing `canary.yml/dispatches` with
  `{"ref":"main"}`. ET-anchored because the morning relay it trails (job 7726933) is ET-anchored —
  a fixed-UTC canary drifts an hour against it at every DST change. 7:30 AM ET is the same
  calendar day in UTC under both EDT and EST, and the job runs daily (`wdays [-1]`), so **no
  weekday can shift** — the trap that cost Monday its prescreener for eight weeks. Confirmed by
  `scripts/audit_cron_schedules.py`: no unacknowledged shift.
- **The GitHub `schedule:` was REMOVED in the same change**, same reasoning as `synthetic_user`'s
  `0 12`: with both live the canary runs TWICE a day — two DM reports, two sets of **mutating**
  snapshot→act→restore round-trips against production storage, and two deliberate Render wakes.
- **self_heal is unaffected** — it triggers on `workflow_run` by workflow NAME, and a
  dispatch-triggered run still fires it. That holds only because cron-job.org authenticates with a
  **PAT**; a run dispatched by the automatic `GITHUB_TOKEN` creates no downstream workflow runs,
  and the auto-fix net would go quiet with nothing reporting it.
- ⚠️ **Residual, stated rather than solved: nothing watches the canary's own trigger.** Removing
  the GH cron removes the (bad) backup too, so if job 8454784 is ever deleted the canary simply
  stops and no check notices. The canary is the thing that would have noticed.
- The token was **copied programmatically from job 8449904 and never printed**; SHA-256 prefix
  `63a73f0a`, len 100 — byte-identical to the 20 proven jobs, so the rotation story stays "one
  token, N jobs". Verified by **read-back**, not by the `HTTP 200`, and the workflow path was
  checked with a `GET .../workflows/canary.yml` (200) before pointing a scheduler at it.
- Guard: `tests/test_canary_is_not_double_scheduled.py` (6 tests), **5 of 5 mutations caught**.
  Its cron scan slices `on:`→`jobs:` and never reads the prose, because the header quotes the
  removed cron while explaining its removal — the self-flagging trap, again.

**🔑 THE FAILURE STREAK WAS NOT NOISE — 10 consecutive reds, every one correct.** Worth writing
down because the instinct on seeing a long red run is to suspect the monitor:

    09-04 → 09-13   selfheal.healthy   the auto-fix net WAS down — self_heal's gate could not
                                       run (pyyaml missing from requirements.txt, CI red since
                                       09-07). Fixed 09-13; the 7-day window cleared it 09-14.
    09-07 (also)    synthetic.opened   the bot opened NOTHING — the 4-6 h late `open` phase,
                                       fixed 09-15 by moving it to cron-job.org job 8449904.
    09-06 (also)    runs.silent_failures
    09-13 (also)    data.completeness + storage.surfaces   ← the only one worth a second look

- **09-13's pair had ONE cause**: `SupabaseBackend init failed (Supabase write probe timed out
  after 4.0s), falling back to Gist`. Everything downstream follows — `storage.surfaces` correctly
  reported the SPLIT BRAIN (this job on gist, the web service on supabase), and
  `data.completeness` read the Gist's frozen `2026-08-19` copy and correctly called it stale.
- **It is a genuine one-off, not a live fault.** Zero `init failed` lines across 60 runs of
  `full_sweep` / `synthetic_user` / `daily_run`, and the 09-14 and 09-15 canaries both passed
  **47/47**. `_verify_write_access`'s 4.0 s bound is tight, and **failing closed to the Gist is
  the designed behaviour** — a backend that cannot be verified must not be trusted with storage
  while a working Gist is available. The design worked and the monitor said so.
- ⚠️ One consequence to know rather than chase: on that run the canary's mutating round-trips AND
  its restore both went to the **Gist**, so they were self-consistent (snapshot gist → write gist →
  restore gist) and production was untouched. Several restore PATCHes returned **409 Conflict**,
  so the Gist — the rollback copy, not the live store — may carry residue from 09-13.
- 🚨 **Do NOT "fix" this by widening the 4 s timeout.** A slow probe on a backend the app is about
  to trust with every per-user write is information, not an inconvenience; the Aug-19/21 outages
  are what that guard exists to prevent. If it recurs, measure the probe latency first.

### 🔴 I MADE TWO JOBS PUNCTUAL AND INVERTED THEIR ORDER — `synthetic.opened` (Sep 17)

Both fixes on Sep 15 were right on their own, and together they broke a monitor:

    Sep 15 am   synthetic `open`  -> cron-job.org 8449904, 08:00 ET (12:00 UTC)
    Sep 15 pm   canary            -> cron-job.org 8454784, 07:30 ET (11:30 UTC)

**The canary now ran 30 minutes BEFORE the bot it checks.** So `synthetic.opened`
asked *"did the bot open anything today?"* before the bot had run, and answered no —
**failing every weekday by construction, on a perfectly healthy bot.** Measured on 09-16:

    11:30:16 UTC  canary   FAIL synthetic.opened · "the bot opened NOTHING today"
    12:00:12 UTC  bot      REAL WST/RVTY/KR/DDOG + 4 paper + watchlisted 4

- 🔑 **Previously the ordering held BY ACCIDENT.** Both sat on GitHub's late scheduler
  (canary 16:00-18:06, bot 16:04-17:53), so the canary always happened to land after the
  bot. Nothing recorded that the ordering mattered, so making both punctual — an
  unambiguous improvement — silently inverted it. **When you fix lateness, check what was
  depending on the lateness.**
- 🚨 **A canary failure summons self-heal**, so this was also spending API credit nightly
  on a non-bug. It produced `auto/self-heal-1789558366`, whose **diagnosis was right** — it
  added a `_now_et()` clock helper so a test could pin the hour — but it stopped before
  wiring it in, leaving an unused function. **12 correct diagnoses, delivery incomplete
  again.** The fix here COMPLETES that helper rather than duplicating it.
- **Fixed at BOTH levels, deliberately.** The schedule moved to 08:30 ET (after the bot),
  *and* the check now reports `not run yet` instead of failing whenever it fires before
  the bot has had its chance. A schedule is a convention edited from a web console with
  nothing in this repo to stop it — this file's own lesson is *a SCHEDULE was doing the
  job of a GUARD*. With the runtime guard, moving either job can no longer manufacture a
  false alarm.
- **An ET clock here is the RIGHT clock, not the clock-mismatch class.** The bot's trigger
  is ET-anchored (`08:00 America/New_York`), so comparing against ET reads on the clock
  the writer uses. `SYNTHETIC_OPEN_HOUR_ET = 8`, `SYNTHETIC_OPEN_GRACE_MIN = 15`.
- ⚠️ **Honest limit, recorded rather than papered over:** a canary permanently moved
  BEFORE the bot would report "not run yet" forever and quietly stop verifying anything.
  The note names both times (`fires at 08:00 ET and it is now 07:30 ET`) so a human can
  see it — but nobody reads passing lines. **Neither schedule lives in this repo, so no
  test can assert their order.** That is a mitigation, not a guarantee.
- **🔴 `TestSyntheticUserCheck` wired the STORE but never the CLOCK**, so it inherited
  whatever hour the suite ran at — fine while the function had no clock dependency, and
  broken the moment it gained one. Its `_wire` now FORCES the clock past the window, which
  is what each case means to assert. Verified they still bite: mutating the check to
  always-pass fails 2 of them.
- ⚠️ **My first test stub collapsed `detail` and `fail_detail`** into `detail or fail_detail`,
  so the dead-bot case never saw the failure note and the test failed for the wrong reason.
  The real `_check` uses `detail if ok else (fail_detail or detail)`. *A stub more
  permissive than production certifies bugs* — the traffic-tracker trap, again.
- Guard: `tests/test_synthetic_check_waits_for_the_bot.py` (6 tests), **5 of 5 mutations
  caught**, and the new branch was DRIVEN against live data once (read-only) rather than
  only under stubs — `PASS · the open phase has not run yet today … it is now 01:23 ET`.

**✅ The canary migration itself is PROVEN as transport** — dispatch `11:30:16` → GitHub run
`11:30:16`, `workflow_dispatch`, timestamp-matched to the second. First punctual canary in
its history. The schedule was right; the ORDER was wrong.

### 🔴 A finding was recommending a fix this project had already REJECTED (Sep 18)

The five `entry_window` ACT findings carried, nightly, for five days after the decision:

> *"Either widen the published window in `formatters.entry_window_pct` to match measured
> reality…"*

That was proposed on 2026-09-13, investigated the same day, and **rejected** — DOT's 11.22% was
a real overnight crypto move, not a pricing bug, so there was nothing to accommodate, and
widening would legitimise the bad fill while weakening a promise the morning message makes to
users. The bot was made to OBEY the window instead. **The rejection was written into this file
and the generator was never updated**, so the agenda kept emitting the rejected instruction.
- 🔑 **This is worse than a stale comment, because of WHERE it lives.** These findings lead
  `analysis/ENGINE_FINDINGS.md`, the file a session is instructed to read BEFORE answering the
  first request. **A stale instruction in the agenda is an instruction.** *A worklist item is a
  hypothesis, not an instruction* cuts both ways: the generator must not phrase a rejected
  hypothesis as a fix.
- **`_entry_window_fix(date)` now branches on WHEN**, which was the missing half. Before
  `_BOT_OBEYS_WINDOW_SINCE = "2026-09-15"` the bot both ignored the window and bought 4-6 h late,
  so a breach measured its own execution lag → **HISTORICAL, acknowledge, cannot be un-made**.
  After it → **NEW, real evidence about the levels**, pointing at the midnight-cache anchoring
  rather than the window. Both branches still forbid widening.
- 🔴 **An UNDATED fill must degrade to HISTORICAL, and the naive comparison gets this backwards.**
  `ex.get("date", "?")` can yield `"?"`, and `"?" < "2026-09-15"` is **False** (chr 63 > chr 50),
  so a plain string compare would announce an undatable fill as fresh evidence about the levels —
  a claim it cannot support. Guarded by a shape check first. *Unmeasurable is never a finding*,
  the same rule as the ATR-less stop reported "not assessed".
- ⚠️ **`import re` was used before it existed at module level** — the documented called-but-never-
  imported class, caught because the tests DRIVE the helper rather than reading it.
- 🔴 **`TestTheDerivedFindingsAreClassified` was anchored on `src[i:src.index("))", i)]`** — a
  marker-to-next-`))` window. Adding `_entry_window_fix(ex.get("date", "?"))` put a `))` in front
  of `category=`, so a correctly-classified finding reported as unclassified. **A window anchored
  on a delimiter is a fixed-offset scan wearing a disguise.** All three now walk the AST to the
  `Finding(...)` call and read its `category` keyword; re-verified both flips still fail.
- Guard: `tests/test_entry_window_fix_text.py` (10 tests), **6 of 6 mutations caught** — including
  the rejected advice returning, the history/news distinction collapsing, and the helper being
  orphaned so the builder inlines prose again.

### A finding you have RULED ON leaves the urgency tier — `[DECIDED]` (Sep 18)

The five acknowledged `entry_window` fills led `ENGINE_FINDINGS.md` as **`[ACT]`** every night.
`ACT` means *binary — one instance is enough to act on*, which **directly contradicts the
decision already recorded against them**. They are historical fills that can never stop being
derived, so they would have led the agenda forever — in the one file a session is told to read
FIRST. That is the cry-wolf failure the worklist exists to prevent, one level up.
- **`DECIDED_STATUSES = ("acknowledged", "wont_fix")`.** `Finding.render()` emits
  `### [DECIDED] …` for those, and the `**Fix:**` label becomes
  *"You ruled: acknowledged. No action is outstanding. For the record, the suggested fix was…"*
  — **the text is DEMOTED, never dropped**, and the "Decided, still present" list is unchanged.
  Neither nagged about nor forgotten.
- 🚨 **`fixed` is deliberately NOT in that tuple.** A finding marked fixed that is STILL PRESENT
  is REOPENED; demoting it would make "fixed" and "hidden" the same word — the exact rule
  `position_audit` already enforces. `awaiting_approval` and `approved` keep their tier too: one
  waits on the owner, the other on me. Neither has been ruled on. All three pinned by test.
- ✅ **It cannot silence a RECURRENCE, and that is what makes the demotion safe.** Every id is
  per-instance — `entry_window/{ticker}/{date}`, `stop_tight/{ticker}/{pct}`, integrity's `_fid`
  including the levels — so a new breach is a NEW id arriving as a fresh ACT finding.
  Acknowledging NVDA on 08-27 cannot pre-silence NVDA on 09-30. Pinned.
- 🔴 **The tier-ordering guard indexed a bare dict (`rank[t]`), so the new token would have been
  a KeyError, not a failure — taking the whole check out rather than failing it.** `DECIDED`
  ranks **3**, so a ruled-on finding can never sit above one still waiting on the owner, and a
  second test asserts every rendered token is known. **The existing test passed my change only
  because its synthetic fixture produces no decided findings** — it would have broken on the
  first real run. *A guard that has never seen the case it protects is not known to work.*
- Guard: `tests/test_decided_findings_are_demoted.py` (11 tests), **5 of 5 mutations caught** —
  including `fixed` being added to the tuple, `awaiting_approval` being demoted, and the fix text
  being dropped instead of demoted.

### ✅ THE COLD START IS SOLVED — dispatch, not schedule (Sep 19)

Three sessions recorded this as unsolved. The answer was a CHAIN: each half's failure was
already measured, and nobody had put the two next to each other.

    cron-job.org   punctual to the second (20 jobs prove it), but its client is REFUSED by
                   Render's sleeping edge in ~2 s — MAINTAINS warmth, never ESTABLISHES it
    GitHub runner  its curl CAN boot the instance, but `schedule:` fires 1.6-6 h late here
    → dispatch     a workflow_dispatch starts in SECONDS. Punctuality from one, reach from
                   the other.

**Measured end-to-end against a genuinely cold instance** — 0 Render log lines for the
preceding 4 h, against a control window that returned 9. **The control ran FIRST**, because a
zero from a rejected query and a zero from real silence look identical:

    19:02:08  cron/dispatch accepted by GitHub
    19:02:12  runner curl starts                          +4 s
    19:02:25  Render: Running 'gunicorn webhook:app …'   +17 s   ← the boot began
    19:02:42  curl exits 28 (timed out at 30 s)                  ← irrelevant, see below
    19:03:03  gunicorn Listening at 0.0.0.0:10000        +55 s   ← warm

- 🔑 **The untested assumption was that a GitHub runner's curl behaves like the Mac's.** It
  does — but this file's own rule is *never generalise Render edge behaviour from one client to
  another*, which is exactly why the chain had never been tried. It took ONE dispatch to settle.
- 🔴 **The mechanism looked broken because the REPORTING was broken.** `keepwarm.yml` used
  `--max-time 30` against a ~55 s cold start under `bash -e`, so curl aborted mid-boot with exit
  28 and killed the step **before it printed anything** — a run that HAD woken the instance was
  marked a failure. Now 90 s; a timeout is a `::warning::`, not an error; already-warm is
  distinguished from woken; the elapsed time is reported (that figure has gone stale twice in
  this file and been re-quoted as measured); and it reads back.
- **Two jobs, one mechanism — either alone is near-useless.** `8474212` **StockPulz-wake**
  (6:55 AM ET daily → dispatch → establishes) and `7746621` **StockPulz-keepalive** (7am-7pm ET,
  every 15 min → maintains). The wake alone buys ~15 min before Render idles out; the maintainer
  alone can never start the instance. **Both ENABLED 2026-12-25, the maintainer cut to
  07:00-09:45 ET Mon-Fri** — see OPEN ITEMS for why.
- 💵 Cost at 7am-7pm (superseded 2026-12-25): ~375 h/mo → account ~990 h of 750, because PiQValet now
  uses ~530. The short window is ~74 h → ~689. The honest alternative is
  **$7/mo Starter on this one service**, which removes it from the free pool entirely and frees
  all 750 h for the other three apps. A product decision, not a code one.
- Guard: `tests/test_wake_chain.py` (8 tests), 6 of 6 mutations caught. ⚠️ One initially MISSED:
  the read-back test counted the word `curl`, which also appears in the step's own COMMENTS, so
  replacing the read-back with a literal `VERIFY=200` sailed through. Re-anchored on the
  assignment (`VERIFY=$(curl`). **Prose keeps being the thing that fools these scans.**

## 🏁 THE TOURNAMENT — the program that ENDS the endless-improvement loop (owner, 2026-09-19)

> Owner: *"you can propose, i just dont want the endless improvements as its going now."*
> Then, to the three decisions: **"option B, 3 months is fine, index winning is ok."**

**Why.** Five months of fixes; the measurement layer became rarer and better than the product,
and the loop stayed OPEN — evidence in, nothing changes (one `ENGINE_CHANGES` entry ever; the
arms built and never scheduled; `build_report` claims arm segmentation and has zero references
to it). The engine shows no detectable edge at any of four stages. "Best recommendation app"
therefore cannot mean "beats the market". It CAN mean: several genuinely different strategies
run daily against each other AND against the index, through the execution a real user would
have, and the app says which has earned the recommendation — or that none has.

**The three decisions, dated, do not re-argue:**
1. **Option B — only the LIVE arm calls Claude; every other arm is screener-only.** ~$60/mo
   instead of ~$200, and it isolates Claude's marginal value, which has never been measured.
2. **Three months without touching the engine.** ~60 trading days for ST arms, ~180 for LT.
3. **SPY-hold winning is an ACCEPTABLE outcome.** If no strategy separates from the index arm,
   the product is "index + real levels + alerts + discipline", and the app says so.

**Phases and the stopping rule:**
- **Phase 1 — the synthetic user becomes a real trader.** Sizing via the app's own sizer, the
  portfolio rules honoured, a TIME STOP so every position resolves (today: target/stop only, so
  LT picks never exit and the exit mix is a survivor sample), a full simulated portfolio with an
  equity curve vs SPY on identical cash flows.
- **Phase 2 — the tournament.** 4-5 arms with measured pick-overlap < 20% (the current two
  overlap the default 44-63%), **SPY-hold as an arm**, evaluator segmenting by arm for real,
  same-day paired comparison, CI must exclude zero.
- **Phase 3 — benchmark-first product.** Standings lead the message; promotion goes through the
  existing propose→approve-on-`/admin` flow; "no edge this quarter — the recommendation is the
  index" is a first-class message.
- 🛑 **STOPPING RULE: after Phase 2's first read the program ENDS with one of two outcomes.
  There is no Phase 4.** Until that read exists: no UI polish, no coverage passes, no new
  monitors. Fold `full_sweep` into the canary; retire two of the fourteen workflows.

### ✅ Phase 1 BUILT (2026-09-19/20) — the synthetic user is now a trader

Owner: *"go, start phase 1, i thought it was built already."* It was not: the paper book bought a
flat $500 of every pick, never exited on time, refilled its own cash, held **74 positions** at once,
and gave long-term picks a 5% stop the engine never published. A bug detector, not a user.

**What changed (`scripts/synthetic_user.py`, `sim_portfolio.py`, `paper_trader.py`, `webhook.py`,
`scripts/analyze_engine.py`):**
- **Sized by the app's own sizer.** Every paper buy goes through `position_sizer.size_pick`
  against the book's LIVE equity (conviction scaling, 10% position cap, 1% risk). Stocks take
  whole shares, crypto a dollar amount, exactly as `/size` and the morning message do.
- **The portfolio rules are HARD.** `apply_portfolio_sizing` only WARNS (>8 positions, >80%
  deployed, >5% at risk); a rule that never blocks a trade is a comment. `_book_block` applies
  the same three numbers to a running tally, and a refusal is recorded under `held` in the state
  file — a different fact from an entry-window `skipped`, kept separate so neither metric
  borrows the other's count. The sector cap is NOT enforced: positions carry no sector.
- **Long-term stop = `agent.LT_INVALIDATION_PCT` (15%)** under its own `levels_source`
  `"invalidation"` (or `"invalidation+target"`), never the ±5% short-term fallback. Pinned by
  test to agent's constant, not imported — `agent` costs ~121 MB.
- **Time stops: 30 d ST / 180 d LT**, pinned to `evaluate_picks._HORIZON_DAYS` and
  `backtest_longterm.LT_HORIZON_DAYS`. Paper AND real positions expire with
  `outcome="expired"`; the real loop now passes `timeframe_override` so manage can read it.
  Before this, LT picks never exited and the exit mix was a survivor sample.
- **`paper_sell(..., outcome=)`** records WHY on the history row (`PAPER_OUTCOMES`; unknown →
  `manual`). The bot always passes one.
- **No cash top-up, no scale-in.** A book that prints its own money has no equity curve.
- **`sim_portfolio.py`** — equity curve + a SPY twin that receives the SAME dollars on the SAME
  days (a lot per ticker, sold when the bot sells). A position opened BEFORE the book has no lot,
  so legacy liquidations neither help nor hurt the twin. ONE store write per run (buys + the
  snapshot), idempotent per date, NaN-safe, capped, keyed by ACCOUNT so each Phase-2 arm gets its
  own book without a new file. A snapshot is skipped, never invented, when SPY or any position
  cannot be priced. **Measurement, never input** — a test asserts the engine never imports it.
- **Surfaces.** `/admin` **"Synthetic trader · book vs SPY twin"** card beside Actionability —
  a METRIC, deliberately NOT on the Engine findings card (a curve is read, not ruled on). The
  file is in `_ADMIN_PREFETCH`. `analyze_engine` carries it as a `MEASURE` metric.
- **`--phase reset`** liquidates at market (`outcome="liquidated"`, so the exit mix never reads
  it as a stop-out), sets the book to $10k and starts the curve. **History is KEPT** —
  reachability depends on closed rows, and a metric about a promise must not get quieter
  because the book restarted. Refuses outright if any position cannot be priced.
- `synthetic_user.yml` gained a **`dry_run` input**: drive a phase on CI against live data with
  no writes and no DM. Local dry-runs are useless here — yfinance fails TLS on the Mac.

**Proven on CI 2026-09-20 (dry run):** `Using SupabaseBackend`, book priced LIVE across all 74
positions (`equity $45,658.79 · $37,020 deployed · $2,048 at risk`), SPY fetched ($762.63). No
buys — every weekend pick was already held, the expected Saturday result. **A second dry run
AFTER the reset exercised the buy branch against live picks:** `equity $10,000.00 (live) · 0 open`,
then BTC / ETH / UNG each sized to **$1,000 (position_cap)** with the pick's own stop and risk of
$40 / $31 / $51 — 3 twin buys at SPY $762.63. Nothing was written. Monday 2026-09-21 08:00 ET is
the first run that writes, and `canary.check_synthetic_user` fails on a bot that opens nothing.

**Reset run on CI 2026-09-20 04:05 UTC:** 74 positions liquidated at market (`outcome=
"liquidated"`), book set to $10,000, 36 prior closed rows kept, curve starts 2026-09-20.

**Real positions are unchanged on purpose** (flat $1,000, four a day): they exercise the
real-position and alert paths and are NOT part of the curve. The curve is the paper book only.

🚨 **Do not read the curve for 30 trading days**, and never tune anything on it. The card and
the report both say so. Phase 2 is where a strategy earns a change.

Guards: `tests/test_sim_portfolio.py` (24), `tests/test_synthetic_trader.py` (37). **6 of 6
mutations caught — one only after a fix**: the running-tally test passed with the tally removed
because nine $1,000 buys hit the deployed cap before the position count. *A guard that passes
for the wrong reason is not a guard*; the picks are now small enough that the count binds.

### ✅ Phase 2 BUILT (2026-09-20) — the tournament runs, and the arms finally differ

**🔴 THE BUG THAT HAD TO BE FIXED FIRST, because it was armed and waiting.**
`evaluate_picks._key` tagged every ledger row with its arm and `record_picks` wrote the tag, and
BOTH docstrings claimed the report "segments them away from the headline exactly like controls".
**`build_report` had ZERO arm references.** Arm picks would have entered the headline win rate,
the CI, every slice and the picked-vs-runners-up comparison — the one number the product is
judged on, averaged with every variant being tested against it. It was dormant only because
`ab_arms.yml` had never been scheduled, so **scheduling the tournament would have silently
poisoned it**. A comment asserting a property no code checks, again.

**📏 THE MEASUREMENT THAT GATES THE DESIGN — measured on CI against live data 2026-09-20,
not assumed.** The old arms overlapped the default **44% (breakout) and 63% (pullback)**. Today's
dry run across all four arms:

    breakout   ALMR  PS    IMOS  RXRX  INSP
    pullback   KMI   MTSI  TPL   WRB   BRK-B
    quality    META  AMZN  GEV   NFLX  NVDA
    spy_hold   SPY
    -> 20 picks, 20 DISTINCT names. OVERLAP 0%.

**Separation is STRUCTURAL, not hoped for**, and that is the whole point — a shared pick has an
identical outcome in both arms, so it is budget spent buying information you already have.
- `Strategy.requires_setup` is a HARD filter on the short-term pool keyed to **`setup_type`**,
  THE one definition of which trade a candidate represents, and one that returns **exactly one
  label per candidate**. Two arms demanding different labels *cannot* intersect.
- `trades_short_term` / `trades_long_term`: the technical arms are **short-term only** and
  `quality` is **long-term only**. 🔴 The first cut of this fixed the short-term leg and left the
  same duplication one leg over — exactly the Aug 8 finding where arms shared **4 of 5 long-term
  picks** while short-term overlap was already 0 of 5. No two arms now share a lane.
- `eligible_candidates()` is a pure function so a test can reach it, and it is **LOUD** when an
  arm is starved. A starved arm and a quiet market are indistinguishable unless the code says
  which — the ambiguity that hid a dead commodities screener for ten days behind green monitors.
- **Production is untouched**: `requires_setup=""` with both horizons on makes every branch a
  no-op, and `DEFAULT_STRATEGY == Strategy()` is asserted field by field.

**💵 OPTION B IS STRUCTURAL TOO.** Only the LIVE arm calls Claude; arms are selected by
`arm_selector` from the screener's own ranking, and **`ab_arms.yml` passes NO `ANTHROPIC_API_KEY`**
— so reintroducing a model call to that path fails loudly instead of quietly tripling the bill.
That also isolates the thing never measured: what Claude's selection adds over taking the top N.
Arm levels are rule-based from **measured medians** (10.3% target / 5.5% ATR stop, pinned by test
to `backtest_walkforward`, never config defaults — reading levels off config defaults once
produced a confident, wrong headline). A long-term arm pick carries **no stop**, as production
does; its target is **derived** (the invalidation distance × the measured reward:risk), not chosen.

**🔑 ONE TRADER, and this is what makes the standings mean anything.** Every arm opens and exits
through `synthetic_user.phase_open` / `manage_account` — same sizing, same hard book rules, same
entry-window obedience, same time stops, same SPY twin. If an arm had its own buying code the
standings would compare EXECUTION as much as selection. Pinned at every call site, including that
`open_real=False` is passed (arms are paper-only; the old scan for `add_holding` would now pass
vacuously since run_arms no longer calls it).

**🅢 THE BENCHMARK IS NOT HANDICAPPED.** `spy_hold` deploys its WHOLE book into the index and is
deliberately exempt from the diversified-book caps — capping a one-position index arm the way a
stock book is capped would flatter every arm measured against it. No stop, no target, never
routed through the exit rules, marked daily so its curve is comparable. The owner accepted in
advance (2026-09-19) that this arm winning is a legitimate outcome.

**Standings, in two places answering two questions.** `evaluate_picks` reports pick-level win
rate and alpha per arm, head-to-head against live **on DISAGREEMENT ONLY** (a shared pick has an
identical outcome by construction, so counting it manufactures "no difference"), needing n≥30 per
side AND a 95% interval excluding zero. `/admin` → **Tournament standings** shows every arm's
equity curve, ranked by **RETURN, not alpha** — each twin receives its own arm's cash flows, so
alpha compares timing WITHIN an arm and is not comparable across them.

**`stats_ci.py` is now the ONE definition** of Wilson and Newcombe's difference interval. There
were THREE copies differing only in fractions vs rounded percentages, and the tournament promotes
a strategy on this arithmetic. Verified the new helper reproduces all three exactly (max deviation
half a ULP, `sqrt` vs `**0.5`) BEFORE routing anything. Two old tests named `test_zero_n_safe`
pinned `(0.0, 0.0)` at n=0 — a **zero-width interval on zero observations**, the false precision
the method is chosen to avoid; both strengthened to the intent their names state.

✅ **STARTED 2026-09-20 — cron-job.org job `8479070` `StockPulz-arms-open`**, 8:05 AM ET Mon-Fri, ET-anchored (8 AM ET is the SAME calendar day in UTC, so no weekday can shift — the trap that cost Monday its prescreener for eight weeks; `audit_cron_schedules.py` clean). Auth header COPIED programmatically from job 8449904 and never printed; token `sha256[:16] 63a73f0a…` matches the other 20 jobs. Verified by READ-BACK, not by the HTTP 200. **NOT test-run on purpose: a cron-job.org TEST RUN is a real production run** and would make the arms buy off-schedule — the exact defect Phase 1 fixed.

⏳ The `open` phase is **not on GitHub's scheduler**, deliberately: GitHub runs this repo
1.6-6 h late, and an arm bought hours after its window was published measures lateness, not
strategy. Starting the tournament is ONE owner action — a cron-job.org job at **8:05 AM ET
weekdays** dispatching `ab_arms.yml` with `{"inputs":{"phase":"open"}}`, five minutes after the
synthetic user so the arms trade the same market moment without racing it for rate limit.
`manage` is already on GitHub's scheduler, where lateness costs precision rather than a metric.

🔎 **Method notes worth keeping.** (1) A guard scanning source text for `arm_selector` tripped on
a screener COMMENT naming it — the self-flagging trap, now ~14 occurrences; rewritten to walk the
AST for real imports. (2) A passive-arm test PASSED against a mutant that routed the benchmark
through the exit rules, because the state read came back empty so nothing could sell either way —
and it hit the network for 26 s. *A test passing for the wrong reason is not a test.* Rewritten to
assert the ROUTING; 10x faster. (3) The CI log showed `PASSIVE bought 13.1125 SPY` on a **dry
run** — found by reading the log BODY, not its green tick. Dry runs now announce themselves.

Guards: `tests/test_arm_segmentation.py` (23), `tests/test_tournament_arms.py` (57). Mutations
**7/7**, **7/7**, **5/5**. Suite 2369.

### ✅ A TECHNICAL BUG now proposes its own fix, and approving it BUILDS (2026-09-20)

Owner: *"build the bug proposal now, leave engine for phase 3."* The loop was open at exactly
the place it mattered: a finding could be detected, surfaced, notified and ruled on, and
**nothing ever turned one into a change**. The only path to a pull request was self-heal, which
fires on a MONITOR FAILURE — and a finding is not one, so a defect could sit on the dashboard
indefinitely. Verified before building: `findings.py propose` is dispatch-only with a human
typing the id/category/summary/files, `analyze_engine` is not among self-heal's four triggers
and its `main()` always exits 0, and every stored finding had `proposed=False`.

**🔴 BUGS ONLY, and the split is the whole design.** A technical bug restores intended behaviour
and changes no strategy, so ONE instance is enough. A decision-engine change alters what real
users are told to buy and needs the n≥30 outcome evidence the tournament starts producing —
auto-proposing one would be tuning on noise, the loop this program exists to end. **Engine
findings wait for Phase 3.**

**🔴 THE AUTO-PROPOSAL SETS NO STATUS, and that is load-bearing.** It attaches
`proposed_change` / `proposed_files` / `proposed_summary` / `proposed_by="auto"`; `status` stays
`open`. The `resolved_UNAPPROVED` invariant fires when a finding DISAPPEARS while in
`awaiting_approval` and means *"someone implemented this without consent"*. Had automatic
proposals set that status, **every bug finding whose condition cleared on its own would raise a
false accusation**, and the one check that makes the approval workflow more than an honour
system would start crying wolf. Only a human `findings.py propose` sets it. Pinned both ways.

**The approve gate now tests what the rule always SAID.** It checked `status == "awaiting_approval"`;
it now checks whether a CONCRETE CHANGE exists. Those were the same thing while only a human
could propose, and the status test would have refused a finding carrying a perfectly good plan.
A bare finding is still refused with 409.

**Approval buys the work, and gates the spend.** Approving dispatches self-heal with the change,
which implements it, pushes a branch and opens a PR for review on the self-heal card. No model
call happens until a human says the change is worth making, and **nothing merges or deploys from
there** — the second decision stays with the owner.
- The change travels WITH the dispatch (self-heal has no storage credentials, and giving the
  workflow that WRITES CODE read access to production storage to fetch four strings is the wrong
  trade). The prompt is built by **Python reading env, never shell interpolation** — the fix text
  carries backticks and unicode arrows, and this repo has shipped a commit whose backticks the
  shell EXECUTED.
- **The prompt says the proposal is a HYPOTHESIS, not an instruction**, and that making no change
  is a SUCCESS. It is the finding's own `fix` string and no human verified the engineering — one
  of them recommended widening the published entry window for five days, a fix this project had
  investigated and REJECTED. The card says so too: *"proposed automatically … no human reviewed it."*

**🔴 THE LOOP ENDED ONE STEP SHORT AND ALMOST SHIPPED THAT WAY.** `AUTO_MERGE` is computed as
`event_name == 'workflow_run'`, so a finding-triggered dispatch pushed its branch and then took
the manual-test path: outcome `testfix`, **no PR**, and a DM reading *"🧪 TEST run … no PR
(manual run)"*. The owner would have approved a change, paid for an agent, and been told it was a
test. **Same class as the missing test runner (Aug) and the missing test dependency (Sep): the
engine has never been the weak link, delivery has failed every time.** Found by tracing the loop
to its end rather than trusting it. The flag now also fires for a dispatch carrying a
`finding_id`; a bare manual dispatch still proposes nothing, which is the safety it protected.

⚠️ **PROVEN UNDER TEST, NOT YET LIVE.** The CI run on 2026-09-20 proposed **0** because there are
**0 open findings** — all seven are DECIDED. The mechanism ran and correctly found nothing. The
first real bug finding exercises it. *Do not record this as confirmed in production.*
🔎 Two method notes. A guard scanning `html[i:i+1800]` from `setFinding` ran past it into
`setAudit` and failed on ITS `alert()` — the fixed-offset anchoring trap again — but it surfaced
a REAL defect, since `setAudit` had the same suppressible-dialog flaw and was swept with it.
And an existing test asserting *"an open finding NEVER offers Approve"* was a PROXY for
*"approval attaches to a concrete change"*; the proxy became wrong while the rule did not, so it
was repinned to the rule in both directions rather than relaxed.

Guards: `tests/test_bug_auto_proposal.py` (35). Mutations **7/7**, plus the PR-path mutation.
Suite 2405.

### 🔴 A DUPLICATE YAML KEY KILLED self_heal FOR THREE HOURS — and `safe_load` said it was fine (2026-09-20)

Inserting the four finding inputs used a **two-line offset**, which split the original
`failed_run_id` block and orphaned its trailing `required: false` onto `finding_files`, which
already had one. Two identical keys in one mapping.

**GitHub REJECTS a duplicate key; `yaml.safe_load` silently keeps the LAST one.** So the check I
ran after every workflow edit that day — `yaml.safe_load(...)` then print "yaml ok" — passed on a
file GitHub refuses to read. *A validator that cannot fail is not a validator*, the same class as
the guard that reported zero against an unfixed bug for a month.

🔎 **THE TELL, worth memorising: a run named after the FILE PATH.** GitHub falls back to
`.github/workflows/self_heal.yml` as the run name when it cannot parse the file, and it
manufactures a **failed run on `push`** — an event the workflow does not even declare. Before the
bad edit the same workflow only ever logged `skipped`. That signature is unambiguous:

    09-20 16:43  skipped  workflow_run  cf313d4   <- healthy
    09-20 19:05  FAILURE  push         3d6760a   <- unparseable, from the first bad edit
    09-20 23:32  (none)   push         e4f6a46   <- fixed: no run manufactured at all

**The cost was not the downtime.** The approve-and-build loop shipped the same afternoon could
never have worked: approving a finding would have dispatched a workflow GitHub refuses to run,
and the dashboard would have reported the dispatch accepted. The auto-fix net was also down the
whole time.

🔑 **Found by PRE-FLIGHTING Monday's chain rather than waiting for Monday** — checking the cron
jobs, the deployed commit and recent CI health before the highest-risk morning. This project's
record is 12 correct diagnoses and a delivery failure every single time; the lesson keeps being
that the last link is the one to check.

Guard: `tests/test_workflows_are_parseable.py` parses EVERY workflow with a loader that refuses
duplicate keys, and pins that each declares a `name:`, a trigger and a job, and stays inside
GitHub's 10-input dispatch limit. It includes a test that the LENIENT loader still accepts what
the strict one rejects, so the guard cannot rot back into the thing it replaced. Mutation
verified against the exact duplicate that caused this. **Never validate a workflow with
`safe_load` alone.** Suite 2463.

### ❌ THE `full_sweep` CONSOLIDATION IS WITHDRAWN — it costs three things and buys one (2026-09-25)

The tournament's stopping-rule paragraph names one piece of in-program work during the wait:
*"Fold `full_sweep` into the canary; retire two of the fourteen workflows."* **That was proposed
before Phase 2 started and it is a worse trade than it looked.** Measured today rather than
assumed, deleting `full_sweep.yml` would cost:

    1. a SELF-HEAL TRIGGER.  self_heal.yml fires on workflow_run for exactly four names —
       ["Daily Canary", "Synthetic User", "Full Sweep", "Pick Evaluation"]. Removing one
       silently drops a quarter of the auto-fix net's coverage, by NAME, with no error
       anywhere — the rename failure `TestMonitorNamesActuallyMatch` exists to prevent.
    2. the ONLY evidence source for an open WATCH item.  The Supabase read-retry needs
       `transient on attempt` in a PASSING full_sweep log; folding it removes the log.
    3. surface coverage 3x/day -> 1x/day, on the one run whose value has repeatedly come
       from reading its LOG BODY rather than its green tick.

The benefit is "two fewer things that can rot" on a **public repo where Actions minutes are
free**. That is not worth removing a monitor trigger in the middle of the measurement window the
whole program exists to produce.
🔑 **The generalisable half: a consolidation proposed before a measurement window should be
re-costed inside it.** The reasons to shrink surface (rot, unobserved decay) are exactly the
reasons NOT to shrink it while something is being measured. **Revisit after Phase 2's read**,
when the monitors' job is done — that is the natural moment, and the program ends there anyway.

### ✅ THE PRESCREENER'S MONDAY IS FIXED — confirmed on the first Monday it could be (2026-09-25)

The ET-weekday bug (`wdays Mon-Fri` evaluated in `America/New_York`, so Sun 23:00 ET → Mon 03:00
UTC never fired) left **eight consecutive Mondays with zero 03:00 dispatches**. Job `7727066` was
moved to Sun-Thu ET on 09-14. Verified server-side, not from a truncated listing:

    2026-09-21T03:00:12Z  workflow_dispatch  success   <- the first Monday the old schedule
    2026-09-22T03:00:11Z  workflow_dispatch  success      could not have produced
    2026-09-24T03:00:11Z  workflow_dispatch  success

🚨 **Cutting a GitHub prescreener cron STAYS DEFERRED.** One Monday proves the fix; it does not
establish a stable `morning.cache_hit_rate` across Mondays, and the GH crons were Monday's only
cover for eight weeks. Nothing about the trigger set changes during the tournament.

### 🔴 ONE HTTP 529 COST A FULL DAY OF PICKS — the Haiku fallback covered the wrong failure (2026-09-30)

Both real users got NOTHING on Wednesday 2026-09-30. The run fired on time and
reported **success**, with the failure printed inside it — this file's signature
defect shape, now for the fourth time on the morning path:

    11:00:37Z  run 36705878106  conclusion: success
    [agent] Claude analysis failed: Error code: 529 — overloaded_error 'Overloaded'
    [agent] ALERT: ❌ Morning run FAILED — Claude analysis error
    [agent] Done (morning) for 2026-09-30.

🔎 **Caught by the canary, not by a workflow going red**: `picks.fresh`,
`delivery.morning` and `delivery.picks_saved` all reported `=2026-09-29` against
an expected `≥2026-09-30`. The previous three outages on this path were CREDIT
exhaustion; **this one was upstream CAPACITY**, so do not reach for the balance
first — read the error code.

🚨 **THE DEFECT, and it is not the 529.** `analyze_with_claude` had a Haiku
fallback, and this file described it as "retries with Haiku and then raises". It
was gated on:

    except (json.JSONDecodeError, KeyError, IndexError) as exc:

**PARSE errors only.** Any API error — 529, 429, a dropped connection — bypassed
it and raised at once. The sole retry was the SDK's `max_retries=2`, whose
backoff is measured in seconds and cannot outlast a capacity event. So the
fallback existed, was documented as covering this, and could not.

🔑 **THE DISTINCTION THAT DECIDES THE FIX — a parse error and an API error are
opposite problems:**

    PARSE error -> we GOT output and it was malformed -> cure the OUTPUT:
                   stricter prompt, different model (STRICT_RETRY_SYSTEM).
    API error   -> we got NO output at all            -> cure the CALL:
                   retry the SAME model; the prompt was never at fault.

🔴 **THE NAIVE FIX IS ACTIVELY WRONG, and reading the code before writing it is
what caught this.** Routing a 529 into the existing Haiku branch looks like a
one-word change — but `STRICT_RETRY_SYSTEM` is only *"You are a JSON generator.
Output ONLY a valid JSON object."* It carries **no pick-selection instructions
whatsoever**, so Haiku would have been handed no task and an outage would have
become a garbage briefing delivered as if normal. The API path therefore reuses
`SYSTEM_PROMPT`. Pinned by `test_strict_prompt_really_has_no_task_instructions`,
which fails if that premise ever stops holding.

**What was built:**
- `llm_client.is_transient_api_error(exc)` — the ONE definition of retryable.
  **Structural, not message-matching**: the SDK hands over real status codes, so
  unlike `SupabaseBackend._read_with_retry` (which has no error taxonomy and must
  whitelist strings) this decides from type + code. `>=500` or `{408,409,429}`,
  plus `APIConnectionError` (which `APITimeoutError` subclasses).
- `llm_client.API_RETRY_SLEEPS = (20.0, 40.0)` — 3 Sonnet attempts, ~60 s of
  added sleep. Deliberately short: the briefing is time-sensitive at 7 AM ET and
  the run already takes 2-12 min, so it falls back to another model rather than
  stalling delivery.
- `ai_analyzer._call_claude_with_retry` — retries ONLY transient failures and
  **lets a parse error propagate untouched**, so the pre-existing cure still owns
  its own case. Re-calling the identical prompt that just produced malformed JSON
  would spend the delivery window to obtain the same bad output.
- Then Haiku, a DIFFERENT capacity pool, on the SAME task prompt.

⚠️ **A CREDIT-BALANCE FAILURE MUST STAY IMMEDIATE AND LOUD.** "Your credit
balance is too low" arrives as `BadRequestError` **400**, which is NOT retryable
here, and the `except` re-raises a non-transient error before any Haiku attempt.
Retrying a billing or auth error only turns a clear failure into a slow one, and
spending a fallback call on it would delay the owner's alert. Same reasoning as
treating an RLS `42501` as permanent. **Do not "simplify" this into a blanket
`except Exception: retry`.**

⚠️ **Production never raises a bare `APIStatusError`** — the SDK maps a status to
a SUBCLASS, so the real 09-30 exception was `InternalServerError(529)`. A
predicate verified only against the base class would be untested against what
actually arrives. Both the real classes and the base are pinned.

Guard: `tests/test_claude_api_retry.py` (34 tests). **7 of 7 mutations caught** —
including reverting to the pre-fix code, treating a 400 as transient, routing the
API path through the task-less prompt, removing the retry loop, dropping the
transience guard, and retrying parse errors. Suite 2497.


### 🔴 THE SUPABASE PROBE TIMEOUT IS NOT A ONE-OFF — second occurrence, and it cost a day of the tournament (2026-10-01)

    [storage] SupabaseBackend init failed (Supabase unreachable or unverifiable:
              documents: probe timed out after 4.0s; user_records: probe …)
    [storage] Using GistBackend.

The 09-13 occurrence was recorded here as "a genuine one-off, not a live fault". **It is not.**
It recurred on 2026-10-01 in the synthetic user's 12:00 `open` run, and the consequence is worse
than a monitor false alarm because that run WRITES.

🔎 **What a Gist-fallback run actually does: it trades against the ROLLBACK COPY.** The Gist still
holds the stale pre-reset book, so the run read **30 positions / $24,561 equity** instead of the
real 8 / ~$10,000, refused both paper buys on `max_positions`, and wrote the day's real positions
and an equity snapshot of $24,561 to a store production never reads. The trajectory makes it
unmistakable — and makes clear the damage is a ONE-DAY GAP, not corruption:

    09-30  $10,016.56   8 open     Supabase
    10-01  $24,561.17  30 open     GIST  ← the anomaly
    10-02   $9,981.50   8 open     Supabase, consistent with 09-30

🔑 **The canary caught it correctly and its message was misleading.** `synthetic.opened` said *"the
bot opened NOTHING today despite picks existing"*. The bot opened two REAL positions that minute —
into the Gist. The check read the live store, saw nothing dated today, and was right to fail;
**"opened nothing" and "opened into the wrong store" are different faults with one symptom.**
🔎 Blast radius was bounded by luck, not design: the ARMS ran 13 min later (12:13) and got
Supabase cleanly, so Phase 2's books are intact. Had the window been wider it would have hit four
more books.

🚨 **DO NOT WIDEN THE 4.0 s PROBE TIMEOUT.** A slow probe on the backend about to take every
per-user write is information, and failing closed to the Gist is the designed, correct behaviour —
the Aug-19/21 outages are what that guard exists to prevent. **The open question is different and
better: should a run that fell back to the Gist REFUSE TO TRADE rather than trade against the
rollback copy?** A read-only fallback is defensible; a WRITING fallback silently forks the record
the whole 3-month program depends on. Raised with the owner 2026-10-02; **not built, awaiting a
decision.** Do not implement it unprompted.

### 🔴 THE PENDING-APPROVAL REMINDER WAS BLIND FROM THE DAY IT SHIPPED (2026-10-11)

A real person requested access and waited **14 days**. `/admin` showed them the
whole time; `canary.check_pending_approvals` printed *"nobody waiting for
approval"* every single day since it was added on 2026-09-14.

    /admin   get_pending_users() -> _load_gist_file() -> reassembles ROWS   ✅ sees them
    canary   get_storage_backend().read_strict()      -> `documents` table  ❌ empty

**`pending_users.json` is USER-KEYED**, so on Supabase it lives as rows in
`user_records`. `read_strict()` queries `documents` and finds nothing.

🔑 **The irony is the lesson.** `read_strict` was chosen DELIBERATELY over
`get_pending_users()` to avoid a swallowing read reporting a false clean — the
bug `check_findings_awaiting` shipped with. **It dodged that false clean and
walked straight into another one.** Avoiding one failure mode is not the same as
being correct; name the failure you are avoiding AND the one you are choosing.
This is the SECOND person to wait over a week — the check exists because of the
first, and did not catch the second.

🔴 **Its tests could not catch it, and that is the reusable half.** The fake
backend implemented **only `read_strict`** — no `supports_rows`, no
`read_all_users` — so the rows path *did not exist to be got wrong in a test*
while being wrong in production for a month. *A stub narrower than production
certifies bugs*, now for the fourth recorded time. The fake models BOTH tables
now, and a straight revert to the production bug fails **7 tests** that
previously all passed.
⚠️ My own first fake then missed a mutation for the same reason — it had no
`read()`, so the swallowing path was unreachable. **Model every method the
caller might reach, not only the one it currently uses.**

**`_store_read_strict(name)`** routes by file type like the existing
`_store_read`, but keeps strictness: `read_all_users` goes through
`_read_with_retry`, which RAISES once attempts are exhausted, so the rows path
is strict too. Both strict callers route through it — `engine_findings_state.json`
is a document today, but a caller must not hardcode that.
🚨 **The reminder still must NEVER FAIL** (a canary failure summons a healer that
cannot approve a user). Pinned, along with the tombstone filter: a removal on a
row backend writes an EMPTY record, which must not read back as someone waiting.

### 🔴 A HARDCODED FIXTURE DATE + A ROLLING WINDOW = A TIME BOMB WITH A KNOWN FUSE (2026-10-11)

Found while running the suite before the commit above: **it was already RED on a
clean tree**, and nothing in the repo had changed.

    tests/test_win_rate_honesty_gate.py   _t(ret, day="2026-09-10")
    performance_tracker.py:222            cutoff = date.today() - timedelta(days=30)

On **day 31** the fixtures aged out of the window, `get_recent_stats` returned
`None`, and four tests died on `TypeError: 'NoneType' object is not
subscriptable`. CI was green on 10-04 at 24 days old. **The calendar moved; the
code did not.**

🔑 **Sixth occurrence of the clock class, and the rule was already written:**
*stamp on the SAME clock the code reads, and FORCE the condition rather than
waiting for the calendar to expose it.* `get_recent_stats` reads
`date.today()`, so the fixture does too — an `et_today()` stamp here would BE
the mismatch, not the fix.
🚨 **Why it mattered more than a red file: this suite is self_heal's merge gate.**
A red `main` silently downgrades every autonomous fix to "pushed to branch
(tests red)" — the third time a dead gate has gone unnoticed (Aug 24 missing
RUNNER, Sep 13 missing DEPENDENCY, this one a missing CALENDAR).
🔎 **The shape to grep for, not the instance to patch**: a literal date in a test
fixture feeding code that filters on `today - N`. Guards ban the shape, derive
the window from the function's OWN default rather than a copied `30`, and drive
the clock to 2027 instead of waiting for it. Verified failing against the literal.

### 🪟 Windows is now the primary dev machine — two Linux-only assumptions broke the suite (2026-10-21)

First full run on the Windows laptop: **2498 passed, 9 failed, plus 2 collection errors** — all
Windows-only, production (Linux) unaffected, CI green throughout. Three causes:

- **`strftime("%-d")` / `"%-I"` are glibc extensions and RAISE on Windows** (`ValueError: Invalid
  format string`). Six sites used them — the morning market-closed line, the EOD summary date,
  earnings warnings, the watchdog alert, an admin command and the mini-app status.
  **`datefmt.strftime_portable(dt, fmt)` is now the ONE way to build a no-leading-zero date**: it
  resolves `%-X` itself and hands the rest to native `strftime`, so Linux output is byte-identical.
  Guard: `tests/test_datefmt.py` — an AST scan (not text: the tests contain prose like "a 4%-ATR
  name") that fails on any `%-` in a `strftime` call or f-string spec; mutation-verified by putting
  one old site back. **Rule: never write `%-d`/`%-I` — call `strftime_portable`.**
- **Windows Python defaults to `cp1252`, not UTF-8.** `Path.read_text()` with no encoding died
  collecting two test files, and `check_js.py` crashed printing ✅ AFTER passing. Fixed at the
  machine: **`PYTHONUTF8=1` is set as a user environment variable.** On a fresh Windows box, set it
  before believing any local failure.
- **A Windows path spliced into generated Python source** (`C:\Users` → `\U` escape) — use
  `.as_posix()` whenever a path becomes code.

Local setup that works: Python 3.11 at `%LOCALAPPDATA%\Programs\Python\Python311` (CI's version),
deps in a gitignored **`.venv`**, run as `.venv\Scripts\python.exe -m pytest tests/ -q`.

- **The project's two PreToolUse hooks were DEAD on Windows until 2026-11-09** — inline bash calling
  `python3`, which here is the Microsoft Store stub. Now ONE entry runs `scripts/claude_hook.py`
  (`python3 … 2>/dev/null || python …`), matched on **`Bash|PowerShell`** because commits often go
  through the PowerShell tool on this machine. Measured, not assumed: the stub prints to STDERR, exits
  49 and leaves stdin unread, so the fallback still gets the payload. Merging two hooks into one script
  must not let the first match swallow the second — a commit that also greps gets BOTH notes.
  Guard: `tests/test_claude_hook.py`, both mutations (early return, dropped fallback) verified failing.

- **Reading the tournament's equity curves: dispatch `show_standings.yml`** (manual, read-only, no
  Telegram token). It prints `sim_portfolio.standings` — the same rows as the /admin card — plus the
  synthetic user's book as the LIVE engine, from the store production writes. Do NOT run
  `scripts/show_standings.py` locally and report it: a laptop resolves to the Gist, whose only
  book is the 2026-10-01 Supabase-fallback anomaly ($24,561, 30 positions).

- **🔴 A HAND-WRITTEN proposal was accused of being built without consent on its FIRST night
  (2026-11-12).** `analyze_engine._apply_state` marks any `awaiting_approval` record that is not in
  tonight's derived set as `resolved_UNAPPROVED` — correct for a finding the job derived, wrong for
  `engine/promote-pullback-st`, which `findings.py propose` wrote on an id no check produces. The
  flag hid Approve/Decline on /admin while nothing had been built. Fix: the disappearance rule now
  needs `last_seen`, which only the derived loop writes; a never-derived proposal stays waiting.
  Guard: `TestTheInvariant` (2 new tests verified failing without the fix, one driving the real
  `propose`). **A hand proposal still needs the owner's ruling to leave the card.**

### `synthetic.opened` cried wolf on Christmas: opening nothing can be correct (2026-12-25)

Market closed, so only 4 non-stock picks; the bot's paper book was at its 8-position limit and it
declined all four, recording why. The canary called it blind and summoned self-heal (paid, no change).
Any holiday with a full book repeats it.
- **It now passes on zero buys only when BOTH hold:** every pick is owned or has a reason dated today
  (`held` / `skipped` in the bot's state), AND today's equity snapshot is in the LIVE store. The
  snapshot half is what keeps the 2026-10-01 wrong-store run red: its reasons looked fine too.
- **`held` (paper book full) never excuses a missing REAL stock buy** — that leg has no book limit, so
  accepting it would hide a broken real-buy path every day the book is full.
- Swallowed per-ticker errors are only logged, never recorded, so they surface as "no recorded reason
  for X" and the note names the tickers. Unreadable state FAILS.
- Guard: `tests/test_synthetic_check_accepts_a_full_book.py` (11 tests, 5 of 5 mutations caught, one
  test drives the real `phase_open` so the record format cannot drift).

### 🔴 Nothing deployed for a day: a new sentry-sdk crashed the app at start-up (2026-12-24/25)

Every Render deploy from `2dbbef9` (12-24) ended `update_failed` and Render kept serving `077e6e3`.
**Auto-deploy was ON the whole time** — "auto-deploy stopped" (written here first) was wrong; the
builds succeeded and the new version crashed on import:
`TypeError: Unknown option 'send_default_pii'` at `webhook.py` `sentry_sdk.init(...)`.
- **Cause:** `requirements.txt` pins nothing, so each Render build installs the newest release of
  everything — on **Python 3.14** (Render's default now). `sentry-sdk` 3.x removed
  `send_default_pii`. The running instance had been built earlier, on 2.x.
- **Fix (`73e0d22`):** the option is gone from `webhook.py` and `agent.py` (no personal data is the
  default in both majors), and webhook's init is wrapped in try/except — **error reporting must never
  stop the app from starting.** Guard: `tests/test_sentry_cannot_block_boot.py` (AST: no removed
  option, every `sentry_sdk.init` inside a `try`).
- **`boot_check.yml` (manual) installs fresh and starts the app with Render's exact start command on
  Python 3.11 / 3.13 / 3.14 and calls `/health`.** Its first version PASSED while Render failed,
  because it ran without `SENTRY_DSN` and the crashing code is skipped without one. It now sets a
  dummy DSN. **Rule: a reproduction must exercise the branch production takes — check which env vars
  gate the code you think you are testing.** Measured: the app starts in ~2 s using ~230 MB.
- **`deploy_render.yml` (manual) deploys through the `RENDER_API_KEY` repo secret**, picks the
  service by the URL it serves (a second `stock-agent`, a suspended May cron job, shares the name),
  lists the last 6 deploys, and only reports success when `/health` shows the new commit.
- **Render's start-up logs are read in the dashboard (in-app browser, owner signed in), never
  printed into Actions** — this repo is public; that attempt was rightly blocked as a data leak.
- **The tell for next time:** `/health` stuck on an old commit + the deploy list showing
  `update_failed` = the app crashes on start. Read the deploy's logs before blaming auto-deploy.
- Nothing is pinned, by choice, so another breaking release can do this again. **`boot_check.yml` now
  runs DAILY (09:17 UTC, GitHub's scheduler, so often hours late — the hour does not matter here) and
  DMs the owner on a scheduled failure.** The Telegram secrets live only in that notify step, never in
  the app's start step. A failure means: the next deploy will fail and Render keeps the old version.

### 🔎 Bug and speed sweep (2026-12-24) — found by reading the logs of GREEN runs

187 successful runs since 12-21, every error-like line grouped and counted. Five fixes, all
behind green workflows:
- **NaN killed the screener-cache save to Supabase** (`Out of range float values are not JSON
  compliant`, both prescreener runs on 12-23). It fell back to the Gist, the morning read Supabase,
  found no fresh cache and screened live: 11 min instead of 2. The log still said "Screener cache
  saved". `storage.json_safe()` now turns NaN/Infinity into None on BOTH Supabase write paths
  (`write`, `write_user`). This is a likely cause of other cache misses too.
- **Four `send_message(..., parse_mode="HTML")` calls raised TypeError** — send_message takes
  no such argument (it always sends HTML). The midday **Portfolio Insights** digest and the
  **Position News** alert never reached anyone; two bot replies after "I Bought This" raised
  instead of answering. Guard: an AST scan checks every call to a Telegram send function against
  that function's real signature, so the whole class is closed, not these four.
- **Alpaca snapshots sent `BRK-B`** (Alpaca spells it `BRK.B` and rejects the whole 500-symbol
  request): 26 `Alpaca snapshot error: 400` in the window. Same bug the bars fetch had in August;
  the snapshot call never used `_alpaca_syms`.
- **`/positions` (4.0 s) and `/bestsetup` (7.0 s) made one slow Yahoo `.info` call per ticker,
  serially** — `/bestsetup` per TRADE, and it looked up coins under bare symbols. Both now run the
  lookups concurrently (max 6); `/bestsetup` asks once per ticker and skips coins.
- **`full_sweep` now times every GET and command** and prints the slowest ten to its log (not the
  DM). First reading (CI, in-process, not Render): `/api/miniapp/picks` 2.6 s (4 serial storage
  reads, but the mini-app paints from its local cache first, so users see a background refresh),
  `/dividends` 1.7 s, `/markets` 1.1 s; everything else under 0.4 s.
- **Left alone, by judgement:** `/picks` (serial reads, hidden by the client cache), the
  `options_flow` "no underlying price" lines (options already withheld), delisted names in the
  evaluator (WBD, AES, KVUE — already reported as unpriced).
- **The biggest speed problem is not code:** the Render cold start measured 91 s on 12-24. Only
  the launch-day keep-warm jobs or a paid plan fix that.
- Guards: `tests/test_sweep_fixes_2026_12.py` (6 of 7 fail with the fixes reverted; the 7th checks
  the scanner can see an offender), `tests/test_slow_bot_commands.py` (2 of 4 fail reverted; the
  other 2 pin behaviour that was already right). The positions test also caught that the command
  makes a real Claude call for guidance — tests must stub `_get_client`.

### 🏁 FINAL READ (2026-12-24) — pullback keeps its place; the program ENDS here

Read three days late (due 12-21). `show_standings.yml` run 51623733517 (SupabaseBackend) +
the 12-19 evaluator report. Equity since 09-21, 69 trading days, ranked by return:

    pullback   $10,235  +2.35%   (its SPY twin −3.95%, alpha +6.30%, max DD 6.7%)
    spy_hold    $9,647  −3.53%
    quality     $9,475  −5.25%
    breakout    $8,777 −12.23%
    live        $8,731 −12.69%   (synthetic user; max DD 16.9%)

Pick level (30-day horizon, disagreement only): **pullback vs live +10.4 pts [+1.7, +19.2],
n=160/388** — the only interval excluding zero; breakout −2.4 [−10.3,+6.1], quality −1.8
[−9.1,+6.0]. Per-arm alpha: pullback +4.06%, breakout +2.18%, quality −5.13%, live +0.13%.
- **Outcome under the stopping rule: "the leading strategy keeps its place."** Pullback already
  runs the short-term stock section (promoted 11-12/13). Nothing new to build. No Phase 4.
- **Pullback is the ONLY thing that beat simply holding the index.** Everything else — including
  the live book as a whole — trailed it. The product wording follows from that.
- ⚠️ Limits to restate with any quote: one market regime (a falling one — SPY −3.5%); 69 days is
  short for `quality`, a long-term arm on a 180-day horizon; and since 11-13 `live` contains
  pullback's short-term picks, so the later head-to-head overlaps (26.9%).
- ⚠️ The selection line ("picked −3.20% vs runners-up −11.67%, +8.47%") prints no interval —
  do not quote it as a finding.
- The arms cost nothing (no Claude calls) and keep running unless the owner says stop.
- ✅ **Wording applied 2026-12-24 (`2dbbef9`, owner-approved).** Landing headline "Your plan before
  the market opens"; "AI-curated" and the edge claim removed from the landing page, onboarding,
  About text and mini-app intro; the track-record section quotes the result dated and marked paper
  money. Also corrected two false cards there (picks are SCORED at 30 days, not auto-closed at 28;
  there is no "Claude picks the positive-expectancy subset" backtest gate). Guard:
  `tests/test_product_claims.py`. **Rule: a pitch surface quotes a result only with its dates, its
  basis (paper) and its scope (short-term stocks) — never "the app beats the market".**

### 🏁 PHASE 3: the pullback arm is PROMOTED — short-term stocks are no longer Claude's (2026-11-12)

The tournament's first read: **pullback beat the live engine on disagreeing picks, +20.8 pts
(95% CI +7.1 to +34.2, n=59)** and on the equity curve 09-21 → 11-09 (**+4.27%** vs SPY-hold
−1.89% and live −9.16%). Owner approved finding `engine/promote-pullback-st` on /admin. The
automatic build ran out of its 15-turn budget with nothing written, so this was built in a session.
- **ONLY the short-term STOCK section changed.** `agent._rule_based_st_picks` builds it with the
  SAME `arm_selector.select` rules the tournament measured (top 5 of the pullback screen, target
  +10.3%, 1.5×ATR stop clamped 3–20%). Claude still picks long-term stocks, crypto, ETFs and
  commodities, and is handed **NO short-term stock candidate**; anything it returns there is
  overwritten, so a model short-term stock pick can never ship.
- **The overnight job runs the pullback screen FIRST**, then the default one, and saves it as
  `stocks_pullback` in `screener_cache.json`. Order matters: every `run_screener()` publishes
  `data_quality.json`, and the canary grades the default (fundamentals) run.
- **Missing shortlist at 7 AM → screen pullback live (GH Actions); if that fails, NO short-term
  stocks that day + an admin alert.** Never a quiet fallback to Claude choosing — that would mix
  two engines into one track record.
- **Rule-based picks are EXEMPT from the 3-star gate** (`_rule_based`). Their stars are a score
  band, and the tournament never gated them. ⚠️ Pullback scores sit mostly in the 95+ band, so
  they render as "highest conviction" — measured as-is, not adjusted; revisit only on evidence.
- Short-term near-misses (and therefore the evaluator's ST control group) now come from the
  pullback screen. Logged in `ENGINE_CHANGES` dated **2026-11-13**, the first morning the rules
  can produce picks — move it if the merge lands later.
- `arm_selector` was "measurement, never input"; its one sanctioned production import is
  `agent._rule_based_st_picks`, pinned by `test_the_only_production_import_is_the_promoted_one`.
- 5 pullback picks are ~2,400 chars of the message; a busy day can exceed 4,096 and Telegram
  then receives it in two parts (`telegram_api._safe_split`) — delivered, not truncated.
- Guard: `tests/test_pullback_promotion.py` (21 tests, 8 of 8 mutations caught). **Dry-run
  2026-11-12** against the live market with every write blocked: BSX, IBKR, NWS, RUM, CORZ.

### 🔴 The promotion's first morning lost EVERY long-term stock pick — two bugs stacked (2026-11-14)

Found by reading the 2026-11-13 morning LOG BODY after a green run: `5 ST + 0 LT stocks`, against
2 long-term every earlier day that week.
- **Bug 1, six months old: the long-term quality floor read a key that does not exist.** `agent.py`
  filtered the cached shortlist on `c.get("lt_score", 0) >= 15`, but `screener._flatten_long` stores
  that value as **`score`**. So every cached long-term candidate scored 0 and was dropped — on every
  cache-hit morning since `f9adeb7` (2026-05-16). The log said so daily, in a line that read as
  routine: `LT quality floor: dropped 5 cached candidates`. The other tell was
  `Bulk price pre-fetch: got 5/5 prices` — five candidates reached Claude, and they were the five
  SHORT-TERM ones.
- **What that means for the record: until 2026-11-13, "long-term" stock picks on cache-hit mornings
  were Claude choosing long holds out of the short-term TECHNICAL candidates.** The fundamentals
  shortlist never reached it. Logged in `ENGINE_CHANGES` dated **2026-11-16**; do not average
  long-term results across that date.
- **Bug 2, mine: the promotion removed the list that was hiding bug 1.** Handing Claude
  `short_term: []` left it with no stock candidate at all.
- **Fix:** `agent._lt_candidate_score` reads `lt_score` then `score`; `agent._apply_lt_floor` keeps a
  candidate with NO readable score (unmeasurable is not low-quality) and the run **alerts the owner
  when the floor empties the whole shortlist** — losing all of it is never routine.
- **🔴 The tests passed because the fixture was shaped like the bug.** `_cache()` built its long-term
  candidate with `lt_score=70`, a key no cached candidate has ever carried. *A stub more permissive
  than production certifies bugs* — fifth recorded time. The fixture now uses the real shape, and
  `test_the_screener_really_caches_the_score_under_score` reads `_flatten_long`'s AST so the two
  cannot drift. With the fixture corrected, the PRE-EXISTING promotion test fails against the old code.
- **Bug 3: the overnight job never cached the pullback shortlist.** The promotion patched
  `run_prescreener.py`, which is the LAPTOP fallback; `daily_run.yml` runs **`agent.run_prescreener`**.
  Every morning logged `No cached pullback shortlist — running the pullback screen live`, putting a
  600-ticker screen on the delivery path and making the pullback run the last writer of
  `data_quality.json`. Both entry points now run pullback FIRST and save it. **Rule: before patching
  a job, confirm which file production actually executes — `grep` the workflows, not the filename
  that sounds right.** Guard: `TestProductionPrescreener`, incl. that no workflow runs the laptop script.
- 7 of 7 mutations caught, including the original bug restored verbatim.

### ✅ UTC-scheduled triggers ran ONE HOUR EARLY in ET — re-anchored 2026-11-14

DST ended 2026-11-01. Fifteen cron-job.org jobs were `tz=UTC`, so against the market they all moved:

    premarket    12:45 UTC -> 07:46 ET   (meant 08:45)
    vix_check    14:00 UTC -> 09:01 ET   (before the open)
    eod_summary  20:15 UTC -> 15:16 ET   (BEFORE the 16:00 close)
    price_alerts 13:00-19:30 UTC -> last check 14:31 ET  (nothing 14:30-16:00)

Also UTC: close_check, confirmation, digest, friday_wrap, macro_alert, midday_check, news_check,
pre_earnings, watchdog, weekly, week_ahead. The ET-anchored ones (morning, prescreener, canary,
synthetic_open, arms-open) were unaffected — which is why delivery looked fine. **The calendar gate
cannot catch this: it checks the DAY, not the hour.**
- **Fixed (owner's go-ahead):** all 15 are now `America/New_York` at `UTC hour − 4` (they were set
  under EDT), every one verified by READ-BACK, and `scripts/audit_cron_schedules.py` reports no
  unacknowledged weekday shift. **Every enabled StockPulz trigger is now ET-anchored.** Current ET
  times: watchdog 9:00 · premarket 8:45 · vix_check 10:00 · confirmation 10:30 · digest 11:00 ·
  news_check 12:00 · midday_check 12:30 · close_check 15:30 · pre_earnings 16:00 · eod_summary
  16:15 · macro_alert 17:00 (Mon-Thu) · friday_wrap 19:00 · weekly Sat 8:00 · week_ahead Sun 8:00.
- `price_alerts` went from 9:00-15:30 to **9:00-16:30 ET** (hours 9-16, :00/:30) so a check lands on
  the 16:00 close and one after it.
- ⚠️ `friday_wrap` at 19:00 ET is 00:00 UTC SATURDAY in winter. Harmless: cron-job.org evaluates the
  weekday in the job's own zone, and `run_friday_wrap` and the canary both read the ET date.
- **Rule: a market-timed job is scheduled in ET, never UTC.** A new cron-job.org job gets
  `America/New_York` unless there is a written reason otherwise.

### 🔴 Price alerts were only CHECKED on weekdays in the trading day — now around the clock for crypto (2026-11-14)

`check_all_alerts` is called by exactly three jobs — `run_confirmation`, `run_close_check`,
`run_price_alerts` — and all three were Monday-Friday, inside the session. Crypto trades 24/7 and
picks go out on Saturdays, so **a weekend crypto pick carried a stop alert that nothing looked at
until Monday morning.** Found by asking "are the jobs enough?" and reading the schedule next to the
callers; no monitor could see it, because nothing failed.
- **One mode, two behaviours, decided by the clock.** `agent._stock_session_open(now_et)` is True on
  a trading day 08:30-17:00 ET. Inside it `run_price_alerts` checks everything, as before. Outside
  it (evenings, nights, weekends, holidays) the run is **CRYPTO ONLY**: `check_all_alerts(...,
  ticker_filter=agent._is_crypto_ticker)`, the target-approach nudge and the watchlist move check
  filter to coins, and the equity pick-stop check is skipped.
- **Why crypto-only rather than "just run it all night":** the watchlist "moving X% today" check
  keys its dedup on the DATE, so on a Saturday it would re-announce Friday's stock move as today's.
- **A filtered check must never touch what it skipped.** `check_alerts` only prices and evaluates
  the accepted alerts; the write removes only alerts that fired, so a stock alert skipped on
  Saturday is still armed on Monday. Pinned by `test_a_skipped_alert_stays_armed`.
- **Triggers:** two new cron-job.org jobs dispatch `run_mode=price_alerts`, both ET-anchored:
  `StockPulz-alerts_nights` (every day, hours 17-23 and 0-8, at :15) and
  `StockPulz-alerts_weekend_days` (Sat+Sun, hours 9-16, at :15). No new MODE — `run_modes.py`, the
  canary's `_MODE_SCHEDULE` and the workflow resolver are untouched. `_is_crypto_ticker` reads the
  ONE canonical `CRYPTO_SYMBOLS`; a coin outside that map is treated as a stock off-hours.
- **🔴 The fix would have blinded a monitor.** `canary.check_silent_failures` read only the newest
  20 successful runs. With ~16 extra night runs a day those 20 would be nearly all alert checks and
  the daytime modes would go unread. Now `per_page=100`, capped at `_SILENT_SCAN_CAP = 60`.
  *A fix that adds runs can crowd a monitor's window just as one that removes observations can.*
- **🔴 Every `run_price_alerts` test must PIN the clock now** — it takes `now_et`, and the older
  stock cases force `_stock_session_open` True. An unpinned test would pass or fail by the hour the
  suite ran. Guard: `tests/test_offhours_alerts.py` (38 tests) + `TestTheScanWindowCoversAFullDay`;
  15 of 15 mutations caught.
- ⚠️ Not yet proven live: the first real off-hours run is the confirming observation — its log
  should read `CRYPTO ONLY (stock market closed)`.

### 🔴 "0 stops tighter than 3%" had never measured anything (found 2026-11-15)

The /admin actionability card printed `0 tighter than 3% (inside daily noise) · n=228`. Two things
were wrong with it, and together they made a clean-looking zero out of nothing:
- **The 3% was retired on 2026-08-23** in favour of each stock's own ATR; the constant lingered
  unused and the card kept quoting it.
- **Positions never store `atr_pct`** — neither `add_holding` nor `paper_buy` writes it — so
  `stop_distances` judged every one of the 228 "not assessed" and `tight` could only ever be 0.
  **Green because unchecked**, the shape this file keeps finding.
- **Fix:** the pick's own ledger row has carried the figure all along (`screen.atr_pct`).
  `actionability.atr_by_pick(rows)` builds `{(date, TICKER): atr}` from EVERY row (ATR is a fact
  about the ticker that day — production, control or arm), and `stop_distances(positions, atr_by)`
  joins on ticker + OPEN date. The card and the nightly metric now say `assessed` of `n`.
- **`tight_examples` feeds an ACT finding, so it is restricted to what can be acted on:** a
  position still OPEN whose stop the ENGINE published (`levels_source` in `pick`/`target`). A closed
  trade is history; a stop the bot substituted (`stop`/`both`) or the long-term `invalidation`
  level is not the engine's; an unrecorded source is not known to be. `tight` still counts all.
- **The finding's old fix text said "add a floor"** — advice REJECTED on 2026-08-23 (it widens
  stops on exactly the low-volatility names where a tight stop is right). Second time a nightly
  finding carried a rejected instruction; rewritten to say so. The pullback rules' stop is 1.5x ATR
  clamped 3-20%, so they cannot produce a tight stop unless the 20% cap binds.
- **Also fixed while there:** `analyse` joined positions to ANY non-control ledger row. Since the
  card began reading the live ledger (arm rows included), a tournament arm's row for the same
  ticker and day could supply the ARM's entry price as "the published entry". Production rows only.
- **🔴 The first live read then nearly manufactured five false engine findings.** 173 of 228
  were assessable and 11 were tight — but the five "open, engine's own stop" examples (ETR 1.12%
  vs a 1.63% daily range, CMPS, BWXT, ASND, MTSI) were tight only measured from the bot's FILL,
  which had landed near the stop after the price fell. The engine's stop was a normal distance
  below the entry it PUBLISHED. Two questions, now kept apart: `tight` = what the holder actually
  risked (from the fill); `engine_tight` = the published stop vs the published entry, and ONLY that
  feeds `tight_examples`. No production pick row to compare with means it cannot be judged.
  **Rule: a number derived from the bot's fill describes the fill. Before it becomes a finding
  about the engine, re-derive it from what the engine published.**
- **And the refinement recreated the trap one level down**: "0 published too tight" did not say
  out of how many. `engine_assessed_open` now does. **Live read 2026-11-15 (`76db89b`): 228 stops,
  173 assessable, 11 tight from the fill; 65 open positions' published stops judged, 0 too tight.**
  No finding is raised. *Every count that can be zero needs its denominator beside it.*
- Guard: `tests/test_actionability.py` (39 tests); 8 + 3 + 1 mutations caught, incl. the original bug.

### 🔴🔴 `_download_prices` returned NOTHING for five months — five features never ran (found 2026-11-15)

`agent._download_prices` called `yf.download`, but agent.py imports yfinance only INSIDE other
functions. Every call since `f71cb88` (2026-06-08) raised NameError into `except Exception:
return {}`. Found by **pyflakes — the only undefined name in the repo** — then confirmed at
runtime and in 6 of 6 midday logs (`run_midday_check: price fetch returned empty`).
- **Never worked:** the whole **midday check** (hold/fold, the portfolio drawdown alert — which
  exists ONLY there — health digest, stale positions, cash note, correlation), **tax-loss harvest**
  nudges, the **Friday wrap's unrealised P&L** (always $0), **"X% from your target"** nudges, and
  **pick entry-zone alerts** (no `kind: entry` alert existed for any user). Stop-hit alerts were
  unaffected — the 3:30 PM close check gets prices another way.
- **Why nothing caught it:** every test STUBBED `_download_prices`. *A stub that replaces the
  function under suspicion certifies it.* Owner chose to switch all five on (2026-11-15).
- **Fix:** the import, plus a printed line when a fetch fails (an empty dict was invisible).
  **Guard: `tests/test_no_undefined_names.py` runs pyflakes over every project file** and fails on
  any undefined name (pyflakes is now in requirements.txt, so CI and self-heal have it), and
  drives the REAL `_download_prices` with only yfinance stubbed.
- ⏳ **First live runs:** tax-loss harvest Sun 2026-11-15 14:00 UTC (its 1st/15th Nov-Dec cron) —
  expect a "Year-End Tax Tip" to users holding losers; midday check Mon 12:30 ET.

**Same sweep, smaller fixes:** the weekly evaluator report was invalid Telegram HTML (score band
`<70` read as a tag → whole report sent as plain text) — labels are now escaped; the evaluator
now says how many matured picks it could not price (WBD x5, KVUE, GBTG, some coins); the Markets
tab's dollar index used `^DXY`, which Yahoo does not have — now `DX-Y.NYB`; and the Full Sweep's
`/paper` was not a command, so it fell through to the natural-language handler (a Claude call per
run) — now `PAPER PORTFOLIO`. Guard: `tests/test_quiet_corner_fixes.py`. 8 of 8 mutations caught.

### Automatic pick alerts expire after ONE WEEK (owner's call, 2026-11-15)

`_auto_set_pick_alerts` created a stop / entry / invalidation alert for every pick, for every user
who did not hold the ticker, every morning — and nothing ever removed them. Measured on the fixed
drawer: **76 to 119 alerts per real user, the oldest from May**, and two of the three real users
hold no positions at all, so every one of theirs was for a pick they never bought. Any could still
send a Telegram alert months later.
- **Rule: `price_alert_manager.AUTO_ALERT_MAX_AGE_DAYS = 7`, for every kind.** An automatic alert
  protects a decision that can still be made; once the pick has left the morning brief, it is over.
  A 30-day / 180-day "pick's own horizon" rule was offered and declined — it left 61-93 per user.
- **Never expired:** a MANUAL alert; an automatic alert on a ticker the user HOLDS (trade log open
  positions); an alert whose `set_at` cannot be read (unmeasurable is not stale). A user whose
  holdings cannot be read is skipped whole. `_history_*` keys are never touched.
- Old alerts carry a NAIVE `set_at`, always written as UTC — `_set_at` reads it that way.
- Runs in `run_morning` as `agent._prune_stale_pick_alerts()`, **before** `_auto_set_pick_alerts`,
  so a ticker picked again today is re-armed at today's levels. One atomic mutate; nothing written
  when nothing is stale; never raises.
- ⚠️ Accepted trade-off: someone who bought a pick WITHOUT logging it in the app loses its
  automatic stop alert after a week.
- Guard: `tests/test_alert_expiry.py` (16 tests); 9 of 10 mutations caught, the tenth (dropping the
  `_history_` skip) is behaviour-preserving because history entries are never marked `auto`.
- **Legacy alerts the rule cannot see (2026-11-15).** Alerts the morning run created in May 2026
  predate the `auto` marker, so they read as hand-set and never expire. One real user had 15
  (same-second pairs, five near-identical CVX levels), holding no positions. Removed once by
  `scripts/remove_legacy_alerts.py` (run 43690727921): exactly 15 matched and were deleted, 97
  remain, backup in Supabase `price_alerts.<uid>.before_cleanup_2026-11-15.json`. Three round-number
  alerts from the same days were left as probably hand-set. The one-off workflow was deleted after
  the run; **the list in that script is specific to that review — do not re-point it at another
  user.** If more unmarked system alerts turn up, review them by hand the same way.
- ⏳ First real run is Mon 2026-11-16 07:00 ET; its log line reads
  `_prune_stale_pick_alerts: expired N automatic alert(s)`. Expect roughly 119→43, 112→37, 76→19.

### 🔴 The /admin user drawer never showed a single alert (found 2026-11-15)

`admin_user_detail` imported `PriceAlertManager` — a class that has never existed in
`price_alert_manager.py` — inside a bare `try/except: pass`, so every user's Alerts tab read
"No active alerts" whatever was stored. Found while checking which alerts the first overnight
crypto-only run had fired, because the drawer said there were none at all. It now reads
`_load_alerts()` and adds `price` (the drawer renders `a.price`; the store calls it `target`), and a
failure prints instead of passing. Same class as the two names called-but-never-imported in agent.py:
**a swallowed ImportError is a feature that silently does nothing.** Guard:
`tests/test_admin_user_alerts.py`, verified failing against the old import.

### 🔴🔴 THE LEDGER HAD ALREADY BROKEN THE GIST — twelve days of unmanaged positions (found 2026-11-14)

The "1 MB wall around 11-26" was the wrong model. **The Gist API returns files ALPHABETICALLY and
stops sending content once the whole RESPONSE passes ~900 KB**: every file after that point comes
back `truncated: true` with EMPTY content, however small. `pick_ledger_2026.json` (803 KB) pushed the
gist past it on **2026-11-02**, and from then on `synthetic_state_*`, `traffic_hours`, `user_*`,
`weekly_picks`... all came back empty from a bare `files[name]["content"]` read.
- **What it cost:** `synthetic_user._state` read its state that way and swallowed errors into `{}`,
  so every run saw NO tracked positions — and `manage` then SAVED the emptiness back. Measured from
  gist revisions: **38 tracked positions on 11-02 22:13 UTC → 0 at 22:37.** Twelve days of runs
  reported success while nothing was sold at target, stop or time stop. Every tournament arm's
  paper book froze at its 8-position cap (`HOLD — max_positions (8 open)` daily), so **the Phase 2
  equity curves after 11-02 measure a frozen book, not the strategies.**
- **Why no test caught it:** every bot test STUBBED `_state`. *A stub more permissive than
  production certifies bugs* — the real reader never met a truncated response until now.
- **Fixes (all in one change):**
  1. **The ledger left the Gist.** `pick_ledger.py` is now its ONE storage layer: one row per MONTH
     under `pick_ledger_monthly.json` — on Supabase rows in `user_records` (chat_id = `YYYY-MM`) with
     the table's compare-and-swap, so the evaluator and the arms can append concurrently. Every save
     merges by key on a fresh read and is only reported done after a READ-BACK. Rows route by their
     own ET date, not the clock. A load that cannot read RAISES `LedgerUnreadable`; a silent
     fallback to the Gist while SUPABASE_* is set is REFUSED. `evaluate_picks._load_ledger`/
     `_save_ledger` keep their shapes (the shard is now an append buffer), so run_arms and
     analyze_engine are unchanged callers.
  2. **Every direct Gist reader is truncation-safe**: `synthetic_user._state`/`_raw_picks`,
     `config_manager.load_picks`/`get_config` all go through `storage._gist_content`. Guard:
     `test_no_reader_takes_gist_content_on_trust` (AST).
  3. **An unreadable bot state STOPS the run** (`StateUnreadable`, exit 1, owner DM) — every phase
     ends by writing state back, which is what turned a read glitch into lost tracking.
  4. **On a bot-only account the ACCOUNT is the record of what to manage**, not the state file:
     `_manage_account` adopts the account's own positions (real only if `source == synthetic`), and
     logs loudly when it had to. Never on a real person's account (`_is_bot_only` excludes the
     owner). An adopted paper position's horizon comes from its `levels_source`
     (`invalidation*` = long-term), so losing the state cannot expire a long-term hold at 30 days.
  5. **`/admin` actionability was grading a three-month-old ledger**: it read `pick_ledger*.json`
     by name through the backend, which on Render is Supabase's frozen Aug-19 copy. It now reads
     through `pick_ledger.load_rows()`. Its numbers will change — that is the fix showing.
- **The move is one-time and verified:** `evaluate_picks.yml` dispatch input `ledger_migration`
  = `copy` (copy + verify every legacy row) then `copy-and-remove` (deletes `pick_ledger.json` +
  `pick_ledger_2026.json` from the Gist ONLY after every row is read back; refused on a Gist-only
  store). Deleting is recoverable from the Gist's revision history. Until removal, reads merge the
  legacy files, de-duplicated by key.
- Guards: `tests/test_pick_ledger.py`, `tests/test_gist_truncation_readers.py`; 12 + 12 mutations
  caught. **Rule: never read `files[name]["content"]` from the Gist API — use
  `storage._gist_content`. A bare read works only until the gist grows, then fails silently.**
- ✅ **DONE 2026-11-14 (runs 43677163008 copy, 43677979143 copy-and-remove):** 1,629 rows copied
  and verified (2026-08 276 · 09 427 · 10 633 · 11 293), `pick_ledger.json` + `pick_ledger_2026.json`
  deleted from the Gist. Gist now **377 KB, zero files truncated** in the API response. Reads no
  longer look for the legacy files (`load_rows(include_legacy=False)` by default).
- 🔴 **The tracking loss went back further than 11-02.** A dry-run `manage` on CI (run 43678080245)
  found the test account holding **117 untracked real positions** — some opened in August, 101
  days old — and 8 paper; each tournament arm had lost its whole book (8 · 8 · 5). The
  swallow-to-`{}` read had been dropping tracking on every read glitch, long before the Gist grew.
  The first real `manage` runs (Mon 2026-11-16) close what is past its level or time stop:
  dry run says **77 real (12 target · 36 stop · 29 time) + 8 paper** on the test account, plus
  ~10 across the arms. Expect one large owner DM, and an exit mix on /admin that jumps — those
  exits are late, and the `stop` ones fill well past their stops.

### 🔴 `<SYM>-USD` is the wrong Yahoo symbol for seven coins — `price_checker.yf_symbol()` (2026-11-15)

Checked every coin in `_SYMBOL_TO_CG_ID` against CoinGecko. `<SYM>-USD` returned
NOTHING for UNI, HYPE, SUI, APT, PEPE, and a DIFFERENT coin for **ARB** ($0.0006 vs
$0.13) and **TON** ($0.002 vs $1.07) — the bare-"BTC"-is-$28 class again. Yahoo lists
them as numbered symbols (`SUI20947-USD`, `TON11419-USD`, …), now in
`price_checker.YF_CRYPTO_SYMBOLS`, each verified within 1% of CoinGecko.
- **`price_checker.yf_symbol(ticker, crypto=False)` is the ONE mapping.** Twenty sites
  built `f"{t}-USD"` by hand; all route through it now. `tests/test_yf_symbol.py`
  AST-scans every project file and fails on a hand-built `-USD` symbol.
- **Worst site: `webhook._backtest_fetch_prices` tried the BARE symbol first.** Bare
  `BTC` is a real ~$30 Yahoo instrument, so `/api/miniapp/close_on_date` priced a
  past-dated crypto buy (Log Position → Total invested → a past date) ~2,000x too low,
  and the crypto pick backtest read the same wrong series. A known coin now asks for
  its own symbol only.
- **The evaluator re-scores every report**, so the next weekly report includes SUI/UNI/HYPE
  picks for the first time and re-scores any ARB/TON picks on the right coin — its
  numbers move for that reason, not because anything about the picks changed.
- **MATIC is deliberately unmapped**: renamed POL; Yahoo carries only POL, which is not
  the token CoinGecko's `matic-network` prices.
- Live prices were mostly unaffected — CoinGecko is the primary source and Yahoo the
  fallback — but `_download_prices` (midday check, tax harvest) is Yahoo-only.

### 🔴 A blank account read emptied the bot's record — 8 positions orphaned for 3 months (found 2026-11-15)

On **2026-08-19 16:32 UTC**, the synthetic user's first `manage` run against Supabase
(reads blocked that day, `[storage] Using SupabaseBackend.` in run 32276433897) read the
OWNER's account as empty — `load_user_trade_log` swallows a failed read into
`{"open": []}` — so `_manage_account` treated all eight legacy bot positions (AVTR,
MTB, IRM, GD, PKG, RTX, KO, PPL, opened 07-15…07-29 before the test-account split)
as "already closed" and saved an empty `synthetic_state.json`. Gist revision history
shows the list → `[]` two seconds apart. The owner's account is never re-adopted (the
bot must not take over a human's positions), so nothing managed them again; from
2026-11-15 they would also have fed the newly working midday check.
- **Fix: a tracked position is dropped only when the account read HAS ROWS** (open or
  closed, or paper positions or history). An entirely blank read keeps the record and
  says so in the run's events. Guard: `tests/test_blank_read_keeps_tracking.py`, 4 of 4
  mutations caught, including that a genuine close is still dropped.
- **The eight were restored to `synthetic_state.json` on 2026-11-15** so the normal
  time stop closes them as `expired` (no timeframe = short-term, 30 days; all 109+ days).
- **Rule: "not in the read" is not "closed".** Before deleting tracking on an absence,
  require evidence the read could have seen it — the same standard as any negative
  claim in this file.

### A coin stored as a stock — BNB retyped once (2026-11-15)

The owner's BNB position (logged 2026-05-26) carried `asset_type: "stock"` — it predates
the 2026-06-26 rule that types a position from `CRYPTO_SYMBOLS`. Price was unaffected
(lookups recognise BNB by name); grouping by type was not. `scripts/fix_asset_type.py`
(run 43783177053) found exactly that one trade across every real user's open and
closed trades, retyped it and read it back; confirmed through `/admin`. The workflow was
deleted after the run. **Deliberately NOT a reader-side rule** ("a known coin ticker is
always crypto"): real stocks share coin tickers (NYSE `SOL` is Emeren), so the stored
type stays authoritative and new positions are typed correctly at write time.

### The sell checks moved to cron-job.org — GitHub fired one of seven a day (2026-11-16)

`synthetic_user.yml` (`0 14-20 * * 1-5`) and `ab_arms.yml` (`15 14-20 * * 1-5`) each asked GitHub
for seven `manage` runs a weekday. Measured 10-14 → 11-13: GitHub ran one or two, and from
November only ONE, at 4-6 PM ET — sometimes after the close. A stop or target crossed during the day
was acted on only if the price was still there that evening.
- **Now cron-job.org, ET-anchored, weekdays:** `8873760` **StockPulz-synthetic_manage** at
  `0 10-16` and `8873751` **StockPulz-arms_manage** at `15 10-16`, both POSTing
  `{"ref":"main","inputs":{"phase":"manage","dry_run":"false"}}`. **`dry_run` must be passed for the
  arms** — that workflow's dispatch default is `"true"`, so a bare `phase` writes nothing.
- Both jobs were CLONED from the existing open jobs in the console, so the stored token was reused
  and never handled. Verified by read-back after reload, and the list showed no stray copies.
- **The GitHub crons were removed** (both on and beside the cron-job.org jobs would run manage twice
  in some hours), and each workflow now has a `concurrency` group with `cancel-in-progress: false`:
  open and manage both read state, trade and write it back, so two at once could sell a position
  twice or lose a record. Guards in `test_synthetic_open_is_not_double_scheduled.py` and
  `test_tournament_arms.py`.
- ⚠️ Nothing watches these two triggers. If either job is deleted, positions stop being sold and no
  check notices — the same residual as the canary's own trigger.
- ⚠️ Console trap hit while doing it: dumping every `input[type=text]` value on a job's edit page
  prints the stored Authorization header. Read fields by NAME and report only the token's length.
