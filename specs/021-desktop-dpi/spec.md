# High-DPI desktop and voice indicator

The native Windows conversation window must use the display's DPI and scale
its layout when it opens. The indicator shows separate shapes for idle, wake
activation, capture, processing and output. Motion is reserved for active
capture, processing and output, with still shapes when Windows animations
are disabled.

- Enable DPI awareness before creating Tk. Scale layout geometry and drawing
  coordinates from the window DPI while letting Tk render text in points.
- Keep the status readable at minimum size and retain the full-screen control
  and speech controls. Keep the existing keyboard shortcuts and voice flow.
- Draw the indicator on a native Canvas. Start at most one frame timer and
  cancel it when the indicator is hidden, settled or destroyed.
- Verify QHD with Windows scaling, minimum size, full-screen restoration and
  each signal state. Verify reduced motion without opening an audio device.
