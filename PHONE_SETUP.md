# Connecting this agent to a real phone line

Right now you talk to the agent through your **browser**. This file explains, in
simple words, how the *same* agent could instead answer a **real phone call** —
so someone could literally dial a number and talk to it.

> This is an explanation, not a step-by-step build. It tells you what's involved
> and what it would cost.

---

## The big idea (it's simpler than it sounds)

Today, your **browser** joins a "room" and the agent joins the same room — they
talk through that room.

For phones, it's the same picture, just a different visitor:

```
Today:   browser  →  joins room  →  agent answers
Phone:   caller   →  joins room  →  agent answers
```

To the agent, a phone caller is **just another person in the room talking**. So
the brain of the app — the part that listens, thinks, and speaks
(`agent.py`) — **barely changes.** You're only swapping the *front door*, not the
agent itself.

---

## Why it needs one extra piece

Phones don't speak the same "language" as web browsers:

- Browsers use **WebRTC** (modern internet audio).
- Phones use **SIP** (the standard telephone-network language).

So you need a translator in the middle. LiveKit already has one — it's called
**LiveKit SIP**. It connects the phone world to your agent's room.

The full path looks like this:

```
Real phone  →  Phone provider  →  LiveKit SIP  →  room  →  your agent
              (Twilio/Telnyx/etc.)
```

---

## What you'd need to add

1. **A phone number** — bought from a telephony provider like **Twilio**,
   **Telnyx**, or **Plivo**. They give you the number and a "SIP trunk" (the
   pipe that carries calls).
2. **LiveKit SIP** — LiveKit's phone-bridge service, plus a small rule that says:
   *"when a call comes in, put the caller in a room and send the agent in."*
3. **Your existing agent** — joins that room, exactly like it does now. Almost no
   code change.

That's it: **phone number + SIP trunk + LiveKit SIP**, and the agent you already
built does the rest.

---

## The honest catches (important)

This is where it stops being "free and on your laptop":

- **It costs money.** The phone number has a monthly fee and calls are charged
  per minute by the provider. (The agent/AI part is still free and local.)
- **It can't run on `localhost` anymore.** The phone company has to be able to
  *reach* your LiveKit server over the internet. So LiveKit must run somewhere
  **publicly reachable** — a cloud server, or your machine exposed through a
  public address/tunnel. The easiest option is **LiveKit Cloud**, which runs the
  SIP part for you.
- **Phone audio is lower quality** than a computer mic (older, narrower sound).
  The speech-to-text and voice still work, but you may want to tune the models or
  pick a clearer voice.
- **No web page needed for calls.** On the phone path, the phone itself is the
  "client", so the browser UI and `server.py` aren't used for calls.

---

## In one sentence

**Same agent brain — just add a phone number, a SIP trunk, and LiveKit's SIP
bridge, and host LiveKit where the phone network can reach it.**

If your friend wants to actually build this, the thing to search for is
**"LiveKit SIP / telephony"** in the LiveKit docs — that's the official guide for
turning a LiveKit agent into a phone agent.
