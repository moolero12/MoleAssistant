# Wake phrase plan

Use the Vosk small Spanish model with a constrained streaming grammar. Verify
results and word confidence on labelled WAV samples before exposing the
option. The detector depends on a local model and never provisions itself.
Porcupine supports custom Spanish phrases but adds an AccessKey dependency.
The upstream openWakeWord model set is English. Revisit these alternatives
if Vosk cannot pass a representative acoustic evaluation.

Reuse the hold-to-talk window and existing voice turn. Arming is explicit.
Keep only one audio input stream at a time. Close it before prompting or
responding. Disarm when focus is lost and on microphone faults. Use a short
separate command window after wake. Keep the existing intent and permission
policies in charge of all actions.

Tests use fakes for lifecycle and native devices and real offline WAVs for a
small acoustic baseline. Model weights and labelled audio remain local.
