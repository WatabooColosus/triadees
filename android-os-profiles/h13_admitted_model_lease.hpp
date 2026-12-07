#pragma once
// Lab contract only: the trusted caller supplies fresh resource admission.
// Keep all synchronous model/context ownership inside work; no resource escape.
#include "h13_model_lease.hpp"
#include <functional>
#include <stdexcept>
#include <string>

inline void with_admitted_model_lease(
    const std::string& model,
    const std::function<bool()>& admit,
    const std::function<void()>& work) {
    if (!admit || !work || !admit())
        throw std::runtime_error("native preflight denied");
    TriadeModelLease lease(model);
    if (!admit())
        throw std::runtime_error("native under-lease admission denied");
    work();
}
