#!/usr/bin/env python3
# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""
Test script to reproduce use-after-unload segfaults with different types.

Run individual tests with:
    python test_types.py <test_name>

Available tests:
    - safe_int, safe_float, safe_bool
    - safe_small_string, safe_max_sso
    - crash_large_string, crash_concat
    - crash_large_bytes
    - crash_array, crash_string_array
    - crash_map
    - crash_shape, crash_small_shape
    - crash_function (may not crash due to deletion order)
    - crash_function_forced (guaranteed crash - deletes module first)
    - crash_nested
    - crash_boundary_8 (SSO boundary + 1)
    - safe_boundary_0 (exactly at SSO limit)
    - crash_empty_array, crash_empty_map
"""

import sys
import gc
from pathlib import Path


def load_module():
    """Load the test module with keep_module_alive=False."""
    import tvm_ffi
    lib_file = Path(__file__).parent / "build" / "libdlclose_demo.so"
    if not lib_file.exists():
        print(f"Error: {lib_file} not found!")
        print("Please build first: cmake -B build && cmake --build build")
        sys.exit(1)
    return tvm_ffi.load_module(str(lib_file), keep_module_alive=False)


# =============================================================================
# SAFE TYPES - These should NOT crash
# =============================================================================

def test_safe_int():
    """Integer return - stored inline, no heap allocation."""
    mod = load_module()
    add_int = mod.get_function("add_int")
    result = add_int(10, 20)
    print(f"add_int(10, 20) = {result}")
    assert result == 30
    del add_int, mod
    gc.collect()
    print("PASSED: safe_int")


def test_safe_float():
    """Float return - stored inline."""
    mod = load_module()
    add_float = mod.get_function("add_float")
    result = add_float(1.5, 2.5)
    print(f"add_float(1.5, 2.5) = {result}")
    assert result == 4.0
    del add_float, mod
    gc.collect()
    print("PASSED: safe_float")


def test_safe_bool():
    """Bool return - stored inline."""
    mod = load_module()
    negate = mod.get_function("negate_bool")
    result = negate(True)
    print(f"negate_bool(True) = {result}")
    assert result == False
    del negate, mod
    gc.collect()
    print("PASSED: safe_bool")


def test_safe_small_string():
    """Small string (2 bytes) - fits in SSO buffer."""
    mod = load_module()
    small_str = mod.get_function("small_string")
    result = small_str()
    print(f"small_string() = '{result}'")
    assert result == "Hi"
    del small_str, mod
    gc.collect()
    print("PASSED: safe_small_string")


def test_safe_max_sso():
    """String exactly at SSO limit (7 bytes)."""
    mod = load_module()
    max_sso = mod.get_function("max_sso_string")
    result = max_sso()
    print(f"max_sso_string() = '{result}' (len={len(result)})")
    assert result == "1234567"
    assert len(result) == 7
    del max_sso, mod
    gc.collect()
    print("PASSED: safe_max_sso")


def test_safe_boundary_0():
    """String exactly at SSO boundary (7 bytes)."""
    mod = load_module()
    boundary = mod.get_function("boundary_string")
    result = boundary(0)  # "1234567" = 7 bytes
    print(f"boundary_string(0) = '{result}' (len={len(result)})")
    assert len(result) == 7
    del boundary, mod
    gc.collect()
    print("PASSED: safe_boundary_0")


# =============================================================================
# AFFECTED TYPES - These WILL crash after module unload
# =============================================================================

def test_crash_large_string():
    """Large string (> 7 bytes) - heap allocated with Deleter_."""
    mod = load_module()
    large_str = mod.get_function("large_string")
    result = large_str()
    print(f"large_string() = '{result}' (len={len(result)})")
    assert len(result) > 7
    del large_str, mod
    gc.collect()
    print("PASSED: crash_large_string")


def test_crash_concat():
    """String concatenation producing > 7 bytes."""
    mod = load_module()
    concat = mod.get_function("concat")
    result = concat("Hello, ", "World!")  # 14 bytes
    print(f"concat('Hello, ', 'World!') = '{result}'")
    assert result == "Hello, World!"
    del concat, mod
    gc.collect()
    print("PASSED: crash_concat")


def test_crash_large_bytes():
    """Large Bytes object (> 7 bytes)."""
    mod = load_module()
    large_bytes = mod.get_function("large_bytes")
    result = large_bytes()
    print(f"large_bytes() = {result[:20]}... (len={len(result)})")
    assert len(result) > 7
    del large_bytes, mod
    gc.collect()
    print("PASSED: crash_large_bytes")


def test_crash_array():
    """Array - always heap allocated."""
    mod = load_module()
    make_array = mod.get_function("make_array")
    result = make_array()
    print(f"make_array() = {list(result)}")
    assert len(result) == 3
    del make_array, mod
    gc.collect()
    print("PASSED: crash_array")


def test_crash_string_array():
    """Array of strings - doubly affected."""
    mod = load_module()
    make_string_array = mod.get_function("make_string_array")
    result = make_string_array()
    print(f"make_string_array() = {[str(x) for x in result]}")
    assert len(result) == 3
    del make_string_array, mod
    gc.collect()
    print("PASSED: crash_string_array")


def test_crash_map():
    """Map - always heap allocated."""
    mod = load_module()
    make_map = mod.get_function("make_map")
    result = make_map()
    print(f"make_map() = dict with {len(result)} items")
    assert len(result) == 3
    del make_map, mod
    gc.collect()
    print("PASSED: crash_map")


def test_crash_shape():
    """Shape - heap allocated for large shapes."""
    mod = load_module()
    make_shape = mod.get_function("make_shape")
    result = make_shape()
    print(f"make_shape() = {list(result)}")
    assert len(result) == 8
    del make_shape, mod
    gc.collect()
    print("PASSED: crash_shape")


def test_crash_small_shape():
    """Small shape - may still be affected."""
    mod = load_module()
    make_small_shape = mod.get_function("make_small_shape")
    result = make_small_shape()
    print(f"make_small_shape() = {list(result)}")
    assert len(result) == 2
    del make_small_shape, mod
    gc.collect()
    print("PASSED: crash_small_shape")


def test_crash_function():
    """Function object - heap allocated.

    NOTE: This test may NOT crash because of deletion order!
    When we do `del adder, make_adder, mod`, adder is deleted first
    while make_adder still holds a module reference. So adder's Deleter_
    is called while library is still loaded.

    Use test_crash_function_forced for guaranteed crash.
    """
    mod = load_module()
    make_adder = mod.get_function("make_adder")
    adder = make_adder(10)
    result = adder(5)
    print(f"make_adder(10)(5) = {result}")
    assert result == 15
    del adder, make_adder, mod
    gc.collect()
    print("PASSED: crash_function (may not crash due to deletion order)")


def test_crash_function_forced():
    """Function object - FORCED to crash by deleting module first.

    The key insight: mod.get_function() returns a wrapper that holds
    a strong reference to the module. If we delete that wrapper before
    the returned function object, the module gets unloaded first.
    """
    mod = load_module()
    make_adder = mod.get_function("make_adder")
    adder = make_adder(10)
    result = adder(5)
    print(f"make_adder(10)(5) = {result}")
    assert result == 15

    # CRITICAL: Delete module references FIRST, keeping adder alive
    del make_adder  # Remove wrapper's module reference
    del mod         # Unload the module (dlclose)
    gc.collect()    # Force cleanup

    print("Module unloaded. Now using adder will crash...")
    # This will crash because adder's Deleter_ is in the unloaded library
    del adder
    gc.collect()
    print("PASSED: crash_function_forced")


def test_crash_nested():
    """Nested structures - multiple levels of affected types."""
    mod = load_module()
    make_nested = mod.get_function("make_nested")
    result = make_nested()
    print(f"make_nested() = nested structure with {len(result)} items")
    assert len(result) == 3
    del make_nested, mod
    gc.collect()
    print("PASSED: crash_nested")


def test_crash_boundary_8():
    """String at SSO boundary + 1 (8 bytes) - first size to heap allocate."""
    mod = load_module()
    boundary = mod.get_function("boundary_string")
    result = boundary(1)  # "1234567X" = 8 bytes
    print(f"boundary_string(1) = '{result}' (len={len(result)})")
    assert len(result) == 8
    del boundary, mod
    gc.collect()
    print("PASSED: crash_boundary_8")


def test_crash_empty_array():
    """Empty array - still heap allocated."""
    mod = load_module()
    empty_array = mod.get_function("empty_array")
    result = empty_array()
    print(f"empty_array() = {list(result)} (len={len(result)})")
    assert len(result) == 0
    del empty_array, mod
    gc.collect()
    print("PASSED: crash_empty_array")


def test_crash_empty_map():
    """Empty map - still heap allocated."""
    mod = load_module()
    empty_map = mod.get_function("empty_map")
    result = empty_map()
    print(f"empty_map() = empty map (len={len(result)})")
    assert len(result) == 0
    del empty_map, mod
    gc.collect()
    print("PASSED: crash_empty_map")


# =============================================================================
# Test runner
# =============================================================================

SAFE_TESTS = [
    ("safe_int", test_safe_int),
    ("safe_float", test_safe_float),
    ("safe_bool", test_safe_bool),
    ("safe_small_string", test_safe_small_string),
    ("safe_max_sso", test_safe_max_sso),
    ("safe_boundary_0", test_safe_boundary_0),
]

CRASH_TESTS = [
    ("crash_large_string", test_crash_large_string),
    ("crash_concat", test_crash_concat),
    ("crash_large_bytes", test_crash_large_bytes),
    ("crash_array", test_crash_array),
    ("crash_string_array", test_crash_string_array),
    ("crash_map", test_crash_map),
    ("crash_shape", test_crash_shape),
    ("crash_small_shape", test_crash_small_shape),
    ("crash_function", test_crash_function),
    ("crash_function_forced", test_crash_function_forced),
    ("crash_nested", test_crash_nested),
    ("crash_boundary_8", test_crash_boundary_8),
    ("crash_empty_array", test_crash_empty_array),
    ("crash_empty_map", test_crash_empty_map),
]


def list_tests():
    """List all available tests."""
    print("\n=== SAFE TESTS (should NOT crash) ===")
    for name, _ in SAFE_TESTS:
        print(f"  {name}")
    print("\n=== CRASH TESTS (WILL crash after unload) ===")
    for name, _ in CRASH_TESTS:
        print(f"  {name}")
    print("\nUsage: python test_types.py <test_name>")
    print("       python test_types.py all_safe    # Run all safe tests")
    print("       python test_types.py all_crash   # Run all crash tests (one at a time)")


def main():
    if len(sys.argv) < 2:
        list_tests()
        return 0

    test_name = sys.argv[1]

    if test_name == "list":
        list_tests()
        return 0

    if test_name == "all_safe":
        print("Running all SAFE tests...")
        for name, func in SAFE_TESTS:
            print(f"\n--- {name} ---")
            func()
        print("\n=== ALL SAFE TESTS PASSED ===")
        return 0

    if test_name == "all_crash":
        print("To run crash tests, run each individually:")
        for name, _ in CRASH_TESTS:
            print(f"  python test_types.py {name}")
        return 0

    # Find and run specific test
    all_tests = dict(SAFE_TESTS + CRASH_TESTS)
    if test_name in all_tests:
        print(f"Running test: {test_name}")
        all_tests[test_name]()
        return 0
    else:
        print(f"Unknown test: {test_name}")
        list_tests()
        return 1


if __name__ == "__main__":
    sys.exit(main())
