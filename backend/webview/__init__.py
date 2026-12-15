"""The shell resolves the task to its declared service, never to a frame-supplied URL."""

from service.runtime import Runtime


def open_task(runtime: Runtime) -> dict[str, str]:
    return {"taskId": runtime.live().task}
