# Security & Privacy

## API Key

**Always store your LLM API key in `config.json` (gitignored) or as an
environment variable — never commit it.**

If you suspect your key has leaked:

1. Rotate it immediately at the provider's console.
2. Search your history for the key prefix (e.g. `sk-...`) and purge.
3. Check git history: `git log -p --all -S "<your-key-prefix>"`.

This repository's `.gitignore` excludes `config.json`, but please double-check
before pushing.

## Audio & Privacy

- Audio captured by WASAPI loopback is processed **locally** by
  `faster-whisper`; only the transcribed text (the question) is sent to
  your configured LLM provider.
- The LLM request includes your loaded resume/JD as system context. Only
  configure providers you trust with that data.
- Hold `F8` (configurable) to "freeze" — this prevents further answer
  streaming to the overlay, useful if you need to think about an answer
  without the AI continuing to expand it on screen.
- For maximum privacy, run against a **local LLM** (Ollama, LM Studio,
  vLLM) by pointing `llm.base_url` to its OpenAI-compatible endpoint.

## Consent

This software makes it easy to record interview questions. **Always
obtain consent from all participants** before using. Recording without
consent may be illegal in your jurisdiction.
