"""Headless end-to-end test: join a fresh room like the browser, publish an
audio track, and verify the agent dispatches, joins, and speaks (we count the
audio frames it sends back)."""
import asyncio, json, urllib.request
import numpy as np
from livekit import rtc

async def main():
    d = json.load(urllib.request.urlopen("http://localhost:5000/token?identity=tester"))
    url, token, room_name = d["url"], d["token"], d["room"]
    print("joining room:", room_name)

    room = rtc.Room()
    agent_joined = asyncio.Event()
    frames = {"n": 0, "bytes": 0}

    @room.on("participant_connected")
    def on_p(p): print("participant joined:", p.identity, "kind:", p.kind)

    @room.on("track_subscribed")
    def on_track(track, pub, participant):
        print("subscribed to track from", participant.identity, track.kind)
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            agent_joined.set()
            async def read():
                stream = rtc.AudioStream(track)
                async for ev in stream:
                    frames["n"] += 1
                    frames["bytes"] += len(ev.frame.data)
            asyncio.create_task(read())

    await room.connect(url, token)
    print("connected. local participant:", room.local_participant.identity)

    # Publish a silent mic track so the agent sees SOURCE_MICROPHONE.
    source = rtc.AudioSource(48000, 1)
    track = rtc.LocalAudioTrack.create_audio_track("mic", source)
    await room.local_participant.publish_track(
        track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
    print("published mic track")

    # Push ~3s of silence so the track is live.
    async def push_silence():
        frame = rtc.AudioFrame.create(48000, 1, 480)
        np.frombuffer(frame.data, dtype=np.int16)[:] = 0
        for _ in range(300):
            await source.capture_frame(frame)
            await asyncio.sleep(0.01)
    asyncio.create_task(push_silence())

    try:
        await asyncio.wait_for(agent_joined.wait(), timeout=25)
        print("RESULT: AGENT JOINED + PUBLISHED AUDIO [OK]")
    except asyncio.TimeoutError:
        print("RESULT: TIMEOUT - agent never published audio [FAIL]")

    await asyncio.sleep(6)  # collect greeting audio frames
    print(f"agent audio frames received: {frames['n']}  bytes: {frames['bytes']}")
    await room.disconnect()

asyncio.run(main())
