# TVM FFI dlclose Use-After-Unload Demo

This demo reproduces a segmentation fault caused by use-after-unload when dynamically loaded TVM FFI modules are unloaded while Python still holds references to objects created by those modules.

## Root Cause

When a shared library is loaded with `keep_module_alive=False`:

1. **Object Creation**: The library creates objects (String, Array, Map, etc.) using `make_object<T>()`, which stores a `Deleter_` function pointer pointing to code **inside the library**
2. **Module Unload**: When the Python module reference is deleted, `dlclose()` unmaps the library from memory
3. **Garbage Collection**: Python's GC later tries to clean up the returned objects
4. **Crash**: The `Deleter_` function pointer now points to unmapped memory → **SEGFAULT**

### Technical Details

- Objects with `type_index >= 64` (kTVMFFIStaticObjectBegin) are heap-allocated and have a `Deleter_` function
- The `Deleter_` is set by `make_object<T>()` in `tvm/ffi/memory.h` based on the compilation unit
- Small String Optimization (SSO): Strings ≤7 bytes are stored inline and are **safe**
- Primitive types (int, float, bool) are stored inline in `TVMFFIAny` and are **safe**

## Files

| File | Description |
|------|-------------|
| `dlclose_demo.cc` | C++ library with safe and affected type examples |
| `run.py` | Demo script showing all types |
| `test_types.py` | Individual test cases for each type |
| `CMakeLists.txt` | Build configuration |

## Build

```bash
cmake -B build && cmake --build build
```

## Reproduce the Crash

### Quick Demo (crashes at end)

```bash
python run.py
```

### Individual Type Tests

```bash
# List all tests
python test_types.py list

# Run safe tests (no crash)
python test_types.py all_safe

# Run individual crash tests
python test_types.py crash_large_string
python test_types.py crash_array
python test_types.py crash_map
python test_types.py crash_function_forced
```

## Type Classification

### Safe Types (No Crash)

These types are stored inline, no heap allocation:

| Type | Example | Why Safe |
|------|---------|----------|
| `int` | `add_int(10, 20)` | Stored inline in TVMFFIAny |
| `float` | `add_float(1.5, 2.5)` | Stored inline in TVMFFIAny |
| `bool` | `negate_bool(True)` | Stored inline in TVMFFIAny |
| Small `String` (≤7 bytes) | `small_string()` → "Hi" | SSO - stored inline |
| Max SSO `String` (7 bytes) | `max_sso_string()` → "1234567" | SSO boundary |

### Affected Types (Will Crash)

These types are heap-allocated with `Deleter_` in the library:

| Type | Example | Why Affected |
|------|---------|--------------|
| Large `String` (>7 bytes) | `large_string()` | Exceeds SSO, heap allocated |
| `Bytes` (>7 bytes) | `large_bytes()` | Same as String |
| `Array<Any>` | `make_array()` | Always heap allocated |
| `Map<K,V>` | `make_map()` | Always heap allocated |
| `Shape` | `make_shape()` | Heap allocated for large shapes |
| `Function` | `make_adder(10)` | FunctionObj is heap allocated |
| Nested structures | `make_nested()` | Multiple levels of affected types |
| Empty containers | `empty_array()`, `empty_map()` | Still heap allocated |

### Edge Cases

| Test | Size | Behavior |
|------|------|----------|
| `safe_boundary_0` | 7 bytes | Safe (max SSO) |
| `crash_boundary_8` | 8 bytes | Crash (first size to heap allocate) |

## Deletion Order Matters for Functions

The `crash_function` test may not crash because of Python's deletion order:

```python
del adder, make_adder, mod  # adder deleted first!
```

When `adder` is deleted, `make_adder` still holds a module reference, so the library is still loaded. Use `crash_function_forced` which explicitly deletes module references first:

```python
del make_adder  # Remove wrapper's module reference
del mod         # Unload the module (dlclose)
gc.collect()    # Force cleanup
del adder       # NOW this crashes - Deleter_ is unmapped
```

## Code Examples

### Safe: Integer (inline)

```cpp
int add_int_impl(int a, int b) { return a + b; }
TVM_FFI_DLL_EXPORT_TYPED_FUNC(add_int, add_int_impl);
```

### Safe: Small String (SSO)

```cpp
String small_string_impl() { return String("Hi"); }  // 2 bytes - fits in SSO
TVM_FFI_DLL_EXPORT_TYPED_FUNC(small_string, small_string_impl);
```

### Affected: Large String (heap)

```cpp
String large_string_impl() {
  return String("This is a long string that exceeds SSO");  // >7 bytes
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(large_string, large_string_impl);
```

### Affected: Array (always heap)

```cpp
Array<Any> make_array_impl() {
  Array<Any> arr;
  arr.push_back(1);
  arr.push_back(2);
  arr.push_back(3);
  return arr;
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_array, make_array_impl);
```

### Affected: Function (closure)

```cpp
Function make_adder_impl(int x) {
  return Function::FromPacked([x](PackedArgs args, Any* rv) {
    int y = args[0].cast<int>();
    *rv = x + y;
  });
}
TVM_FFI_DLL_EXPORT_TYPED_FUNC(make_adder, make_adder_impl);
```

## Workaround

Use `keep_module_alive=True` (the default) to prevent the library from being unloaded:

```python
mod = tvm_ffi.load_module("libdlclose_demo.so", keep_module_alive=True)
```

This keeps a global reference to the module, preventing `dlclose()` until process exit.

## Related Source Files

- `tvm/ffi/memory.h` - `make_object<T>()` and `Deleter_` implementation
- `tvm/ffi/string.h` - String/Bytes with SSO (7-byte threshold)
- `src/ffi/extra/library_module.cc` - `LibraryModuleObj` with `self_strong_ref`
- `src/ffi/extra/library_module_dynamic_lib.cc` - `DSOLibrary` with dlopen/dlclose
