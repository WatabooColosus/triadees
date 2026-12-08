"""Definition matching is not functional certification or activation."""

from triade.core.neuron_creator import NeuronCreator
from triade.core.neuron_registry import NeuronRegistry


def test_registry_lookup_does_not_create_or_replace(tmp_path):
    path = tmp_path / "neurons.sqlite3"
    args = {
        "domain": "mobile_cognition",
        "trigger": "repeated:response_echo",
        "name": "pv18-response-echo",
    }
    lookup = NeuronRegistry.find_existing_capability
    assert lookup(path, **args)["status"] == "registry_unavailable"
    assert not path.exists()
    registry = NeuronRegistry(path)
    assert lookup(path, **args)["status"] == "no_match"
    spec = NeuronCreator().create(
        name="existing",
        mission="Evaluar repeticiones",
        domain=args["domain"],
        triggers=[args["trigger"]],
        inputs_allowed=["operational_metadata"],
        outputs_allowed=["diagnostic_proposal"],
    )
    ident = registry.create_if_missing(spec)
    match = lookup(path, **args)
    assert match["status"] == "compatible_definition"
    assert match["neuron_id"] == ident
    assert registry.get_neuron("existing")["status"] == "candidate_detected"
    registry.update_status("existing", "quarantined")
    assert lookup(path, **args)["status"] == "existing_requires_review"
    assert len(registry.list_neurons()) == 1
