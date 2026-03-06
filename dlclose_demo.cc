/*
 * Licensed to the Apache Software Foundation (ASF) under one
 * or more contributor license agreements.  See the NOTICE file
 * distributed with this work for additional information
 * regarding copyright ownership.  The ASF licenses this file
 * to you under the Apache License, Version 2.0 (the
 * "License"); you may not use this file except in compliance
 * with the License.  You may obtain a copy of the License at
 *
 *   http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing,
 * software distributed under the License is distributed on an
 * "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
 * KIND, either express or implied.  See the License for the
 * specific language governing permissions and limitations
 * under the License.
 */

/*
 * dlclose Demo - Test various types for use-after-unload issues
 *
 * This demonstrates which TVM FFI types are affected by the dlclose
 * segfault issue when keep_module_alive=False.
 */

#include <tvm/ffi/function.h>
#include <tvm/ffi/string.h>
#include <tvm/ffi/container/array.h>
#include <tvm/ffi/container/map.h>
#include <tvm/ffi/container/shape.h>

using namespace tvm::ffi;

// =============================================================================
// SAFE TYPES - Primitive types stored inline, no heap allocation
// =============================================================================

// Integer - stored inline in TVMFFIAny
int add_int_impl(int a, int b) { return a + b; }
TVM_FFI_DLL_EXPORT_TYPED_FUNC(add_int, add_int_impl);

// Float - stored inline
double add_float_impl(double a, double b) { return a + b; }
TVM_FFI_DLL_EXPORT_TYPED_FUNC(add_float, add_float_impl);

// Bool - stored inline
bool negate_bool_impl(bool x) { return !x; }
TVM_FFI_DLL_EXPORT_TYPED_FUNC(negate_bool, negate_bool_impl);

// =============================================================================
// SAFE TYPES - Small String Optimization (SSO) - strings <= 7 bytes
// =============================================================================

// Small string (fits in SSO buffer)
String small_string_impl() { return String("Hi"); }  // 2 bytes - SAFE
TVM_FFI_DLL_EXPORT_TYPED_FUNC(small_string, small_string_impl);

// Edge case - exactly 7 bytes (max SSO)
String max_sso_string_impl() { return String("1234567"); }  // 7 bytes - SAFE
TVM_FFI_DLL_EXPORT_TYPED_FUNC(max_sso_string, max_sso_string_impl);

// =============================================================================
// AFFECTED TYPES - Heap allocated with Deleter_ in this library
// =============================================================================

// --- Large String (> 7 bytes) - AFFECTED ---
String large_string_impl() {
  return String("This is a long string that exceeds SSO");
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(large_string, large_string_impl);

// String concatenation - result may exceed SSO
String concat_impl(String a, String b) { return a + b; }
TVM_FFI_DLL_EXPORT_TYPED_FUNC(concat, concat_impl);

// --- Bytes (> 7 bytes) - AFFECTED ---
Bytes large_bytes_impl() {
  return Bytes("Binary data that is longer than 7 bytes");
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(large_bytes, large_bytes_impl);

// --- Array - AFFECTED (always heap allocated) ---
Array<Any> make_array_impl() {
  Array<Any> arr;
  arr.push_back(1);
  arr.push_back(2);
  arr.push_back(3);
  return arr;
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_array, make_array_impl);

// Array of strings - doubly affected (Array + String objects)
Array<Any> make_string_array_impl() {
  Array<Any> arr;
  arr.push_back(String("Hello"));
  arr.push_back(String("World"));
  arr.push_back(String("This is a longer string"));
  return arr;
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_string_array, make_string_array_impl);

// --- Map - AFFECTED ---
Map<String, Any> make_map_impl() {
  Map<String, Any> m;
  m.Set("key1", 100);
  m.Set("key2", 200);
  m.Set("name", String("A long string value here"));
  return m;
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_map, make_map_impl);

// --- Shape - AFFECTED (heap allocated for large shapes) ---
Shape make_shape_impl() {
  return Shape({1, 2, 3, 4, 5, 6, 7, 8});  // Large shape
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_shape, make_shape_impl);

// Small shape (may use SSO-like optimization)
Shape make_small_shape_impl() {
  return Shape({3, 4});
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_small_shape, make_small_shape_impl);

// --- Function - AFFECTED (FunctionObj is heap allocated) ---
Function make_adder_impl(int x) {
  // Returns a closure that captures x
  return Function::FromPacked([x](PackedArgs args, Any* rv) {
    int y = args[0].cast<int>();
    *rv = x + y;
  });
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_adder, make_adder_impl);

// --- Nested structures - Multiple levels of affected types ---
Array<Any> make_nested_impl() {
  Array<Any> outer;

  // Inner array
  Array<Any> inner;
  inner.push_back(String("nested string"));
  inner.push_back(42);

  // Map inside array
  Map<String, Any> m;
  m.Set("data", String("map value"));

  outer.push_back(inner);
  outer.push_back(m);
  outer.push_back(String("outer string"));

  return outer;
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_nested, make_nested_impl);

// =============================================================================
// EDGE CASES
// =============================================================================

// Return a string that's exactly at the SSO boundary
String boundary_string_impl(int extra) {
  // Base: "1234567" (7 bytes) + extra chars
  std::string s = "1234567";
  for (int i = 0; i < extra; i++) {
    s += "X";
  }
  return String(s);
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(boundary_string, boundary_string_impl);

// Empty array - still heap allocated
Array<Any> empty_array_impl() {
  return Array<Any>();
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(empty_array, empty_array_impl);

// Empty map - still heap allocated
Map<String, Any> empty_map_impl() {
  return Map<String, Any>();
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(empty_map, empty_map_impl);
