more ways to notify people? checkmark here
EMAIL IS DONE BUT GET ALERTS@MAIL.CKACHA.DEV A PROFILE PICTURE

idea is a yt-dlp thing on hakos that can both record and upload unarchived kareokes or smjth
    recorder code fixes
        [ ] check the finished file (length + playable), not just yt-dlp's exit code (it exits 1 on good recordings)
        [ ] recordings survive bot restarts/deploys (own systemd job per recording)
        [ ] missing yt-dlp shouldn't crash the bot
        [ ] slack "saved" / "failed" messages
        [ ] yt-dlp uses node (--js-runtimes node) + the right ffmpeg path
    then
        [ ] test restarting the bot partway through a live stream
        [ ] push, set up yt-dlp + ffmpeg on hakos, set RECORD=true
    daily copy to this pc (UNRELATED ILL DO IT FOR HAKOS TO KHAOS ONLY)
        [ ] powershell script: copy new finished recordings to C:\Users\Ckacha\Downloads\holoarchive, verify checksums, skip ones still recording
        [ ] daily windows scheduled task at 12 PM, runs later if the pc was off
        [ ] point it at the bot's real recordings folder (only ~/ytdlp-test has one for now)
        [ ] later: clean up old recordings on hakos (nothing gets deleted there for now)

windows app that downloads streams to your own pc with yt-dlp 
    keep it windows only for now since i honestly have no idea if this thing can work on linux/mac(esp sincei dont even have a mac smh)