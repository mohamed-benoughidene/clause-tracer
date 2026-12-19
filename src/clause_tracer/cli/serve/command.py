"""The `serve --stdio` command (S12A-M2-T7).

Input:   the command environment, or None to build the real one.
Output:  the exit code of the session.
Effects: takes over the process streams, then runs the engine session.
"""

from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.streams import take_over_streams


def serve(env: CliEnv | None = None) -> int:
    """Run the engine over standard input and output."""

    protocol = take_over_streams()
    chosen = env if env is not None else build_cli_env()
    channel = Channel(protocol.writer)
    return int(Session(env=chosen, channel=channel, methods=METHODS).run(protocol.reader))
