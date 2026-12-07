#!/usr/bin/env bash
# Laboratory only. Apply after the Android profiles bootstrap generates both JNI functions.
set -euo pipefail
cp ../android-os-profiles/h13_model_lease.hpp app/src/main/cpp/
python3 - <<'PY'
from pathlib import Path

p = Path("app/src/main/cpp/inference.cpp")
s = p.read_text()
marker = '#include "llama.h"'
anchor = "    std::string path(raw);env->ReleaseStringUTFChars(jpath,raw);"
assert s.count(marker) == 1
assert s.count(anchor) == 2
assert "TriadeModelLease" not in s
s = s.replace(marker, marker + '\n#include "h13_model_lease.hpp"', 1)
# Declare the lease before backend initialization and model/context unique_ptrs.
# Reverse destruction order frees the model before the lease is released.
s = s.replace(anchor, anchor + "\n    TriadeModelLease shared_lease(path);")
assert s.count("TriadeModelLease shared_lease(path);") == 2
p.write_text(s)
PY
echo H13_JNI_SHARED_LEASE_PATCHED_BOTH
