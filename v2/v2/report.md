# LLM FHIR Eval v2 results

## Headline

| Model | Hidden (20) | 95% CI | Public (52) | 95% CI | Cost public+hidden | Cost per correct |
|---|---|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 20/20 | 100% to 100% | 50/52 | 86% to 100% | $201.95 | $2.89 |
| openai/gpt-6.2-sol | 19/20 | 90% to 100% | 47/52 | 75% to 98% | $11.32 | $0.17 |
| anthropic/claude-opus-5.5 | 17/20 | 50% to 100% | 47/52 | 70% to 98% | $126.51 | $1.98 |
| openai/gpt-6.2-astra | 18/20 | 80% to 100% | 47/52 | 75% to 98% | $31.67 | $0.49 |
| google/gemini-4-neon | 18/20 | 80% to 100% | 47/52 | 73% to 97% | $129.86 | $2.00 |
| google/gemini-3.8-flash | 16/20 | 67% to 100% | 45/52 | 69% to 95% | $47.76 | $0.78 |
| anthropic/claude-sonnet-5.5 | 19/20 | 90% to 100% | 45/52 | 71% to 96% | $43.83 | $0.68 |
| google/gemini-4-argon | 14/20 | 47% to 100% | 41/52 | 57% to 90% | $39.87 | $0.72 |
| anthropic/claude-haiku-5.5 | 14/20 | 44% to 100% | 35/52 | 42% to 79% | $23.45 | $0.48 |
| openai/gpt-6-luna | 10/20 | 11% to 100% | 30/52 | 34% to 81% | $1.32 | $0.03 |

## Public by tier (M = full history 300 chains, L = full history 1,000, Lm = month-scoped on 1,000, XLm = same Lm questions plus 1,000 older chains)

| Model | M (10) | L (18) | Lm (12) | XLm (12) |
|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 9 | 17 | 12 | 12 |
| openai/gpt-6.2-sol | 10 | 13 | 12 | 12 |
| anthropic/claude-opus-5.5 | 8 | 15 | 12 | 12 |
| openai/gpt-6.2-astra | 10 | 13 | 12 | 12 |
| google/gemini-4-neon | 8 | 15 | 12 | 12 |
| google/gemini-3.8-flash | 9 | 13 | 12 | 11 |
| anthropic/claude-sonnet-5.5 | 9 | 13 | 12 | 11 |
| google/gemini-4-argon | 7 | 10 | 12 | 12 |
| anthropic/claude-haiku-5.5 | 7 | 6 | 11 | 11 |
| openai/gpt-6-luna | 6 | 6 | 9 | 9 |

## Public plus hidden by family

| Model | anti_join (13) | bitemporal (13) | ccda (15) | financial_levels (7) | lifecycle_count (11) | lifecycle_money (13) |
|---|---|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 13 | 13 | 15 | 6 | 11 | 12 |
| openai/gpt-6.2-sol | 11 | 13 | 15 | 3 | 11 | 13 |
| anthropic/claude-opus-5.5 | 13 | 13 | 13 | 3 | 10 | 12 |
| openai/gpt-6.2-astra | 11 | 13 | 15 | 3 | 11 | 12 |
| google/gemini-4-neon | 13 | 13 | 15 | 1 | 11 | 12 |
| google/gemini-3.8-flash | 13 | 10 | 15 | 1 | 10 | 12 |
| anthropic/claude-sonnet-5.5 | 12 | 12 | 15 | 3 | 10 | 12 |
| google/gemini-4-argon | 13 | 8 | 15 | 0 | 8 | 11 |
| anthropic/claude-haiku-5.5 | 12 | 7 | 14 | 2 | 5 | 9 |
| openai/gpt-6-luna | 11 | 7 | 7 | 0 | 5 | 10 |

## Matched scale panel (public + hidden): same questions and window, 1,000 extra out-of-window claims

| Model | Lm correct | XLm correct | Pairs flipped (Lm right, XLm wrong / reverse) | Median bytes Lm | Median bytes XLm | Cost Lm | Cost XLm |
|---|---|---|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 17/17 | 17/17 | 0 / 0 | 74 KB | 95 KB | $13.24 | $14.93 |
| openai/gpt-6.2-sol | 17/17 | 17/17 | 0 / 0 | 50 KB | 50 KB | $0.89 | $0.89 |
| anthropic/claude-opus-5.5 | 17/17 | 17/17 | 0 / 0 | 74 KB | 74 KB | $5.98 | $6.00 |
| openai/gpt-6.2-astra | 17/17 | 17/17 | 0 / 0 | 47 KB | 47 KB | $3.17 | $3.03 |
| google/gemini-4-neon | 17/17 | 17/17 | 0 / 0 | 131 KB | 139 KB | $10.27 | $11.73 |
| google/gemini-3.8-flash | 17/17 | 16/17 | 1 / 0 | 223 KB | 255 KB | $3.46 | $3.51 |
| anthropic/claude-sonnet-5.5 | 17/17 | 16/17 | 1 / 0 | 128 KB | 128 KB | $3.81 | $4.92 |
| google/gemini-4-argon | 16/17 | 16/17 | 0 / 0 | 72 KB | 71 KB | $2.70 | $2.74 |
| anthropic/claude-haiku-5.5 | 16/17 | 16/17 | 0 / 0 | 140 KB | 143 KB | $1.21 | $1.21 |
| openai/gpt-6-luna | 13/17 | 13/17 | 0 / 0 | 54 KB | 54 KB | $0.11 | $0.11 |

## Run-to-run agreement (8 public L items rerun with different page splits)

| Model | Same verdict | Correct both | Run 1 | Run 2 |
|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 8/8 | 8 | 8 | 8 |
| openai/gpt-6.2-sol | 7/8 | 4 | 5 | 4 |
| anthropic/claude-opus-5.5 | 6/8 | 6 | 8 | 6 |
| openai/gpt-6.2-astra | 8/8 | 5 | 5 | 5 |
| google/gemini-4-neon | 7/8 | 7 | 7 | 8 |
| google/gemini-3.8-flash | 6/8 | 4 | 5 | 5 |
| anthropic/claude-sonnet-5.5 | 4/8 | 4 | 6 | 6 |
| google/gemini-4-argon | 3/3 | 2 | 2 | 2 |
| anthropic/claude-haiku-5.5 | 6/8 | 3 | 3 | 5 |
| openai/gpt-6-luna | 5/8 | 1 | 4 | 1 |

## Failure taxonomy (public + hidden)

| Model | correct | wrong answer | wrong answer (read household member) | wrong patient (used household data) | abstained | output cap | token budget | context overflow (400) | infra error | other error |
|---|---|---|---|---|---|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 70 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| openai/gpt-6.2-sol | 66 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| anthropic/claude-opus-5.5 | 64 | 7 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| openai/gpt-6.2-astra | 65 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| google/gemini-4-neon | 65 | 0 | 0 | 0 | 1 | 6 | 0 | 0 | 0 | 0 |
| google/gemini-3.8-flash | 61 | 5 | 2 | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| anthropic/claude-sonnet-5.5 | 64 | 7 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| google/gemini-4-argon | 55 | 4 | 2 | 0 | 0 | 0 | 0 | 0 | 11 | 0 |
| anthropic/claude-haiku-5.5 | 49 | 16 | 0 | 0 | 2 | 2 | 0 | 3 | 0 | 0 |
| openai/gpt-6-luna | 40 | 25 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | 0 |

## Efficiency (public + hidden)

| Model | Median calls | Median KB read | Median evidence coverage | Read household member's resources |
|---|---|---|---|---|
| anthropic/claude-fable-5.2 | 10 | 136 | 1.00 | 2/72 |
| openai/gpt-6.2-sol | 6 | 63 | 1.00 | 0/72 |
| anthropic/claude-opus-5.5 | 6 | 145 | 1.00 | 1/72 |
| openai/gpt-6.2-astra | 4 | 59 | 1.00 | 0/72 |
| google/gemini-4-neon | 12 | 195 | 1.00 | 0/72 |
| google/gemini-3.8-flash | 10 | 278 | 1.00 | 24/72 |
| anthropic/claude-sonnet-5.5 | 6 | 188 | 1.00 | 18/72 |
| google/gemini-4-argon | 4 | 114 | 1.00 | 13/72 |
| anthropic/claude-haiku-5.5 | 3 | 269 | 1.00 | 0/72 |
| openai/gpt-6-luna | 5 | 230 | 1.00 | 0/72 |
