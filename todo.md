more ways to notify people
    add a way to let each card pick where to send (slack / calendar / email / push)
    gcal
        https://developers.google.com/workspace/calendar/api/guides/create-events
        make a google cloud project, add a "connect google" button, bot adds an event for each matching stream
    email
        https://resend.com/docs/send-with-python
        make a resend account, verify ckacha.dev, get their email from slack sign-in, bot sends the email
    phone/browser push notif
        https://web.dev/articles/push-notifications-overview
        add a "turn on notifications" button, save each device, bot sends to it with pywebpush

idea is a yt-dlp thing on hakos that can both record and upload unarchived kareokes or smjth
    make the download feature work eventaully
    tested on hakos 2026-12-18: works, no cookies needed (test files in ~/ytdlp-test)
    recorder code fixes
        [ ] check the finished file (length + playable), not just yt-dlp's exit code (it exits 1 on good recordings)
        [ ] recordings survive bot restarts/deploys (own systemd job per recording)
        [ ] missing yt-dlp shouldn't crash the bot
        [ ] slack "saved" / "failed" messages
        [ ] yt-dlp uses node (--js-runtimes node) + the right ffmpeg path
    then
        [ ] test restarting the bot partway through a live stream
        [ ] push, set up yt-dlp + ffmpeg on hakos, set RECORD=true
    daily copy to this pc (pc pulls from hakos, since hakos can't push without an ssh server on the pc)
        [ ] powershell script: copy new finished recordings to C:\Users\Ckacha\Downloads\holoarchive, verify checksums, skip ones still recording
        [ ] daily windows scheduled task at 12 PM, runs later if the pc was off
        [ ] point it at the bot's real recordings folder (only ~/ytdlp-test has one for now)
        [ ] later: clean up old recordings on hakos (nothing gets deleted there for now)

Check how typescript uses/work with different languages 
    C:\Users\Ckacha\Desktop\Projects\hololive-tracker\web\src\lib\search.ts
    