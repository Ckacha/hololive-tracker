# hololive-tracker

A Slack bot that posts Hololive karaoke streams to a channel and DMs you when the members you follow stream. Pick members and reminder times at [holotrack.ckacha.dev](https://holotrack.ckacha.dev)

Right now its mainly something that you can use to keep track of certain livestreams, but I eventually want to try and make it so that I can automatically download unarchived karaokes (which is the reason why #unarchived-holo-karaokes exits :p)

## How it's made

- Slack bot: `bot/` polls the [Holodex](https://holodex.net) API every 2 minutes. `tracker.py` starts it.
- Astro(https://astro.build) Web Page: Sign in with Slack + settings saved in sqlite which is shared with the bot.

## Run it locally

1. Install Python 3.11+ and Node 22.23+.
2. Copy `.env.example` to `.env` and fill in your Holodex key and dev Slack app details.
3. Run `npm install`, `npm install --prefix web` and `python -m pip install -r requirements.txt`.
4. Run `npm run dev`, then open https://localhost:4321.
