# Practice benchmark (all 200 puzzles, from scratch)

- solved: 200/200 valid, failed: 0, invalid: 0
- **total instructions (practice score): 34,708**
- average/puzzle: 173.54, min 1, max 410
- lower-bound sum: 5,288 (ratio 6.564x, overhead 29,420)
- target coverage: 5288/5288 (100.00%)
- runtime: 1550.1s, peak RSS: {'self_mb': 20.9, 'max_child_mb': 70.6}

## Stage totals (same puzzles, same metric)

| stage | total instructions |
|---|---:|
| poolc notebook config only | 35,723 |
| best constructor candidate (initial) | 35,092 |
| + rewrite | 35,010 |
| + LNS (final) | 34,708 |

## By family

| family | n | score | lower_bound | overhead | avg |
|---|---:|---:|---:|---:|---:|
| independent | 45 | 12,718 | 1,307 | 11,411 | 282.62 |
| mixed | 48 | 10,280 | 1,356 | 8,924 | 214.17 |
| multiplicative | 40 | 4,387 | 1,161 | 3,226 | 109.67 |
| shared | 51 | 7,273 | 1,428 | 5,845 | 142.61 |
| tiny | 16 | 50 | 36 | 14 | 3.12 |

## By design tier

| tier | n | score | lower_bound | overhead | avg |
|---|---:|---:|---:|---:|---:|
| easy | 16 | 50 | 36 | 14 | 3.12 |
| hard | 170 | 34,089 | 5,105 | 28,984 | 200.52 |
| medium | 14 | 569 | 147 | 422 | 40.64 |
