# Stage 1 results, 31 December 2026

Commit 99237e5, on a laptop, 4 processes at once, one thread each. The other three seats were our model of Brill.

```
$ contr52 soak --boards 1000 --workers 4
1000 boards, 0 faults, 17045 South requests, 2917 s
ms per request: median 82, 99% 3564, slowest 31358

$ contr52 check http://127.0.0.1:8090
pass  GET / answers 200
pass  every flag is stated
pass  optional parts offered
pass  GET / naming a session
pass  /bid answers with explanation and alert
pass  meanings accepted everywhere
pass  partnerMeanings accepted everywhere
pass  matchtype MP accepted everywhere
pass  matchtype IMP accepted everywhere
pass  the time parameters accepted everywhere
pass  every listed system and carding accepted
pass  an unlisted system is 400 with an error
pass  /lead answers a card from the hand
pass  dummy's card is answered for declarer
pass  the same request gets the same answer
pass  three whole boards, all four seats, legal, board over answered
pass  a passed-out board over is 2xx without a card
pass  malformed requests are errors with a text
pass  no unexplained Pass with 14 or more points
pass  openings fit their announced points (97% or more)
pass  CORS header on every answer
pass  plays GIB-BBO
22 of 22 rows pass
```

A later version of the check adds a row, a request of 8,000 characters, and passes 23 of 23. gunicorn needs
`--limit-request-line 8190` for it; its default refuses such requests.

How often the hand fits what our calls announce, on 9,617 calls: points 99.1% for openings and 98.1% later; points and all four suit lengths together 96.3% and 94.0%. Of later calls, 5.9% announce nothing. Creole announces the middle 98% of the hands that make a call, so a few misses are expected.
