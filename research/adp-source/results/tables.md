## 2021 excluded

Round 1 of the 2021 ESPN record: 8 QB, 4 RB. Round 9: 9 K, 1 QB, 1 WR, 1 RB.

## Draft dates and FFC windows

| year | draft (UTC) | FFC mock window | FFC drafts |
|---|---|---|---|
| 2020 | 2020-09-06 13:30 | 2020-08-25 to 2020-09-01 | 2667 |
| 2022 | 2022-09-04 14:00 | 2022-08-31 to 2022-09-04 | 2112 |
| 2023 | 2023-09-03 13:45 | 2023-08-30 to 2023-09-01 | 1104 |
| 2024 | 2024-08-25 13:30 | 2024-08-30 to 2024-09-01 | 742 |
| 2025 | 2025-08-24 13:30 | 2025-08-25 to 2025-09-01 | 2017 |

## Coverage (drafted QB/RB/WR/TE)

| year | source | drafted | priced_in_source | cov rd 1-4 | cov rd 5-8 | cov rd 9-12 | cov rd 13-16 | cov all |
|---|---|---|---|---|---|---|---|---|
| 2020 | FFC | 168 | 192 | 100% | 100% | 100% | 84% | 98% |
| 2020 | ESPN | 168 | 415 | 100% | 100% | 98% | 72% | 95% |
| 2020 | FP_AVG | 168 | 272 | 100% | 100% | 100% | 100% | 100% |
| 2022 | FFC | 168 | 169 | 100% | 100% | 87% | 60% | 90% |
| 2022 | ESPN | 168 | 183 | 100% | 100% | 91% | 64% | 92% |
| 2022 | Sleeper | 168 | 242 | 100% | 100% | 96% | 92% | 98% |
| 2022 | FP_AVG | 168 | 278 | 100% | 100% | 100% | 100% | 100% |
| 2023 | FFC | 166 | 166 | 100% | 100% | 93% | 48% | 89% |
| 2023 | ESPN | 166 | 419 | 100% | 100% | 98% | 55% | 92% |
| 2024 | FFC | 168 | 161 | 100% | 100% | 85% | 54% | 89% |
| 2024 | ESPN | 168 | 416 | 100% | 100% | 98% | 46% | 92% |
| 2024 | Sleeper | 168 | 280 | 100% | 100% | 100% | 100% | 100% |
| 2024 | FP_AVG | 168 | 306 | 100% | 100% | 100% | 100% | 100% |
| 2025 | FFC | 167 | 184 | 100% | 100% | 89% | 72% | 93% |
| 2025 | ESPN | 167 | 407 | 100% | 100% | 93% | 60% | 92% |
| 2025 | Sleeper | 167 | 267 | 100% | 100% | 100% | 96% | 99% |
| 2025 | FP_AVG | 167 | 301 | 100% | 100% | 100% | 100% | 100% |

## Part 1: pick-position error (drafted QB/RB/WR/TE)

### A: FFC vs ESPN, 5 drafts | common set

MAE, picks:

| band | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| all | 749 | 14.2 | 14.5 | 11.5 |
| rd 1-4 | 240 | 6.1 | 4.9 | 4.7 |
| rd 5-8 | 240 | 14.6 | 13.2 | 11.6 |
| rd 9-12 | 204 | 18.3 | 23.7 | 17.2 |
| rd 13-16 | 65 | 30.1 | 25.2 | 18.8 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 10.0 | 3.0 | 0.929 |
| ESPN | 9.0 | -5.8 | 0.951 |
| mean(FFC,ESPN) | 7.8 | -1.4 | 0.957 |

Per draft:

| year | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| 2020 | 159 | 13.0 | 14.8 | 11.1 |
| 2022 | 148 | 16.4 | 14.8 | 13.1 |
| 2023 | 146 | 12.6 | 15.4 | 11.1 |
| 2024 | 146 | 15.6 | 13.0 | 11.2 |
| 2025 | 150 | 13.5 | 14.3 | 11.2 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 749 | players | 0.2 | -1.0 | 1.5 |
| ESPN | FFC | rd 9-12 | 204 | players | 5.4 | 2.5 | 8.5 |
| ESPN | FFC | rd 13-16 | 65 | players | -5.0 | -10.5 | 1.4 |
| mean(FFC,ESPN) | FFC | all | 749 | players | -2.7 | -3.4 | -2.0 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 204 | players | -1.1 | -2.9 | 0.6 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 65 | players | -11.3 | -15.3 | -7.3 |
| mean(FFC,ESPN) | ESPN | all | 749 | players | -2.9 | -3.7 | -2.1 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 204 | players | -6.5 | -8.4 | -4.7 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 65 | players | -6.3 | -11.4 | -2.0 |
| mean(FFC,ESPN) | FFC | all | 749 | drafts | -2.7 | -3.6 | -1.8 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 65 | drafts | -11.3 | -15.4 | -6.8 |
| mean(FFC,ESPN) | ESPN | all | 749 | drafts | -2.9 | -3.8 | -2.0 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 65 | drafts | -6.3 | -8.9 | -4.0 |
| ESPN | FFC | all | 749 | drafts | 0.2 | -1.5 | 2.0 |
| ESPN | FFC | rd 13-16 | 65 | drafts | -5.0 | -10.7 | 2.0 |

### A: FFC vs ESPN, 5 drafts | fallback set

MAE, picks:

| band | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| all | 837 | 16.6 | 17.2 | 14.1 |
| rd 1-4 | 240 | 6.1 | 4.9 | 4.7 |
| rd 5-8 | 240 | 14.6 | 13.2 | 11.6 |
| rd 9-12 | 229 | 23.0 | 27.3 | 20.7 |
| rd 13-16 | 128 | 29.0 | 29.8 | 24.4 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 12.1 | -0.5 | 0.933 |
| ESPN | 11.0 | -9.3 | 0.951 |
| mean(FFC,ESPN) | 9.0 | -4.1 | 0.955 |

Per draft:

| year | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| 2020 | 168 | 13.8 | 16.0 | 12.0 |
| 2022 | 168 | 19.3 | 17.4 | 15.0 |
| 2023 | 166 | 15.2 | 17.0 | 13.3 |
| 2024 | 168 | 18.3 | 16.0 | 13.6 |
| 2025 | 167 | 16.7 | 19.7 | 16.6 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 837 | players | 0.6 | -0.7 | 1.9 |
| ESPN | FFC | rd 9-12 | 229 | players | 4.3 | 1.3 | 7.5 |
| ESPN | FFC | rd 13-16 | 128 | players | 0.8 | -4.3 | 7.2 |
| mean(FFC,ESPN) | FFC | all | 837 | players | -2.6 | -3.5 | -1.5 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 229 | players | -2.3 | -4.3 | -0.3 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 128 | players | -4.5 | -8.7 | 1.0 |
| mean(FFC,ESPN) | ESPN | all | 837 | players | -3.2 | -4.0 | -2.4 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 229 | players | -6.6 | -8.4 | -4.9 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 128 | players | -5.4 | -8.3 | -2.6 |
| mean(FFC,ESPN) | FFC | all | 837 | drafts | -2.6 | -4.0 | -1.1 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 128 | drafts | -4.5 | -8.3 | -0.4 |
| mean(FFC,ESPN) | ESPN | all | 837 | drafts | -3.2 | -3.7 | -2.6 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 128 | drafts | -5.4 | -7.6 | -3.3 |
| ESPN | FFC | all | 837 | drafts | 0.6 | -1.3 | 2.5 |
| ESPN | FFC | rd 13-16 | 128 | drafts | 0.8 | -4.8 | 6.1 |

### Aclean: FFC vs ESPN, the 2 drafts whose FFC window closed before draft day (2020, 2023) | common set

MAE, picks:

| band | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| all | 305 | 12.8 | 15.1 | 11.1 |
| rd 1-4 | 96 | 5.5 | 4.8 | 4.4 |
| rd 5-8 | 96 | 13.1 | 12.7 | 10.7 |
| rd 9-12 | 84 | 16.1 | 26.0 | 17.3 |
| rd 13-16 | 29 | 26.9 | 25.7 | 17.1 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 8.8 | 2.6 | 0.940 |
| ESPN | 9.0 | -6.7 | 0.951 |
| mean(FFC,ESPN) | 7.5 | -2.1 | 0.960 |

Per draft:

| year | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| 2020 | 159 | 13.0 | 14.8 | 11.1 |
| 2023 | 146 | 12.6 | 15.4 | 11.1 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 305 | players | 2.3 | 0.4 | 4.3 |
| ESPN | FFC | rd 9-12 | 84 | players | 10.0 | 5.3 | 14.9 |
| ESPN | FFC | rd 13-16 | 29 | players | -1.2 | -10.3 | 10.6 |
| mean(FFC,ESPN) | FFC | all | 305 | players | -1.7 | -2.9 | -0.5 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 84 | players | 1.2 | -1.2 | 3.9 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 29 | players | -9.8 | -16.9 | -2.9 |
| mean(FFC,ESPN) | ESPN | all | 305 | players | -4.0 | -5.2 | -2.7 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 84 | players | -8.7 | -11.5 | -5.7 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 29 | players | -8.6 | -17.3 | -1.2 |

### Aclean: FFC vs ESPN, the 2 drafts whose FFC window closed before draft day (2020, 2023) | fallback set

MAE, picks:

| band | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| all | 334 | 14.5 | 16.5 | 12.6 |
| rd 1-4 | 96 | 5.5 | 4.8 | 4.4 |
| rd 5-8 | 96 | 13.1 | 12.7 | 10.7 |
| rd 9-12 | 88 | 18.1 | 27.7 | 19.0 |
| rd 13-16 | 54 | 27.0 | 25.9 | 20.3 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 10.0 | 0.4 | 0.946 |
| ESPN | 10.0 | -8.5 | 0.951 |
| mean(FFC,ESPN) | 8.2 | -3.2 | 0.960 |

Per draft:

| year | n | FFC | ESPN | mean(FFC,ESPN) |
|---|---|---|---|---|
| 2020 | 168 | 13.8 | 16.0 | 12.0 |
| 2023 | 166 | 15.2 | 17.0 | 13.3 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 334 | players | 2.0 | 0.2 | 4.0 |
| ESPN | FFC | rd 9-12 | 88 | players | 9.7 | 5.3 | 14.6 |
| ESPN | FFC | rd 13-16 | 54 | players | -1.1 | -6.6 | 5.6 |
| mean(FFC,ESPN) | FFC | all | 334 | players | -1.8 | -3.0 | -0.7 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 88 | players | 1.0 | -1.7 | 3.8 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 54 | players | -6.7 | -10.9 | -2.6 |
| mean(FFC,ESPN) | ESPN | all | 334 | players | -3.9 | -5.2 | -2.7 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 88 | players | -8.7 | -11.6 | -6.0 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 54 | players | -5.6 | -10.7 | -1.2 |

### B: with Sleeper, 3 drafts (2022, 2024, 2025) | common set

MAE, picks:

| band | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| all | 444 | 15.2 | 14.0 | 14.4 | 11.8 | 11.7 | 12.3 | 14.5 | 15.2 |
| rd 1-4 | 144 | 6.5 | 4.9 | 6.4 | 4.9 | 4.9 | 5.1 | 5.6 | 6.5 |
| rd 5-8 | 144 | 15.5 | 13.6 | 14.8 | 12.2 | 12.3 | 12.3 | 13.7 | 15.5 |
| rd 9-12 | 120 | 19.9 | 22.1 | 20.3 | 17.1 | 17.0 | 17.9 | 19.6 | 19.9 |
| rd 13-16 | 36 | 32.8 | 24.8 | 25.6 | 20.3 | 19.5 | 22.5 | 35.8 | 32.8 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 11.2 | 3.3 | 0.921 |
| ESPN | 9.0 | -5.2 | 0.952 |
| Sleeper | 10.0 | -1.1 | 0.935 |
| mean(FFC,ESPN) | 8.0 | -1.0 | 0.954 |
| mean3 | 8.3 | -1.0 | 0.954 |
| median3 | 9.0 | -0.6 | 0.950 |
| min3 | 10.0 | 9.8 | 0.944 |
| FFC>Sleeper>ESPN | 11.2 | 3.3 | 0.921 |

Per draft:

| year | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| 2022 | 148 | 16.4 | 14.8 | 15.3 | 13.1 | 13.2 | 13.9 | 15.2 | 16.4 |
| 2024 | 146 | 15.6 | 13.0 | 13.1 | 11.2 | 11.1 | 11.9 | 13.9 | 15.6 |
| 2025 | 150 | 13.5 | 14.3 | 14.8 | 11.2 | 10.9 | 11.1 | 14.3 | 13.5 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 444 | players | -1.2 | -2.8 | 0.4 |
| ESPN | FFC | rd 9-12 | 120 | players | 2.2 | -1.9 | 6.1 |
| ESPN | FFC | rd 13-16 | 36 | players | -8.0 | -14.9 | -1.5 |
| Sleeper | FFC | all | 444 | players | -0.7 | -2.4 | 1.0 |
| Sleeper | FFC | rd 9-12 | 120 | players | 0.4 | -3.2 | 4.1 |
| Sleeper | FFC | rd 13-16 | 36 | players | -7.1 | -13.6 | -0.5 |
| mean(FFC,ESPN) | FFC | all | 444 | players | -3.4 | -4.3 | -2.4 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 120 | players | -2.8 | -5.2 | -0.5 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 36 | players | -12.5 | -17.0 | -8.3 |
| mean3 | FFC | all | 444 | players | -3.4 | -4.5 | -2.3 |
| mean3 | FFC | rd 9-12 | 120 | players | -2.9 | -5.5 | -0.3 |
| mean3 | FFC | rd 13-16 | 36 | players | -13.3 | -18.0 | -8.6 |
| median3 | FFC | all | 444 | players | -2.9 | -4.0 | -1.7 |
| median3 | FFC | rd 9-12 | 120 | players | -2.0 | -4.8 | 0.7 |
| median3 | FFC | rd 13-16 | 36 | players | -10.2 | -14.8 | -5.8 |
| min3 | FFC | all | 444 | players | -0.7 | -1.6 | 0.2 |
| min3 | FFC | rd 9-12 | 120 | players | -0.3 | -2.4 | 2.0 |
| min3 | FFC | rd 13-16 | 36 | players | 3.0 | 0.9 | 5.8 |
| FFC>Sleeper>ESPN | FFC | all | 444 | players | 0.0 | 0.0 | 0.0 |
| FFC>Sleeper>ESPN | FFC | rd 9-12 | 120 | players | 0.0 | 0.0 | 0.0 |
| FFC>Sleeper>ESPN | FFC | rd 13-16 | 36 | players | 0.0 | 0.0 | 0.0 |
| mean(FFC,ESPN) | ESPN | all | 444 | players | -2.2 | -3.2 | -1.3 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 120 | players | -5.0 | -7.4 | -2.7 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 36 | players | -4.5 | -9.6 | 0.5 |
| mean3 | mean(FFC,ESPN) | all | 444 | players | -0.1 | -0.5 | 0.4 |
| mean3 | mean(FFC,ESPN) | rd 9-12 | 120 | players | -0.1 | -1.2 | 0.9 |
| mean3 | mean(FFC,ESPN) | rd 13-16 | 36 | players | -0.8 | -2.7 | 1.2 |
| Sleeper | ESPN | all | 444 | players | 0.4 | -1.0 | 1.7 |
| Sleeper | ESPN | rd 9-12 | 120 | players | -1.8 | -5.5 | 1.7 |
| Sleeper | ESPN | rd 13-16 | 36 | players | 0.9 | -5.2 | 6.9 |

### B: with Sleeper, 3 drafts (2022, 2024, 2025) | fallback set

MAE, picks:

| band | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| all | 503 | 18.1 | 17.7 | 18.2 | 15.0 | 15.6 | 16.1 | 17.4 | 18.6 |
| rd 1-4 | 144 | 6.5 | 4.9 | 6.4 | 4.9 | 4.9 | 5.1 | 5.6 | 6.5 |
| rd 5-8 | 144 | 15.5 | 13.6 | 14.8 | 12.2 | 12.3 | 12.3 | 13.7 | 15.5 |
| rd 9-12 | 141 | 26.1 | 27.1 | 25.3 | 21.7 | 21.9 | 22.7 | 22.4 | 23.8 |
| rd 13-16 | 74 | 30.4 | 32.7 | 34.2 | 27.5 | 30.7 | 32.2 | 38.2 | 38.3 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 13.3 | -1.2 | 0.926 |
| ESPN | 11.0 | -9.8 | 0.951 |
| Sleeper | 12.0 | -5.8 | 0.936 |
| mean(FFC,ESPN) | 9.3 | -4.7 | 0.952 |
| mean3 | 9.5 | -5.6 | 0.951 |
| median3 | 10.7 | -5.2 | 0.948 |
| min3 | 12.0 | 5.3 | 0.944 |
| FFC>Sleeper>ESPN | 12.7 | -1.1 | 0.925 |

Per draft:

| year | n | FFC | ESPN | Sleeper | mean(FFC,ESPN) | mean3 | median3 | min3 | FFC>Sleeper>ESPN |
|---|---|---|---|---|---|---|---|---|---|
| 2022 | 168 | 19.3 | 17.4 | 19.2 | 15.0 | 15.9 | 16.5 | 16.5 | 19.1 |
| 2024 | 168 | 18.3 | 16.0 | 16.6 | 13.6 | 14.6 | 15.3 | 16.9 | 18.5 |
| 2025 | 167 | 16.7 | 19.7 | 18.7 | 16.6 | 16.3 | 16.5 | 18.9 | 18.1 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 503 | players | -0.4 | -2.2 | 1.6 |
| ESPN | FFC | rd 9-12 | 141 | players | 1.0 | -3.1 | 5.2 |
| ESPN | FFC | rd 13-16 | 74 | players | 2.3 | -5.2 | 11.7 |
| Sleeper | FFC | all | 503 | players | 0.1 | -1.7 | 2.0 |
| Sleeper | FFC | rd 9-12 | 141 | players | -0.8 | -4.6 | 3.0 |
| Sleeper | FFC | rd 13-16 | 74 | players | 3.8 | -3.0 | 11.1 |
| mean(FFC,ESPN) | FFC | all | 503 | players | -3.0 | -4.4 | -1.5 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 141 | players | -4.4 | -7.3 | -1.5 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 74 | players | -2.9 | -9.1 | 6.4 |
| mean3 | FFC | all | 503 | players | -2.5 | -4.1 | -0.6 |
| mean3 | FFC | rd 9-12 | 141 | players | -4.2 | -7.1 | -1.2 |
| mean3 | FFC | rd 13-16 | 74 | players | 0.3 | -7.5 | 10.4 |
| median3 | FFC | all | 503 | players | -2.0 | -3.7 | -0.1 |
| median3 | FFC | rd 9-12 | 141 | players | -3.4 | -6.4 | -0.4 |
| median3 | FFC | rd 13-16 | 74 | players | 1.8 | -6.2 | 12.4 |
| min3 | FFC | all | 503 | players | -0.6 | -2.2 | 1.1 |
| min3 | FFC | rd 9-12 | 141 | players | -3.7 | -6.7 | -0.8 |
| min3 | FFC | rd 13-16 | 74 | players | 7.8 | 0.3 | 17.9 |
| FFC>Sleeper>ESPN | FFC | all | 503 | players | 0.5 | -0.8 | 2.1 |
| FFC>Sleeper>ESPN | FFC | rd 9-12 | 141 | players | -2.3 | -4.3 | -0.6 |
| FFC>Sleeper>ESPN | FFC | rd 13-16 | 74 | players | 7.9 | 0.5 | 18.4 |
| mean(FFC,ESPN) | ESPN | all | 503 | players | -2.7 | -3.6 | -1.7 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 141 | players | -5.3 | -7.6 | -3.2 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 74 | players | -5.2 | -8.9 | -1.8 |
| mean3 | mean(FFC,ESPN) | all | 503 | players | 0.6 | -0.3 | 1.5 |
| mean3 | mean(FFC,ESPN) | rd 9-12 | 141 | players | 0.2 | -1.4 | 1.7 |
| mean3 | mean(FFC,ESPN) | rd 13-16 | 74 | players | 3.3 | -1.7 | 8.5 |
| Sleeper | ESPN | all | 503 | players | 0.5 | -1.5 | 2.3 |
| Sleeper | ESPN | rd 9-12 | 141 | players | -1.7 | -5.5 | 1.8 |
| Sleeper | ESPN | rd 13-16 | 74 | players | 1.5 | -9.3 | 10.9 |

### C: with FantasyPros consensus, 4 drafts (2020, 2022, 2024, 2025) | common set

MAE, picks:

| band | n | FFC | ESPN | FP_AVG | mean(FFC,ESPN) |
|---|---|---|---|---|---|
| all | 603 | 14.6 | 14.2 | 13.5 | 11.6 |
| rd 1-4 | 192 | 6.4 | 4.8 | 5.5 | 4.8 |
| rd 5-8 | 192 | 14.9 | 13.3 | 12.9 | 11.8 |
| rd 9-12 | 166 | 19.3 | 22.8 | 19.0 | 17.2 |
| rd 13-16 | 53 | 28.3 | 25.0 | 26.7 | 18.5 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 10.9 | 2.7 | 0.927 |
| ESPN | 9.0 | -6.0 | 0.953 |
| FP_AVG | 9.0 | -2.2 | 0.949 |
| mean(FFC,ESPN) | 7.8 | -1.6 | 0.956 |

Per draft:

| year | n | FFC | ESPN | FP_AVG | mean(FFC,ESPN) |
|---|---|---|---|---|---|
| 2020 | 159 | 13.0 | 14.8 | 16.8 | 11.1 |
| 2022 | 148 | 16.4 | 14.8 | 13.7 | 13.1 |
| 2024 | 146 | 15.6 | 13.0 | 11.4 | 11.2 |
| 2025 | 150 | 13.5 | 14.3 | 11.6 | 11.2 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 603 | players | -0.4 | -1.7 | 1.0 |
| ESPN | FFC | rd 9-12 | 166 | players | 3.5 | 0.1 | 6.8 |
| ESPN | FFC | rd 13-16 | 53 | players | -3.3 | -9.8 | 3.8 |
| FP_AVG | FFC | all | 603 | players | -1.1 | -2.4 | 0.2 |
| FP_AVG | FFC | rd 9-12 | 166 | players | -0.3 | -3.6 | 3.1 |
| FP_AVG | FFC | rd 13-16 | 53 | players | -1.6 | -7.5 | 5.0 |
| mean(FFC,ESPN) | FFC | all | 603 | players | -3.0 | -3.8 | -2.1 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 166 | players | -2.1 | -4.0 | -0.2 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 53 | players | -9.8 | -13.5 | -5.8 |
| mean(FFC,ESPN) | ESPN | all | 603 | players | -2.6 | -3.5 | -1.8 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 166 | players | -5.6 | -7.7 | -3.5 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 53 | players | -6.5 | -11.6 | -2.1 |
| FP_AVG | ESPN | all | 603 | players | -0.8 | -1.9 | 0.3 |
| FP_AVG | ESPN | rd 9-12 | 166 | players | -3.8 | -6.7 | -0.7 |
| FP_AVG | ESPN | rd 13-16 | 53 | players | 1.7 | -3.2 | 6.9 |
| mean(FFC,ESPN) | FFC | all | 603 | drafts | -3.0 | -3.9 | -2.1 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 53 | drafts | -9.8 | -13.3 | -5.6 |
| mean(FFC,ESPN) | ESPN | all | 603 | drafts | -2.6 | -3.4 | -1.7 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 53 | drafts | -6.5 | -9.6 | -3.6 |
| ESPN | FFC | all | 603 | drafts | -0.4 | -2.1 | 1.3 |
| ESPN | FFC | rd 13-16 | 53 | drafts | -3.3 | -8.8 | 4.0 |

### C: with FantasyPros consensus, 4 drafts (2020, 2022, 2024, 2025) | fallback set

MAE, picks:

| band | n | FFC | ESPN | FP_AVG | mean(FFC,ESPN) |
|---|---|---|---|---|---|
| all | 671 | 17.0 | 17.3 | 16.8 | 14.3 |
| rd 1-4 | 192 | 6.4 | 4.8 | 5.5 | 4.8 |
| rd 5-8 | 192 | 14.9 | 13.3 | 12.9 | 11.8 |
| rd 9-12 | 188 | 24.2 | 26.7 | 23.4 | 20.8 |
| rd 13-16 | 99 | 27.9 | 31.3 | 33.7 | 25.0 |

| source | median_ae | bias_pick_minus_adp | spearman |
|---|---|---|---|
| FFC | 12.7 | -0.8 | 0.929 |
| ESPN | 11.0 | -9.7 | 0.953 |
| FP_AVG | 10.0 | -6.3 | 0.947 |
| mean(FFC,ESPN) | 9.0 | -4.5 | 0.954 |

Per draft:

| year | n | FFC | ESPN | FP_AVG | mean(FFC,ESPN) |
|---|---|---|---|---|---|
| 2020 | 168 | 13.8 | 16.0 | 19.0 | 12.0 |
| 2022 | 168 | 19.3 | 17.4 | 17.9 | 15.0 |
| 2024 | 168 | 18.3 | 16.0 | 15.2 | 13.6 |
| 2025 | 167 | 16.7 | 19.7 | 15.0 | 16.6 |

Differences a - b (negative = a better), 95% CI:

| a | b | band | n | unit | diff | lo | hi |
|---|---|---|---|---|---|---|---|
| ESPN | FFC | all | 671 | players | 0.3 | -1.4 | 1.9 |
| ESPN | FFC | rd 9-12 | 188 | players | 2.5 | -1.0 | 6.1 |
| ESPN | FFC | rd 13-16 | 99 | players | 3.3 | -3.1 | 11.3 |
| FP_AVG | FFC | all | 671 | players | -0.2 | -1.7 | 1.3 |
| FP_AVG | FFC | rd 9-12 | 188 | players | -0.8 | -4.5 | 3.0 |
| FP_AVG | FFC | rd 13-16 | 99 | players | 5.8 | 0.3 | 11.5 |
| mean(FFC,ESPN) | FFC | all | 671 | players | -2.7 | -3.8 | -1.5 |
| mean(FFC,ESPN) | FFC | rd 9-12 | 188 | players | -3.4 | -5.6 | -0.9 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 99 | players | -2.9 | -7.9 | 4.2 |
| mean(FFC,ESPN) | ESPN | all | 671 | players | -3.0 | -3.9 | -2.2 |
| mean(FFC,ESPN) | ESPN | rd 9-12 | 188 | players | -5.9 | -7.8 | -4.0 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 99 | players | -6.3 | -9.6 | -3.1 |
| FP_AVG | ESPN | all | 671 | players | -0.5 | -2.0 | 1.0 |
| FP_AVG | ESPN | rd 9-12 | 188 | players | -3.4 | -6.7 | -0.1 |
| FP_AVG | ESPN | rd 13-16 | 99 | players | 2.4 | -6.2 | 9.5 |
| mean(FFC,ESPN) | FFC | all | 671 | drafts | -2.7 | -4.5 | -0.9 |
| mean(FFC,ESPN) | FFC | rd 13-16 | 99 | drafts | -2.9 | -7.4 | 1.4 |
| mean(FFC,ESPN) | ESPN | all | 671 | drafts | -3.0 | -3.6 | -2.4 |
| mean(FFC,ESPN) | ESPN | rd 13-16 | 99 | drafts | -6.3 | -8.3 | -3.9 |
| ESPN | FFC | all | 671 | drafts | 0.3 | -2.1 | 2.6 |
| ESPN | FFC | rd 13-16 | 99 | drafts | 3.3 | -1.4 | 6.4 |

2024 Sleeper captured 08-12 vs 08-26 (after the draft), MAE: Sleeper 13.1, Sleeper_after 12.1, FFC 15.6, ESPN 13.0 (n=146)

## Tail calibration: share drafted (players)

| source ADP | FFC | ESPN | Sleeper | FP_AVG |
|---|---|---|---|---|
| 1-120 | 99% (617) | 100% (553) | 99% (356) | 99% (477) |
| 121-144 | 80% (109) | 94% (88) | 85% (62) | 85% (84) |
| 145-168 | 49% (144) | 77% (93) | 64% (58) | 64% (83) |
| 169-192 | 0% (2) | 56% (79) | 42% (64) | 35% (80) |
| 193-+ |  | 2% (1027) | 11% (249) | 11% (433) |

## Part 2: still there at pick s (QB/RB/WR/TE)

### A | all seats | common set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 960 | 46182 | 0.62 | 0.730 | 0.2113 |
| all rounds | ESPN | 960 | 46182 | 0.62 | 0.792 | 0.1571 |
| all rounds | mean(FFC,ESPN) | 960 | 46182 | 0.62 | 0.796 | 0.1512 |
| rd 13-16 | FFC | 240 | 6419 | 0.62 | 0.477 | 0.4167 |
| rd 13-16 | ESPN | 240 | 6419 | 0.62 | 0.618 | 0.2717 |
| rd 13-16 | mean(FFC,ESPN) | 240 | 6419 | 0.62 | 0.590 | 0.2958 |
| rd 13-16, drafted players | FFC | 240 | 3575 | 0.32 | 0.671 | 0.2694 |
| rd 13-16, drafted players | ESPN | 240 | 3575 | 0.32 | 0.550 | 0.3266 |
| rd 13-16, drafted players | mean(FFC,ESPN) | 240 | 3575 | 0.32 | 0.666 | 0.2443 |
| rd 13-16, never-drafted players | FFC | 240 | 2844 | 1.00 | 0.232 | 0.6019 |
| rd 13-16, never-drafted players | ESPN | 240 | 2844 | 1.00 | 0.703 | 0.2027 |
| rd 13-16, never-drafted players | mean(FFC,ESPN) | 240 | 2844 | 1.00 | 0.494 | 0.3604 |
| rd 13-16, ESPN ADP within FFC's ceiling | FFC | 240 | 3277 | 0.49 | 0.542 | 0.3779 |
| rd 13-16, ESPN ADP within FFC's ceiling | ESPN | 240 | 3277 | 0.49 | 0.538 | 0.3137 |
| rd 13-16, ESPN ADP within FFC's ceiling | mean(FFC,ESPN) | 240 | 3277 | 0.49 | 0.542 | 0.3378 |

### A | all seats | fallback set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 960 | 70118 | 0.72 | 0.779 | 0.1855 |
| all rounds | ESPN | 960 | 70118 | 0.72 | 0.836 | 0.1267 |
| all rounds | mean(FFC,ESPN) | 960 | 70118 | 0.72 | 0.820 | 0.1359 |
| rd 13-16 | FFC | 240 | 27976 | 0.86 | 0.789 | 0.1964 |
| rd 13-16 | ESPN | 240 | 27976 | 0.86 | 0.855 | 0.1108 |
| rd 13-16 | mean(FFC,ESPN) | 240 | 27976 | 0.86 | 0.810 | 0.1432 |
| rd 13-16, drafted players | FFC | 240 | 6294 | 0.38 | 0.597 | 0.3267 |
| rd 13-16, drafted players | ESPN | 240 | 6294 | 0.38 | 0.526 | 0.3653 |
| rd 13-16, drafted players | mean(FFC,ESPN) | 240 | 6294 | 0.38 | 0.609 | 0.2960 |
| rd 13-16, never-drafted players | FFC | 240 | 21682 | 1.00 | 0.845 | 0.1585 |
| rd 13-16, never-drafted players | ESPN | 240 | 21682 | 1.00 | 0.951 | 0.0369 |
| rd 13-16, never-drafted players | mean(FFC,ESPN) | 240 | 21682 | 1.00 | 0.869 | 0.0988 |
| rd 13-16, ESPN ADP within FFC's ceiling | FFC | 240 | 3764 | 0.51 | 0.548 | 0.3766 |
| rd 13-16, ESPN ADP within FFC's ceiling | ESPN | 240 | 3764 | 0.51 | 0.536 | 0.3184 |
| rd 13-16, ESPN ADP within FFC's ceiling | mean(FFC,ESPN) | 240 | 3764 | 0.51 | 0.539 | 0.3394 |

### A | own seats | common set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 80 | 3849 | 0.62 | 0.733 | 0.2130 |
| all rounds | ESPN | 80 | 3849 | 0.62 | 0.791 | 0.1576 |
| all rounds | mean(FFC,ESPN) | 80 | 3849 | 0.62 | 0.796 | 0.1514 |
| rd 13-16 | FFC | 20 | 535 | 0.62 | 0.482 | 0.4200 |
| rd 13-16 | ESPN | 20 | 535 | 0.62 | 0.613 | 0.2723 |
| rd 13-16 | mean(FFC,ESPN) | 20 | 535 | 0.62 | 0.587 | 0.2964 |

### A | own seats | fallback set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 80 | 5919 | 0.73 | 0.782 | 0.1830 |
| all rounds | ESPN | 80 | 5919 | 0.73 | 0.838 | 0.1245 |
| all rounds | mean(FFC,ESPN) | 80 | 5919 | 0.73 | 0.821 | 0.1346 |
| rd 13-16 | FFC | 20 | 2411 | 0.87 | 0.795 | 0.1886 |
| rd 13-16 | ESPN | 20 | 2411 | 0.87 | 0.859 | 0.1056 |
| rd 13-16 | mean(FFC,ESPN) | 20 | 2411 | 0.87 | 0.814 | 0.1401 |

### B | all seats | common set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 576 | 27963 | 0.62 | 0.728 | 0.2151 |
| all rounds | ESPN | 576 | 27963 | 0.62 | 0.797 | 0.1536 |
| all rounds | Sleeper | 576 | 27963 | 0.62 | 0.774 | 0.1749 |
| all rounds | mean(FFC,ESPN) | 576 | 27963 | 0.62 | 0.798 | 0.1508 |
| all rounds | mean3 | 576 | 27963 | 0.62 | 0.801 | 0.1478 |
| rd 13-16 | FFC | 144 | 3403 | 0.62 | 0.467 | 0.4344 |
| rd 13-16 | ESPN | 144 | 3403 | 0.62 | 0.598 | 0.2850 |
| rd 13-16 | Sleeper | 144 | 3403 | 0.62 | 0.599 | 0.3029 |
| rd 13-16 | mean(FFC,ESPN) | 144 | 3403 | 0.62 | 0.594 | 0.3008 |
| rd 13-16 | mean3 | 144 | 3403 | 0.62 | 0.618 | 0.2871 |

### B | all seats | fallback set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 576 | 44927 | 0.74 | 0.783 | 0.1859 |
| all rounds | ESPN | 576 | 44927 | 0.74 | 0.843 | 0.1244 |
| all rounds | Sleeper | 576 | 44927 | 0.74 | 0.813 | 0.1545 |
| all rounds | mean(FFC,ESPN) | 576 | 44927 | 0.74 | 0.823 | 0.1384 |
| all rounds | mean3 | 576 | 44927 | 0.74 | 0.829 | 0.1298 |
| rd 13-16 | FFC | 144 | 18253 | 0.87 | 0.803 | 0.1902 |
| rd 13-16 | ESPN | 144 | 18253 | 0.87 | 0.862 | 0.1131 |
| rd 13-16 | Sleeper | 144 | 18253 | 0.87 | 0.830 | 0.1519 |
| rd 13-16 | mean(FFC,ESPN) | 144 | 18253 | 0.87 | 0.819 | 0.1475 |
| rd 13-16 | mean3 | 144 | 18253 | 0.87 | 0.829 | 0.1326 |

### B | own seats | common set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 48 | 2333 | 0.62 | 0.735 | 0.2148 |
| all rounds | ESPN | 48 | 2333 | 0.62 | 0.795 | 0.1550 |
| all rounds | Sleeper | 48 | 2333 | 0.62 | 0.766 | 0.1816 |
| all rounds | mean(FFC,ESPN) | 48 | 2333 | 0.62 | 0.804 | 0.1501 |
| all rounds | mean3 | 48 | 2333 | 0.62 | 0.805 | 0.1494 |
| rd 13-16 | FFC | 12 | 283 | 0.62 | 0.466 | 0.4379 |
| rd 13-16 | ESPN | 12 | 283 | 0.62 | 0.590 | 0.2820 |
| rd 13-16 | Sleeper | 12 | 283 | 0.62 | 0.615 | 0.3122 |
| rd 13-16 | mean(FFC,ESPN) | 12 | 283 | 0.62 | 0.597 | 0.2970 |
| rd 13-16 | mean3 | 12 | 283 | 0.62 | 0.625 | 0.2871 |

### B | own seats | fallback set

| subset | source | slots | pairs | share_available | accuracy | brier |
|---|---|---|---|---|---|---|
| all rounds | FFC | 48 | 3809 | 0.74 | 0.789 | 0.1810 |
| all rounds | ESPN | 48 | 3809 | 0.74 | 0.845 | 0.1214 |
| all rounds | Sleeper | 48 | 3809 | 0.74 | 0.811 | 0.1545 |
| all rounds | mean(FFC,ESPN) | 48 | 3809 | 0.74 | 0.829 | 0.1348 |
| all rounds | mean3 | 48 | 3809 | 0.74 | 0.834 | 0.1284 |
| rd 13-16 | FFC | 12 | 1585 | 0.88 | 0.808 | 0.1803 |
| rd 13-16 | ESPN | 12 | 1585 | 0.88 | 0.868 | 0.1043 |
| rd 13-16 | Sleeper | 12 | 1585 | 0.88 | 0.840 | 0.1438 |
| rd 13-16 | mean(FFC,ESPN) | 12 | 1585 | 0.88 | 0.826 | 0.1400 |
| rd 13-16 | mean3 | 12 | 1585 | 0.88 | 0.834 | 0.1275 |

### Brier differences a - b (negative = a better), 95% CI, players resampled within draft

| set | subset | a | b | pairs | brier_diff | lo | hi |
|---|---|---|---|---|---|---|---|
| A all common | all rounds | ESPN | FFC | 46182 | -0.0542 | -0.0681 | -0.0400 |
| A all common | all rounds | mean(FFC,ESPN) | FFC | 46182 | -0.0601 | -0.0692 | -0.0509 |
| A all common | all rounds | ESPN | mean(FFC,ESPN) | 46182 | 0.0059 | -0.0019 | 0.0139 |
| A all common | rd 13-16 | ESPN | FFC | 6419 | -0.1450 | -0.1968 | -0.0888 |
| A all common | rd 13-16 | mean(FFC,ESPN) | FFC | 6419 | -0.1210 | -0.1484 | -0.0936 |
| A all common | rd 13-16 | ESPN | mean(FFC,ESPN) | 6419 | -0.0240 | -0.0547 | 0.0083 |
| A all common | rd 13-16, drafted players | ESPN | FFC | 3575 | 0.0572 | 0.0005 | 0.1148 |
| A all common | rd 13-16, drafted players | mean(FFC,ESPN) | FFC | 3575 | -0.0251 | -0.0562 | 0.0060 |
| A all common | rd 13-16, drafted players | ESPN | mean(FFC,ESPN) | 3575 | 0.0823 | 0.0436 | 0.1214 |
| A all common | rd 13-16, never-drafted players | ESPN | FFC | 2844 | -0.3992 | -0.4550 | -0.3407 |
| A all common | rd 13-16, never-drafted players | mean(FFC,ESPN) | FFC | 2844 | -0.2415 | -0.2773 | -0.2046 |
| A all common | rd 13-16, never-drafted players | ESPN | mean(FFC,ESPN) | 2844 | -0.1577 | -0.1918 | -0.1229 |
| A all common | rd 13-16, ESPN ADP within FFC's ceiling | ESPN | FFC | 3277 | -0.0642 | -0.1151 | -0.0099 |
| A all common | rd 13-16, ESPN ADP within FFC's ceiling | mean(FFC,ESPN) | FFC | 3277 | -0.0400 | -0.0592 | -0.0201 |
| A all common | rd 13-16, ESPN ADP within FFC's ceiling | ESPN | mean(FFC,ESPN) | 3277 | -0.0241 | -0.0581 | 0.0117 |
| A all fallback | all rounds | ESPN | FFC | 70118 | -0.0588 | -0.0691 | -0.0484 |
| A all fallback | all rounds | mean(FFC,ESPN) | FFC | 70118 | -0.0495 | -0.0561 | -0.0428 |
| A all fallback | all rounds | ESPN | mean(FFC,ESPN) | 70118 | -0.0092 | -0.0163 | -0.0022 |
| A all fallback | rd 13-16 | ESPN | FFC | 27976 | -0.0856 | -0.1026 | -0.0692 |
| A all fallback | rd 13-16 | mean(FFC,ESPN) | FFC | 27976 | -0.0532 | -0.0623 | -0.0439 |
| A all fallback | rd 13-16 | ESPN | mean(FFC,ESPN) | 27976 | -0.0324 | -0.0456 | -0.0202 |
| A all fallback | rd 13-16, drafted players | ESPN | FFC | 6294 | 0.0386 | -0.0042 | 0.0764 |
| A all fallback | rd 13-16, drafted players | mean(FFC,ESPN) | FFC | 6294 | -0.0307 | -0.0528 | -0.0090 |
| A all fallback | rd 13-16, drafted players | ESPN | mean(FFC,ESPN) | 6294 | 0.0693 | 0.0399 | 0.1002 |
| A all fallback | rd 13-16, never-drafted players | ESPN | FFC | 21682 | -0.1217 | -0.1407 | -0.1044 |
| A all fallback | rd 13-16, never-drafted players | mean(FFC,ESPN) | FFC | 21682 | -0.0598 | -0.0695 | -0.0495 |
| A all fallback | rd 13-16, never-drafted players | ESPN | mean(FFC,ESPN) | 21682 | -0.0619 | -0.0761 | -0.0484 |
| A all fallback | rd 13-16, ESPN ADP within FFC's ceiling | ESPN | FFC | 3764 | -0.0581 | -0.1161 | -0.0005 |
| A all fallback | rd 13-16, ESPN ADP within FFC's ceiling | mean(FFC,ESPN) | FFC | 3764 | -0.0371 | -0.0765 | 0.0048 |
| A all fallback | rd 13-16, ESPN ADP within FFC's ceiling | ESPN | mean(FFC,ESPN) | 3764 | -0.0210 | -0.0510 | 0.0105 |
| A own common | all rounds | ESPN | FFC | 3849 | -0.0554 | -0.0707 | -0.0409 |
| A own common | all rounds | mean(FFC,ESPN) | FFC | 3849 | -0.0615 | -0.0715 | -0.0516 |
| A own common | all rounds | ESPN | mean(FFC,ESPN) | 3849 | 0.0062 | -0.0021 | 0.0148 |
| A own common | rd 13-16 | ESPN | FFC | 535 | -0.1477 | -0.2033 | -0.0926 |
| A own common | rd 13-16 | mean(FFC,ESPN) | FFC | 535 | -0.1236 | -0.1544 | -0.0930 |
| A own common | rd 13-16 | ESPN | mean(FFC,ESPN) | 535 | -0.0241 | -0.0560 | 0.0090 |
| A own fallback | all rounds | ESPN | FFC | 5919 | -0.0586 | -0.0701 | -0.0476 |
| A own fallback | all rounds | mean(FFC,ESPN) | FFC | 5919 | -0.0484 | -0.0553 | -0.0417 |
| A own fallback | all rounds | ESPN | mean(FFC,ESPN) | 5919 | -0.0101 | -0.0177 | -0.0025 |
| A own fallback | rd 13-16 | ESPN | FFC | 2411 | -0.0830 | -0.1007 | -0.0664 |
| A own fallback | rd 13-16 | mean(FFC,ESPN) | FFC | 2411 | -0.0486 | -0.0582 | -0.0392 |
| A own fallback | rd 13-16 | ESPN | mean(FFC,ESPN) | 2411 | -0.0344 | -0.0484 | -0.0209 |
| B all common | all rounds | ESPN | FFC | 27963 | -0.0615 | -0.0796 | -0.0426 |
| B all common | all rounds | Sleeper | FFC | 27963 | -0.0402 | -0.0581 | -0.0216 |
| B all common | all rounds | mean(FFC,ESPN) | FFC | 27963 | -0.0643 | -0.0758 | -0.0524 |
| B all common | all rounds | mean3 | FFC | 27963 | -0.0673 | -0.0804 | -0.0539 |
| B all common | all rounds | ESPN | mean(FFC,ESPN) | 27963 | 0.0028 | -0.0069 | 0.0120 |
| B all common | all rounds | mean3 | mean(FFC,ESPN) | 27963 | -0.0030 | -0.0074 | 0.0018 |
| B all common | rd 13-16 | ESPN | FFC | 3403 | -0.1494 | -0.2214 | -0.0740 |
| B all common | rd 13-16 | Sleeper | FFC | 3403 | -0.1315 | -0.1935 | -0.0669 |
| B all common | rd 13-16 | mean(FFC,ESPN) | FFC | 3403 | -0.1336 | -0.1736 | -0.0927 |
| B all common | rd 13-16 | mean3 | FFC | 3403 | -0.1473 | -0.1920 | -0.1018 |
| B all common | rd 13-16 | ESPN | mean(FFC,ESPN) | 3403 | -0.0158 | -0.0578 | 0.0275 |
| B all common | rd 13-16 | mean3 | mean(FFC,ESPN) | 3403 | -0.0137 | -0.0299 | 0.0030 |
| B all fallback | all rounds | ESPN | FFC | 44927 | -0.0614 | -0.0765 | -0.0474 |
| B all fallback | all rounds | Sleeper | FFC | 44927 | -0.0314 | -0.0474 | -0.0168 |
| B all fallback | all rounds | mean(FFC,ESPN) | FFC | 44927 | -0.0475 | -0.0558 | -0.0396 |
| B all fallback | all rounds | mean3 | FFC | 44927 | -0.0560 | -0.0671 | -0.0455 |
| B all fallback | all rounds | ESPN | mean(FFC,ESPN) | 44927 | -0.0140 | -0.0247 | -0.0036 |
| B all fallback | all rounds | mean3 | mean(FFC,ESPN) | 44927 | -0.0086 | -0.0161 | -0.0013 |
| B all fallback | rd 13-16 | ESPN | FFC | 18253 | -0.0771 | -0.1004 | -0.0547 |
| B all fallback | rd 13-16 | Sleeper | FFC | 18253 | -0.0383 | -0.0622 | -0.0127 |
| B all fallback | rd 13-16 | mean(FFC,ESPN) | FFC | 18253 | -0.0427 | -0.0546 | -0.0309 |
| B all fallback | rd 13-16 | mean3 | FFC | 18253 | -0.0575 | -0.0771 | -0.0384 |
| B all fallback | rd 13-16 | ESPN | mean(FFC,ESPN) | 18253 | -0.0345 | -0.0533 | -0.0168 |
| B all fallback | rd 13-16 | mean3 | mean(FFC,ESPN) | 18253 | -0.0149 | -0.0306 | 0.0006 |
| B own common | all rounds | ESPN | FFC | 2333 | -0.0597 | -0.0796 | -0.0400 |
| B own common | all rounds | Sleeper | FFC | 2333 | -0.0332 | -0.0527 | -0.0136 |
| B own common | all rounds | mean(FFC,ESPN) | FFC | 2333 | -0.0647 | -0.0774 | -0.0524 |
| B own common | all rounds | mean3 | FFC | 2333 | -0.0654 | -0.0794 | -0.0523 |
| B own common | all rounds | ESPN | mean(FFC,ESPN) | 2333 | 0.0050 | -0.0056 | 0.0159 |
| B own common | all rounds | mean3 | mean(FFC,ESPN) | 2333 | -0.0007 | -0.0060 | 0.0042 |
| B own common | rd 13-16 | ESPN | FFC | 283 | -0.1559 | -0.2338 | -0.0771 |
| B own common | rd 13-16 | Sleeper | FFC | 283 | -0.1257 | -0.1935 | -0.0530 |
| B own common | rd 13-16 | mean(FFC,ESPN) | FFC | 283 | -0.1409 | -0.1855 | -0.0954 |
| B own common | rd 13-16 | mean3 | FFC | 283 | -0.1508 | -0.2017 | -0.1028 |
| B own common | rd 13-16 | ESPN | mean(FFC,ESPN) | 283 | -0.0150 | -0.0593 | 0.0299 |
| B own common | rd 13-16 | mean3 | mean(FFC,ESPN) | 283 | -0.0100 | -0.0281 | 0.0075 |
| B own fallback | all rounds | ESPN | FFC | 3809 | -0.0596 | -0.0743 | -0.0458 |
| B own fallback | all rounds | Sleeper | FFC | 3809 | -0.0265 | -0.0420 | -0.0105 |
| B own fallback | all rounds | mean(FFC,ESPN) | FFC | 3809 | -0.0461 | -0.0542 | -0.0376 |
| B own fallback | all rounds | mean3 | FFC | 3809 | -0.0526 | -0.0643 | -0.0420 |
| B own fallback | all rounds | ESPN | mean(FFC,ESPN) | 3809 | -0.0135 | -0.0242 | -0.0033 |
| B own fallback | all rounds | mean3 | mean(FFC,ESPN) | 3809 | -0.0065 | -0.0147 | 0.0012 |
| B own fallback | rd 13-16 | ESPN | FFC | 1585 | -0.0759 | -0.0990 | -0.0541 |
| B own fallback | rd 13-16 | Sleeper | FFC | 1585 | -0.0365 | -0.0611 | -0.0117 |
| B own fallback | rd 13-16 | mean(FFC,ESPN) | FFC | 1585 | -0.0402 | -0.0518 | -0.0289 |
| B own fallback | rd 13-16 | mean3 | FFC | 1585 | -0.0527 | -0.0720 | -0.0343 |
| B own fallback | rd 13-16 | ESPN | mean(FFC,ESPN) | 1585 | -0.0357 | -0.0547 | -0.0187 |
| B own fallback | rd 13-16 | mean3 | mean(FFC,ESPN) | 1585 | -0.0125 | -0.0291 | 0.0036 |

## 2026 board

{"b26_rows": 286, "b26_ffc": 182, "b26_maxffc": "171.8", "b26_gap_e": 25, "b26_gap_s": 35, "b26_gap_any": 47, "b26_espn_only": 39}

