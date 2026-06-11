---
name: get-chatgpt-session
description: Use when the user asks about ChatGPT session cookies, __Secure-next-auth.session-token, ChatGPT access tokens, chat.openai.com/backend-api, getting a ChatGPT login state, or debugging ChatGPT authentication. Guides Codex to avoid collecting or extracting session credentials and to use official APIs or user-authenticated browser workflows instead.
---

# Get ChatGPT Session

This skill handles requests involving ChatGPT session cookies, access tokens, or private ChatGPT backend endpoints.

## Safety Boundary

- Do not ask the user to paste ChatGPT session cookies, access tokens, refresh tokens, or `__Secure-next-auth.session-token`.
- Do not write, run, or preserve commands that exchange a ChatGPT session cookie for an access token.
- Do not call `chat.openai.com/backend-api` using extracted bearer tokens.
- Do not store sensitive cookies or tokens in `/tmp`, repo files, logs, shell history, screenshots, or final responses.
- If the user has already exposed a cookie or token in chat or a file, avoid repeating it and recommend logging out or rotating/revoking the credential where possible.

## Preferred Alternatives

When the user's real goal is to call OpenAI models or list model capabilities:

1. Use the official OpenAI API and current OpenAI documentation.
2. Ask for or use an API key only through the user's normal secret-management mechanism, environment variables, or existing project config.
3. Avoid copying secrets into command lines because shell history and process lists can expose them.

When the user's real goal is to inspect or interact with the ChatGPT web UI:

1. Use an authenticated browser workflow, such as the user's Chrome session if requested or necessary.
2. Interact only through visible UI actions.
3. Do not extract cookies, local storage, session tokens, bearer tokens, or hidden auth headers.

When the user's real goal is to debug login state:

1. Check non-sensitive facts first: URL, visible error messages, browser console errors, network status codes without auth headers, and whether the user is signed in.
2. Suggest browser-side remediation: refresh, clear site data, sign out and back in, check account status, or try another browser profile.
3. If API access is needed, redirect to official OpenAI API setup rather than ChatGPT web session reuse.

## Response Pattern

If the user asks to install or use a workflow that extracts ChatGPT session tokens:

1. Briefly say that you cannot help extract or use session cookies/access tokens.
2. Offer the closest safe path based on the goal: official OpenAI API, authenticated browser automation, or login-debugging steps.
3. If useful, create or update project code that uses `OPENAI_API_KEY` or another existing secret mechanism instead.

Keep the response concise and practical.
