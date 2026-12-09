"""Finish the canonical Runner's restricted synthetic rules-only cycle."""

from importlib import import_module

from .contracts import OutputPacket
from .output_gate import sanitize_user_response
from .run_artifacts import write_run_artifacts, write_run_integrity
from .triadic_cycle import build_triadic_cycle_trace, verify_triadic_cycle_trace


def finish_isolated_cycle(
    runner,
    packet,
    signals,
    memory,
    crystal,
    plan,
    plan_dict,
    safety,
    run_path,
    signal_id,
    crystal_id,
    safety_id,
    model_result,
):
    inference = runner.isolated_inference
    scope = "synthetic_shared_inference" if inference else "synthetic_rules_only"
    if (
        safety.status != "approved"
        or safety.human_approval_required
        or plan.tools
        or (inference and model_result.get("error") == "pre_inference_veto")
    ):
        output = OutputPacket(
            packet.run_id,
            "Ejecución no admitida por la política del laboratorio.",
            status="blocked",
            actions_taken=["isolated_cycle_veto"],
        )
    elif inference and not model_result.get("ok"):
        output = OutputPacket(
            packet.run_id,
            "Evaluación del Hipotálamo no disponible.",
            status="blocked",
            actions_taken=["isolated_inference_failed"],
        )
    else:
        if inference:
            from .runner_isolated_inference import prepare_compact_context

            prepare_compact_context(runner, packet, memory)
        output = runner.central.respond(packet, signals, memory, crystal, plan)
        if inference:
            mobile = import_module("mobile_cycle")

            echo = (
                output.model_ok
                and output.model_provider == runner.model_provider
                and mobile.is_response_echo(packet.user_input, output.response)
            )
            if (
                not output.model_ok
                or output.model_provider != runner.model_provider
                or echo
                or "<|" in output.response
                or "\x00" in output.response
                or len(output.response.encode("utf-8")) > 2048
            ):
                output = OutputPacket(
                    packet.run_id,
                    "Respuesta del modelo no admitida en el laboratorio.",
                    status="blocked",
                    actions_taken=["isolated_inference_failed"],
                    model_error="response_echo" if echo else "invalid_model_output",
                )
    gate = sanitize_user_response(output.response, packet.user_input, signals.intent)
    if inference and output.model_ok and gate["modified"]:
        output = OutputPacket(
            packet.run_id,
            "Respuesta del modelo no admitida en el laboratorio.",
            status="blocked",
            actions_taken=["isolated_output_gate_rejected"],
            model_error=gate["reason"],
        )
    else:
        output.response = gate["response"]
    output.memory_diff = {
        **runner.bodega.store_episode(packet, output),
        "signal_id": signal_id,
        "crystal_id": crystal_id,
        "safety_id": safety_id,
        "hypothalamus_model_ok": bool(model_result.get("ok")),
        "central_model_ok": output.model_ok,
        "learning_admitted": False,
        "compact_context": packet.context.get("compact_context_receipt"),
        "scope": scope,
    }
    report = runner.verifier.verify(output, safety, crystal=crystal, memory=memory)
    verification_id = runner.bodega.store_verification_report(report)
    output.memory_diff["verification_report_id"] = verification_id
    trace = build_triadic_cycle_trace(
        input_packet=packet,
        signals=signals,
        memory=memory,
        crystal=crystal,
        plan=plan_dict,
        safety=safety,
        output=output,
        hypothalamus_model_result=model_result,
    )
    verification = verify_triadic_cycle_trace(trace)
    if verification["status"] != "verified":
        raise RuntimeError("isolated cycle trace invalid")
    artifacts = {
        "input.json": packet.to_dict(),
        "signals.json": signals.to_dict(),
        "memory.json": memory.to_dict(),
        "crystal.json": crystal.to_dict(),
        "plan.json": plan_dict,
        "safety.json": safety.to_dict(),
        "output.json": output.to_dict(),
        "report.json": report.to_dict(),
        "triadic_cycle_trace.json": trace.to_dict(),
        "triadic_cycle_trace_verification.json": verification,
    }
    names = write_run_artifacts(run_path, artifacts)
    write_run_integrity(
        run_path=run_path,
        integrity={
            "run_id": packet.run_id,
            "artifacts": names,
            "scope": scope,
            "trace": verification,
            "closed": True,
            "production": False,
        },
    )
    return {
        "run_id": packet.run_id,
        "status": output.status,
        "response": output.response,
        "report": report.to_dict(),
        "trace": verification,
        "degraded_components": trace.degraded_components,
        "hypothalamus_model": model_result,
        "central_model": {"provider": output.model_provider, "ok": output.model_ok},
        "native_execution_attested": False,
        "run_path": str(run_path),
        "scope": scope,
        "full_runner": False,
        "learning_admitted": False,
        "production": False,
    }
