# Privacy

citefilm runs on your own computer. It has no account, no telemetry and no server of its own.

## What stays on your computer

Your specs, scripts, narration audio, captions and rendered videos are written to your own disk and are not sent
anywhere by citefilm. citefilm collects no personal data, so there is nothing for it to keep or delete: the files it
writes stay on your disk until you delete them.

## When it uses the network

- **Downloads of open-source parts:** the first time you narrate or render, citefilm downloads the models and
  packages it needs (the Kokoro voice model and, if installed, a Whisper speech recogniser from Hugging Face; the
  HyperFrames renderer from npm). Their telemetry is switched off where the tools offer a switch.
- **Renders are offline:** scene pages are not allowed to load anything from the network.
- **The Claude Code plugin:** when you ask it to research a topic, its agents read the web sources you point them
  to through your own Claude Code session. What Claude Code does with your session is covered by Anthropic's terms
  and privacy policy, not by citefilm.
- **The plugin in ChatGPT and Codex:** the same skills read the web sources you point them to through your own
  ChatGPT or Codex session. What those apps do with your session is covered by OpenAI's terms and privacy policy,
  not by citefilm.

## Questions

Open an issue: https://github.com/Weekendwright/citefilm/issues
