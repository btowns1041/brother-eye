// Distance from each GPS report to the next, in C++.
//
// The same haversine formula as detector/geo.py. Python runs a loop one slow
// interpreted step at a time. Here the loop is compiled to machine code, and
// pybind11 lets Python call it like any other function, reading numpy's memory
// directly so nothing is copied on the way in.

#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace py = pybind11;

constexpr double kEarthRadiusM = 6371000.0;
constexpr double kRadiansPerDegree = 3.14159265358979323846 / 180.0;

// forcecast: accept other number types too, by converting them to double.
using Doubles = py::array_t<double, py::array::c_style | py::array::forcecast>;

py::array_t<double> step_distances(const Doubles& latitudes, const Doubles& longitudes) {
    if (latitudes.ndim() != 1 || longitudes.ndim() != 1) {
        throw std::invalid_argument("latitudes and longitudes must be one-dimensional");
    }
    if (latitudes.size() != longitudes.size()) {
        throw std::invalid_argument("latitudes and longitudes must be the same length");
    }
    const py::ssize_t count = latitudes.size();
    py::array_t<double> result(std::max<py::ssize_t>(count - 1, 0));
    if (count < 2) return result;

    const double* lat = latitudes.data();
    const double* lon = longitudes.data();
    double* out = result.mutable_data();
    {
        // Plain numbers from here on, so let other Python threads run.
        py::gil_scoped_release release;
        double lat_a = lat[0] * kRadiansPerDegree;
        double cos_a = std::cos(lat_a);
        for (py::ssize_t i = 0; i + 1 < count; ++i) {
            // Each report ends one step and starts the next, so its cosine is
            // worked out once and carried over.
            const double lat_b = lat[i + 1] * kRadiansPerDegree;
            const double cos_b = std::cos(lat_b);
            const double sin_lat = std::sin((lat_b - lat_a) / 2);
            const double sin_lon = std::sin((lon[i + 1] - lon[i]) * kRadiansPerDegree / 2);
            const double h = sin_lat * sin_lat + cos_a * cos_b * sin_lon * sin_lon;
            // Rounding can push h a hair above 1, where asin has no answer.
            out[i] = 2 * kEarthRadiusM * std::asin(std::sqrt(std::min(h, 1.0)));
            lat_a = lat_b;
            cos_a = cos_b;
        }
    }
    return result;
}

PYBIND11_MODULE(brother_eye_native, m) {
    m.doc() = "The detector's distance loop in C++";
    m.def("step_distances", &step_distances, py::arg("latitudes"), py::arg("longitudes"),
          "Distance in metres from each report to the next");
}
