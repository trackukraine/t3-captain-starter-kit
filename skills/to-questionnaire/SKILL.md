---
name: "to-questionnaire"
description: "Turn questions the user can't answer alone into a short form for one person to fill in. Only when the user types the skill name or asks for a questionnaire."
disable-model-invocation: true
---

# To questionnaire

Write a **questionnaire** that one person can fill in on their own time or go through with the user in a meeting. They know something the user needs.

Ask the user only about the **send**: who it goes to and what has to come back. The questions in the form cover what the recipient knows and the user doesn't.

## Steps

1. **Settle the send.** From the thread and task files, work out who it goes to, what that person knows, and which decisions or facts the user needs back. Ask about whatever is missing in one message. Done when you can name the recipient and list what the user must be able to decide afterwards.
2. **Remove what you can answer.** Look up every question in the code, docs, and task files first. Done when each remaining question needs this person.
3. **Write the form** with the structure below, in plain words the recipient uses. Save it as `tasks/<YYYY-MM-DD>-questions-for-<name>-<topic>.md`, or where the project keeps such files. Done when every item from step 1 has a question.
4. **Hand it to the user** with a link. The user sends it. Share or send it yourself only if the user asks.

Leave out secrets, private contact details, and anything the recipient shouldn't see. If you are unsure about an item, ask the user.

## Structure

Put the most important questions first, because there may be only one round. Use headings by theme once there are more than about five questions.

```markdown
# <Title>

**Why I'm asking:** <the decision that depends on this>
**From:** <name> **To:** <name>
**Where your answers go:** <document, ticket, or task>
**Needed by:** <date, or "no deadline"> **Takes about:** <minutes>

<One short paragraph with the background they need.>

Partial answers and "I don't know" are useful. Mark anything you're unsure of.

## <Theme>

### 1. <One question, one idea>
Why it matters: <one line, only if the question could be misread>

Answer:

## Anything else?
Is there anything we should have asked?
```

When the answers come back, record them in the task file with the person's name and the date. An unanswered question stays open.

Adapted from `to-questionnaire` in [mattpocock/skills](https://github.com/mattpocock/skills) (MIT License, see [LICENSE](LICENSE)).
