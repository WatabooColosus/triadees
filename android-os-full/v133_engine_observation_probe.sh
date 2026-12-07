#!/usr/bin/env bash
set -euo pipefail
# Compile the actual production JNI function with the same mutex contract.
# This certifies observation under contention, not llama model inference.
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
{
  printf '#include <jni.h>\n#include <mutex>\n#include <thread>\n#include <cassert>\n#include <iostream>\nstatic std::mutex gate;\n'
  sed -n '/^extern "C" JNIEXPORT jint JNICALL$/,$p' android-os-profiles/nomic_jni.cpp
  cat <<'CPP'
int main(){
  auto state=[](){return Java_co_wataboo_triade_standalone_NativeInference_engineStateNative(nullptr,nullptr);};
  assert(state()==0);
  {
    std::lock_guard<std::mutex> hold(gate);
    std::thread probe([&](){assert(state()==1);});
    probe.join();
  }
  assert(state()==0);
  std::cout<<"V133_SHARED_ENGINE_OBSERVATION_PASS idle=0 busy=1 released=0 no_reservation=true\n";
}
CPP
} > "$work/probe.cpp"
g++ -std=c++17 -pthread -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" "$work/probe.cpp" -o "$work/probe"
"$work/probe"
