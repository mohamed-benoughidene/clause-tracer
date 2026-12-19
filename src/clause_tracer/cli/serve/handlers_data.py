"""The data handlers: delete, playbooks, customers, settings and the key.

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: deletes reviews, saves playbooks, customers, settings and the key.
"""

import dataclasses
from collections.abc import Mapping

from clause_tracer.cli.engine import delete_all_reviews
from clause_tracer.cli.logs import open_log
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.params import need_review_id
from clause_tracer.cli.serve.runs import RUN_JOIN_SECONDS
from clause_tracer.cli.serve.session import Context


def _stop_the_run(context: Context, *, only_review: object = None) -> None:
    """Cancel the run, wait for it, and refuse when it does not stop."""

    session = context.session
    thread = session.run_thread
    review_id = session.run_review
    if thread is None or not thread.is_alive():
        return
    if only_review is not None and review_id != only_review:
        return
    flag = session.run_flag
    if flag is not None:
        flag.set()
    thread.join(timeout=RUN_JOIN_SECONDS)
    if thread.is_alive():
        assert review_id is not None
        raise ReviewRunning(review_id)


def delete_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete one review; a missing one is not an error (I8)."""

    review_id = need_review_id(params)
    _stop_the_run(context, only_review=review_id)
    store = context.engine.store
    existed = store.load_review(review_id) is not None
    store.delete_review(review_id)
    return {"deleted": 1 if existed else 0}


def delete_all(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Delete every review and the log files, then open the log again."""

    _stop_the_run(context)
    session = context.session
    engine = context.engine
    count = delete_all_reviews(engine.store, engine.data_dir, engine.logger)
    new_logger = open_log(engine.data_dir, engine.settings.log_level)
    session.engine = dataclasses.replace(engine, logger=new_logger)
    return {"deleted": count}
