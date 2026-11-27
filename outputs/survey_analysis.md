# Survey analysis report

## Snapshot

- Responses: **37**; paid-price respondents: **36**; self-made responses excluded from price/elasticity estimates: **1**.
- Mean usual paid price: **Rs 91.81** (median Rs 74.50; respondent-bootstrap 95% CI for mean Rs 71.70–115.84).
- Mean finite stated extra willingness: **Rs 5.16** among 31 numeric answers; mean discount requested off usual hours: **Rs 5.61**.
- Most commonly selected time period: **Morning (before noon)** (45.9%).
- Survey-implied retention elasticity: **7.276** (respondent-bootstrap 95% interval 4.678–11.501); configured simulation beta is **-7.276**.
- Right-censored “any amount” answers: **5**; they count as retained at all finite observed thresholds.

## Tables and charts

Numeric summaries, categorical distributions, time-period/hour summaries, time-period cross-tabs, association diagnostics, respondent-bootstrap estimates, and the empirical retention curve are saved as CSV tables beside this report. PNG charts are in `survey_figures/`: price distribution, willingness/discount/time pie charts, time-by-hour, willingness by time, premium-share scatter, empirical versus fitted retention, and bootstrap elasticity uncertainty.

## What these responses can and cannot explain

The responses describe stated prices, usual coffee times, price premiums respondents say they would tolerate, and discounts they report needing at unusual times. They can suggest which customer segments or time periods merit testing. They do **not** show actual purchase decisions at randomized prices, so they cannot establish causal price effects or identify revealed-demand elasticity. Cross-tabs and rank correlations are descriptive; small-sample tests are exploratory, not proof of relationships or causes.

The base-price ranges use their midpoint; the self-made response is excluded from paid-price calculations. “Any amount” is treated as right-censored. All outputs omit personal identifiers. The survey is self-selected and has only 37 responses.
