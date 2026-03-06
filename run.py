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
dlclose Demo - Demonstrates use-after-unload segfault with various types.

This script shows the difference between:
- Types that are SAFE (stored inline, no heap allocation)
- Types that CRASH (heap allocated with Deleter_ in the shared library)

The crash occurs when:
1. keep_module_alive=False (allows module to be unloaded)
2. A function returns a heap-allocated object (String >7 bytes, Array, Map, etc.)
3. The module is unloaded (dlclose)
4. Python tries to garbage collect the returned object
5. The Deleter_ function (in now-unmapped memory) is called -> SEGFAULT
"""

import sys
from pathlib import Path
import tvm_ffi


def main() -> int:
    """Run the dlclose demo."""
    lib_file = Path(__file__).parent / "build" / "libdlclose_demo.so"
    if not lib_file.exists():
        print(f"Error: {lib_file} not found!")
        print("Please build first: cmake -B build && cmake --build build")
        return 1

    print("=" * 60)
    print("TVM FFI dlclose Demo - Use After Unload Issue")
    print("=" * 60)

    # Load module WITHOUT keeping it alive (allows dlclose)
    print(f"\nLoading module with keep_module_alive=False...")
    mod = tvm_ffi.load_module(str(lib_file), keep_module_alive=False)
    print(f"Module loaded: {mod.kind}")

    # ==========================================================================
    # SAFE TYPES - These work fine because they're stored inline
    # ==========================================================================
    print("\n" + "=" * 60)
    print("SAFE TYPES (stored inline, no heap allocation)")
    print("=" * 60)

    # Integer
    add_int = mod.get_function("add_int")
    result = add_int(10, 20)
    print(f"  add_int(10, 20) = {result}")

    # Float
    add_float = mod.get_function("add_float")
    result = add_float(1.5, 2.5)
    print(f"  add_float(1.5, 2.5) = {result}")

    # Bool
    negate = mod.get_function("negate_bool")
    result = negate(True)
    print(f"  negate_bool(True) = {result}")

    # Small string (SSO - Small String Optimization, <= 7 bytes)
    small_str = mod.get_function("small_string")
    result = small_str()
    print(f"  small_string() = '{result}' (len={len(result)}, SSO)")

    # Max SSO string (exactly 7 bytes)
    max_sso = mod.get_function("max_sso_string")
    result = max_sso()
    print(f"  max_sso_string() = '{result}' (len={len(result)}, SSO limit)")

    # ==========================================================================
    # AFFECTED TYPES - These will cause segfault on cleanup
    # ==========================================================================
    print("\n" + "=" * 60)
    print("AFFECTED TYPES (heap allocated with Deleter_ in library)")
    print("=" * 60)

    # Large string (> 7 bytes, heap allocated)
    large_str = mod.get_function("large_string")
    result_large_str = large_str()
    print(f"  large_string() = '{result_large_str[:30]}...' (len={len(result_large_str)})")

    # String concatenation
    concat = mod.get_function("concat")
    result_concat = concat("Hello, ", "World!")
    print(f"  concat('Hello, ', 'World!') = '{result_concat}'")

    # Array
    make_array = mod.get_function("make_array")
    result_array = make_array()
    print(f"  make_array() = {list(result_array)}")

    # Map
    make_map = mod.get_function("make_map")
    result_map = make_map()
    print(f"  make_map() = Map with {len(result_map)} items")

    # Shape
    make_shape = mod.get_function("make_shape")
    result_shape = make_shape()
    print(f"  make_shape() = {list(result_shape)}")

    # Function (closure)
    make_adder = mod.get_function("make_adder")
    adder = make_adder(10)
    adder_result = adder(5)
    print(f"  make_adder(10)(5) = {adder_result}")

    # Nested structure
    make_nested = mod.get_function("make_nested")
    result_nested = make_nested()
    print(f"  make_nested() = nested structure with {len(result_nested)} items")

    print("\n" + "=" * 60)
    print("All functions called successfully!")
    print("=" * 60)

    # ==========================================================================
    # CLEANUP - This is where the crash happens
    # ==========================================================================
    print("\n--- Cleaning up module reference ---")
    print("WARNING: Segfault will occur after cleanup because:")
    print("  1. Module is unloaded (dlclose)")
    print("  2. Returned objects still hold references to heap memory")
    print("  3. Their Deleter_ functions point to now-unmapped code")
    print("  4. When Python GC runs, calling Deleter_ -> SEGFAULT")

    # Delete all references
    del add_int, add_float, negate, small_str, max_sso
    del large_str, concat, make_array, make_map, make_shape, make_adder, make_nested
    del adder

    # These variables hold the actual affected objects:
    # result_large_str, result_concat, result_array, result_map,
    # result_shape, result_nested

    print("\n--- Deleting module (triggers dlclose) ---")
    del mod
    print("Module deleted.")

    print("\n--- Script completing, Python cleanup will cause SEGFAULT ---")
    return 0


if __name__ == "__main__":
    sys.exit(main())
