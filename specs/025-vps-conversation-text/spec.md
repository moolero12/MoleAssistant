# VPS replies for display and narration

The VPS returns one Spanish reply for both the screen and voice. Prompts for
free-form replies request short paragraphs, complete sentences and simple
lists. Responses generated from typed data use readable templates. Structured
provider inputs, tool calls and response contracts stay separate from the
visible reply.

The existing notes endpoint applies the same instructions and Markdown table
fallback for OpenClaw and Groq. The fallback keeps each row and its column
labels together, including source citations. Ordinary prose and lists retain
their Markdown. The calendar endpoint already builds replies from typed data
and uses sentences or a simple agenda list.
