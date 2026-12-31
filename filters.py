"""Smoothing for jittery tracked points (shared by the air mouse and air writing)."""

import math


class OneEuroFilter:
    """The 1€ filter (Casiez et al., 2012): a low-pass filter whose strength adapts to speed.

    Slow movement -> heavy smoothing (kills jitter). Fast movement -> light smoothing (no lag).
      min_cutoff: smoothing at rest, in Hz. Lower = smoother but laggier.
      beta:       how quickly smoothing relaxes as speed increases.
    """

    def __init__(self, min_cutoff=2.0, beta=0.02, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.reset()

    def reset(self):
        self.t_prev = self.x_prev = None
        self.dx_prev = 0.0

    @staticmethod
    def _alpha(dt, cutoff):
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x, t):
        if self.t_prev is None:
            self.t_prev, self.x_prev = t, x
            return x
        dt = t - self.t_prev
        if dt <= 0:
            return self.x_prev
        dx = (x - self.x_prev) / dt
        a_d = self._alpha(dt, self.d_cutoff)
        dx_hat = a_d * dx + (1 - a_d) * self.dx_prev
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(dt, cutoff)
        x_hat = a * x + (1 - a) * self.x_prev
        self.t_prev, self.x_prev, self.dx_prev = t, x_hat, dx_hat
        return x_hat


class PointFilter:
    """One Euro filter for an (x, y) point."""

    def __init__(self, **kw):
        self.fx, self.fy = OneEuroFilter(**kw), OneEuroFilter(**kw)

    def reset(self):
        self.fx.reset()
        self.fy.reset()

    def __call__(self, pt, t):
        return self.fx(pt[0], t), self.fy(pt[1], t)
