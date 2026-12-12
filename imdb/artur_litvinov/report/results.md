| # | Eksperiments | Accuracy | F1 | Pazīmju skaits |
|---|---|---|---|---|
| 1 | Baseline, 1-gram, 5k | 0.8828 | 0.8830 | 5000 |
| 2 | +Bigrams, 1-2, 5k | 0.8888 | 0.8895 | 5000 |
| 3 | Vārdnīca, 20k | 0.8950 | 0.8954 | 20000 |
| 4 | Vārdnīca, 50k | 0.8945 | 0.8949 | 50000 |
| 5 | min_df=2, bez limita | 0.8912 | 0.8917 | 436587 |
| 6 | Stop-vārdi, 'english' | 0.8798 | 0.8801 | 308399 |
| 7 | Stop-vārdi, bez noliegumiem | 0.8850 | 0.8850 | 326431 |
| 8 | Naive Bayes, 1-2, min_df=2 | 0.8674 | 0.8634 | 436587 |
| 9 | LinearSVC, 1-2, min_df=2 | 0.9021 | 0.9020 | 436587 |
| 10 | Tuned LR, sublinear, C=10 | 0.9060 | 0.9062 | 436582 |
