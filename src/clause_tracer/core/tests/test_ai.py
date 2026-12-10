"""The AI request shapes: the call inputs and the request hash (S8-M7-T6)."""

from clause_tracer.core import CallInputs, StepInputs, request_sha256
from clause_tracer.core.tests.shapes_for_tests import make_request


def test_call_inputs_hold_the_key_and_change_the_request_hash() -> None:
    inputs = CallInputs(call_key="5")
    assert inputs.call_key == "5"
    assert isinstance(inputs, StepInputs)
    bare = make_request(inputs=StepInputs())
    keyed = make_request(inputs=inputs)
    assert request_sha256(keyed) != request_sha256(bare)
