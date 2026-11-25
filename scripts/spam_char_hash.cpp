// Binary character n-gram columns for the fitted spam models.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <limits>
#include <string_view>
#include <vector>

namespace {
constexpr uint32_t columns = 1u << 17;

uint32_t rotate(uint32_t value, int bits) {
    return (value << bits) | (value >> (32 - bits));
}

// MurmurHash3 x86_32, seed zero, over the UTF-8 bytes of one n-gram.
uint32_t hash_column(const unsigned char* bytes, int size) {
    uint32_t hash = 0;
    int offset = 0;
    auto mix = [](uint32_t word) { return rotate(word * 0xcc9e2d51u, 15) * 0x1b873593u; };
    for (; offset + 4 <= size; offset += 4) {
        uint32_t word = 0;
        for (int j = 0; j < 4; ++j) {
            word |= uint32_t(bytes[offset + j]) << (8 * j);
        }
        hash = rotate(hash ^ mix(word), 13) * 5u + 0xe6546b64u;
    }
    if (offset < size) {
        uint32_t tail = 0;
        for (int j = 0; offset + j < size; ++j) {
            tail |= uint32_t(bytes[offset + j]) << (8 * j);
        }
        hash ^= mix(tail);
    }
    hash ^= uint32_t(size);
    hash = (hash ^ (hash >> 16)) * 0x85ebca6bu;
    hash = (hash ^ (hash >> 13)) * 0xc2b2ae35u;
    hash ^= hash >> 16;
    // Scikit-learn uses the magnitude of the signed hash for the column.
    return ((hash & 0x80000000u) ? 0u - hash : hash) & (columns - 1);
}

struct EqualRun {
    size_t start;
    size_t previous_start;
    size_t length;
};

bool continuation(char byte) {
    return (static_cast<unsigned char>(byte) & 0xc0u) == 0x80u;
}

// Find byte-identical runs after normalization. Only reuse an n-gram if it
// fits entirely inside a run, since the characters at either seam can differ.
std::array<EqualRun, 3> shared_runs(std::string_view text, std::string_view previous) {
    const size_t shortest = std::min(text.size(), previous.size());
    size_t head = std::mismatch(text.begin(), text.begin() + shortest, previous.begin())
                      .first - text.begin();
    while (head && head < text.size() && continuation(text[head])) --head;

    const size_t tail = std::mismatch(text.rbegin(), text.rbegin() + shortest - head,
                                      previous.rbegin()).first - text.rbegin();
    size_t end = text.size() - tail;
    while (end < text.size() && continuation(text[end])) ++end;
    const size_t previous_end = previous.size() - (text.size() - end);

    EqualRun middle{head, 0, 0};
    constexpr size_t anchor_size = 24;
    if (end - head >= anchor_size && previous_end - head >= anchor_size) {
        const auto offset = previous.substr(head, previous_end - head)
                                .find(text.substr(head, anchor_size));
        if (offset != std::string_view::npos) {
            middle.previous_start = head + offset;
            const size_t limit = std::min(end - head, previous_end - middle.previous_start);
            size_t length = std::mismatch(text.begin() + head + anchor_size,
                                          text.begin() + head + limit,
                                          previous.begin() + middle.previous_start + anchor_size)
                                .first - (text.begin() + head);
            while (length && head + length < text.size() && continuation(text[head + length])) --length;
            middle.length = length;
        }
    }
    return {{{0, 0, head}, middle, {end, previous_end, text.size() - end}}};
}

PyObject* binary_columns(PyObject*, PyObject* rows) {
    if (!PyTuple_Check(rows)) {
        PyErr_SetString(PyExc_TypeError, "Expected a tuple of normalized strings");
        return nullptr;
    }
    try {
        std::vector<int32_t> indices, indptr{0};
        std::vector<Py_ssize_t> seen(columns, -1);
        std::vector<size_t> offsets, previous_offsets;
        std::vector<std::array<uint32_t, 4>> hashes, previous_hashes;
        std::string_view previous = "";
        for (Py_ssize_t row = 0; row < PyTuple_GET_SIZE(rows); ++row) {
            Py_ssize_t size;
            const char* bytes = PyUnicode_AsUTF8AndSize(PyTuple_GET_ITEM(rows, row), &size);
            if (!bytes) return nullptr;
            std::string_view text(bytes, size);
            offsets.clear();
            for (size_t i = 0; i < text.size(); ++i) {
                if (!continuation(text[i])) offsets.push_back(i);
            }
            offsets.push_back(text.size());
            hashes.resize(offsets.size() - 1);
            const auto runs = shared_runs(text, previous);
            size_t run_index = 0;
            size_t previous_index = 0;
            for (size_t i = 0; i + 2 < offsets.size(); ++i) {
                while (run_index + 1 < runs.size()
                       && offsets[i] >= runs[run_index].start + runs[run_index].length) {
                    ++run_index;
                    previous_index = std::lower_bound(previous_offsets.begin(), previous_offsets.end(),
                                                      runs[run_index].previous_start) - previous_offsets.begin();
                }
                const auto& run = runs[run_index];
                const bool inside_run = offsets[i] >= run.start && offsets[i] < run.start + run.length;
                for (size_t n = 2; n <= 5 && i + n < offsets.size(); ++n) {
                    auto col = inside_run && offsets[i + n] <= run.start + run.length
                        ? previous_hashes[previous_index][n - 2]
                        : hash_column(reinterpret_cast<const unsigned char*>(bytes + offsets[i]),
                                      int(offsets[i + n] - offsets[i]));
                    hashes[i][n - 2] = col;
                    if (seen[col] != row) {
                        indices.push_back(int32_t(col));
                        seen[col] = row;
                    }
                }
                if (inside_run) ++previous_index;
            }
            previous = text;
            previous_offsets.swap(offsets);
            previous_hashes.swap(hashes);
            if (indices.size() > std::numeric_limits<int32_t>::max()) {
                PyErr_SetString(PyExc_OverflowError, "Too many sparse column indices");
                return nullptr;
            }
            std::sort(indices.begin() + indptr.back(), indices.end());
            indptr.push_back(int32_t(indices.size()));
        }
        return Py_BuildValue("(y#y#)", reinterpret_cast<const char*>(indices.data()),
                             Py_ssize_t(indices.size() * sizeof(int32_t)),
                             reinterpret_cast<const char*>(indptr.data()),
                             Py_ssize_t(indptr.size() * sizeof(int32_t)));
    } catch (const std::bad_alloc&) {
        return PyErr_NoMemory();
    }
}

PyMethodDef methods[] = {
    {"binary_columns", binary_columns, METH_O, "Return sorted CSR indices and row offsets."},
    {nullptr, nullptr, 0, nullptr},
};
PyModuleDef module = {PyModuleDef_HEAD_INIT, "_spam_char_hash", nullptr, -1, methods};
}  // namespace

PyMODINIT_FUNC PyInit__spam_char_hash() { return PyModule_Create(&module); }
