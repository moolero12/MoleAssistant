# Conversation interface

- **FR-001** Open a conversation window through the normal Windows launcher
  with activation by voice, a pause control and hold-to-talk by mouse or Space.
- **FR-002** Show each recognized request and the corresponding result in the
  session history. Render Markdown from provider responses as native text, with
  no executable HTML, network assets or automatic link opening.
- **FR-003** Present the result while its audio is preparing. Display explicit
  preparing, ready, playing and unavailable states. Play the result on demand
  and permit replay. Keep the early acknowledgement for remote notes.
- **FR-004** Pause wake listening and wait for its stream to close before manual
  playback. Resume listening after playback only if it was armed.
- **FR-005** Keep conversation contents and generated reply audio in the app
  session. Limit retained audio by dropping the oldest conversation entries.

## Verification

- Start the normal launcher, issue a local request and check its playback button.
- Request a notes summary and verify that the formatted result appears while the
  audio button is disabled. Start and replay the audio when it is ready.
- Check that a synthesis failure leaves the reply visible and that the audio
  button reports it as unavailable. Confirm wake detection resumes after reply
  playback, and stays paused if the user disabled it.
- Render headings, emphasis, numbered lists, quotes, code and tables from a
  synthetic reply. Verify the app does not open links or fetch embedded images.
