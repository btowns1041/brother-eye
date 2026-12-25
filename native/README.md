# native

**Job:** the distance calculation in C++, called from Python with pybind11.

**Build it:** `pip install ./native` from the project root. This needs a C++
compiler, which on a Mac comes with `xcode-select --install`. Without it the
detector uses numpy and gives the same answers.

**Key rule:** `tests/test_native.py` checks that C++, numpy and Python agree.
Change one and you must change all three.

**Measure it:** `python native/benchmark.py --write`
