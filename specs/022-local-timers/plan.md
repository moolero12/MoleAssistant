# Timer implementation plan

- Register start, query and cancel capabilities with the existing command
  graph. Parse durations as whole Spanish utterances before schema validation.
- Keep one timer store per voice window. Let the controller poll for expiries
  and update the panel, then queue narration through the existing output worker.
- Add the timer phrases to the shared catalogue. Reuse verified clips when
  regenerating the bank and validate the complete output before replacing it.
- Verify with deterministic clock tests and a Windows run with real output.
