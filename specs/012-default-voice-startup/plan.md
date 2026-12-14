# Implementation plan

Reuse the Windows launcher for the new root command and make its normal
voice path select wake support and bootstrap missing pinned models. Treat
the SSH path as optional during normal startup and retain strict diagnostics.

Schedule wake arming on the Tk event loop when the window opens. Keep the
existing worker-owned streams and stop signals. Restrict focus loss to
cancelling held manual capture while automatic listening belongs to the
explicitly opened app session. Keep the user's pause control visible.

Run the locked Python checks and fake-device tests, including the window
lifecycle and offline launcher fallback. Record the physical check separately.
