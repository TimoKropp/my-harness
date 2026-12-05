"""Context condenser (after custom-openai's compact()).

Step 1 cuts the older half of long tool results the model has already read
(the minimal sample's shorten()). Step 2, if the prompt is still over
CONDENSE_AT_TOKENS, asks the model to summarize the older turns into notes
(goal, commands run, results, open problems) and replaces them with one
summary message. The last KEEP_TURNS turns and every unread tool result stay
unchanged.
"""

import json
import os

CONDENSE_AT_TOKENS = int(os.environ.get("CONDENSE_AT_TOKENS", "120000"))
KEEP_TURNS = 10  # assistant turns (with their tool results) kept unchanged
MIN_OLD_TURNS = 4  # fewer older turns than this are not worth a summary call
CUT_KEEP = 1000  # characters a cut tool result keeps
SUMMARY_PROMPT = (
    "The conversation is getting long, so the older turns will be replaced by your notes. Write "
    "concise notes that let you continue without them: the goal, the commands you ran (and which "
    "files you read or wrote, with paths), the results and numbers so far, and the open problems "
    "and next steps. Be specific; no tool calls.")
NOTES_HEAD = "Notes on the work so far (the older turns were condensed into this summary):\n"


def size(messages):
  """Characters of the conversation as JSON; the token estimate scales with it."""
  return sum(len(json.dumps(m, ensure_ascii=False, default=str)) for m in messages)


def last_assistant(messages):
  return max((i for i, m in enumerate(messages) if m["role"] == "assistant"), default=-1)


def shorten(messages):
  """Step 1: cuts the older half of long tool results; unread results stay. Returns the count."""
  unread_from = last_assistant(messages) + 1
  long = [i for i, m in enumerate(messages[:unread_from])
          if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP]
  cut = long[: max(1, len(long) // 2)] if long else []
  for i in cut:
    messages[i]["content"] = (messages[i]["content"][:CUT_KEEP]
                              + "\n[... cut to save context; run the tool again if needed]")
  return len(cut)


def split_point(messages, keep_turns=KEEP_TURNS):
  """Index of the first kept message (an assistant turn), or None if too little is older."""
  turns = [i for i, m in enumerate(messages) if m["role"] == "assistant"]
  if len(turns) < keep_turns + MIN_OLD_TURNS:
    return None
  return turns[-keep_turns]


def replace(messages, cut, notes):
  """System prompt and task, one summary message, then the kept turns."""
  return messages[:2] + [{"role": "user", "content": NOTES_HEAD + notes.strip()}] + messages[cut:]


async def condense(messages, prompt_tokens, ask, log, threshold=CONDENSE_AT_TOKENS):
  """Condenses `messages` in place when `prompt_tokens` exceeds `threshold`.

  ask(messages) -> notes text (or None) is one tool-less model call.
  log(line) records the "CONDENSED: before->after tokens" line.
  Returns whether anything changed.
  """
  if not prompt_tokens or prompt_tokens <= threshold:
    return False
  chars0 = size(messages) or 1

  def estimate():
    return int(prompt_tokens * size(messages) / chars0)

  cut_results = shorten(messages)
  summarized = 0
  if estimate() > threshold:
    cut = split_point(messages)
    if cut is not None:
      notes = await ask(messages[:cut] + [{"role": "user", "content": SUMMARY_PROMPT}])
      if notes and notes.strip():
        summarized = cut - 2
        messages[:] = replace(messages, cut, notes)
  if not cut_results and not summarized:
    return False
  await log(f"CONDENSED: {prompt_tokens}->{estimate()} tokens "
            f"(cut {cut_results} tool results, summarized {summarized} messages)")
  return True
