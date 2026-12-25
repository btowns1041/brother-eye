"""Build the C++ module. From the project root:  pip install ./native"""

from pybind11.setup_helpers import Pybind11Extension, build_ext
from setuptools import setup

setup(
    name="brother-eye-native",
    version="1.0",
    ext_modules=[
        Pybind11Extension("brother_eye_native", ["geo.cpp"], cxx_std=17, extra_compile_args=["-O3"])
    ],
    cmdclass={"build_ext": build_ext},
)
