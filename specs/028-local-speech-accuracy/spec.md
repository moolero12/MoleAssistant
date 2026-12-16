# Local Spanish recognition accuracy

Normal desktop startup prefers the pinned multilingual Faster Whisper
`small` model with CPU INT8 inference. It uses a beam size of five,
650 milliseconds of speech padding and hints for common product names.
The installed `base` model remains a fallback when the default cannot
be prepared or loaded. Explicit model selections keep their own behavior.
The wake model, local audio handling and voice synthesis stay independent.
If the existing base model is available, use it for automatic responses to
explicit approval prompts. Keep ordinary replies on the primary recognizer.

## Evidence

Four local synthetic Spanish recordings include short dates, times, decimal
numbers, product names and a longer recap. With punctuation and case removed,
the previous configuration needed 18 word-level edits out of 175 reference
tokens. The new configuration needed three. Median processing rose from about
0.6 to 2.0 seconds across these recordings. The dataset checks the same
audio under both configurations; physical microphone quality remains a
separate check.

On the short synthetic approval fixtures, `small` misread «sí» as «C».
The installed `base` model read «sí» and «cancela» with the trailing silence
that a normal capture includes. The new primary profile returned an empty
transcript for a silent two-second input.
