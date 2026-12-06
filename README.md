# The Sunday Wire — 6 December 2026 in one page

[![make.fun bounty](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1/xeraaGH/today-news-20261206-e1/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1/xeraaGH/today-news-20261206-e1/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)

Entry for the make.fun bounty [Today's News in One Image: sum up Sunday
6 December 2026 in a single page](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1).

`main.py` draws a newspaper front page for Sunday 6 December 2026 and
writes it to `/output/entry.png` (1024x1024, well under 1 MiB). One lead
story — five oil tankers ablaze in the Strait of Hormuz — sits over eight
smaller cards: Gaza, the Reko Diq mine attack, the first US military
execution since 1961, Gambia's marble ballot, Bitcoin's cut target, Gaia's
two-billion-star map, Raphinha's 100th Barcelona goal, and Australia's
under-16 social media ban. Every card names its source and the date
6 December 2026 on the page itself.

Pure Python standard library, no network: a small TrueType renderer in
`main.py` reads the subsetted Liberation fonts embedded in `fonts.py`
(SIL Open Font License 1.1), draws on a 2x supersampled canvas, and
box-downsamples to the final PNG. Run it with `python3 main.py`.
