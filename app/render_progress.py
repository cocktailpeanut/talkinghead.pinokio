from contextvars import ContextVar
from functools import wraps

from ampixa_talkinghead.web.server import JobManager


_update_job = ContextVar("update_job", default=None)
_frame_queued = ContextVar("frame_queued", default=None)


class FrameProgressJobManager(JobManager):
    def snapshot(self):
        state = super().snapshot()
        if state["status"] in ("queued", "running") and "frames_total" not in state:
            state["progress"] = 0
            if state["stage"] == "Rendering video":
                state["stage"] = "Preparing audio and motion"
        return state

    def _run(self, job_id, inputs):
        def update(**values):
            self._update(job_id, **values)

        token = _update_job.set(update)
        try:
            super()._run(job_id, inputs)
        finally:
            _update_job.reset(token)


def configure_frame_progress():
    from ampixa_talkinghead import avatar

    # The pinned renderer knows the planned frame count and queues each frame here.
    render = avatar.Avatar._render_video

    @wraps(render)
    def render_video(self, motion, *args, **kwargs):
        update = _update_job.get()
        if update is None:
            return render(self, motion, *args, **kwargs)

        total = len(motion)
        completed = 0
        update(stage=f"Rendering frame 0 / {total}", progress=0, frames_total=total, frames_rendered=0)

        def frame_queued():
            nonlocal completed
            completed += 1
            stage = "Finalizing video" if completed == total else f"Rendering frame {completed} / {total}"
            update(stage=stage, progress=min(99, completed * 100 // total), frames_rendered=completed)

        token = _frame_queued.set(frame_queued)
        try:
            return render(self, motion, *args, **kwargs)
        finally:
            _frame_queued.reset(token)

    class ProgressCompositor(avatar.Compositor):
        def composite(self, source_index, chw, source=None):
            super().composite(source_index, chw, source)
            frame_queued = _frame_queued.get()
            if frame_queued is not None:
                frame_queued()

    avatar.Avatar._render_video = render_video
    avatar.Compositor = ProgressCompositor
