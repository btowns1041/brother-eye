# C++ benchmark

Written by `python native/benchmark.py --write` on Darwin arm64, Python 3.11.9, numpy 2.4.6. All three give the same distances.

| Reports | Python | numpy | C++ | C++ vs Python | C++ vs numpy |
|---|---|---|---|---|---|
| One flight (300 reports) | 69.0 µs | 6.7 µs | 2.2 µs | 32x | 3.1x |
| 1 million | 293.7 ms | 15.1 ms | 7.4 ms | 40x | 2.1x |
| 10 million | 3,185.8 ms | 138.5 ms | 76.2 ms | 42x | 1.8x |
