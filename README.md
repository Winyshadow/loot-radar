# Loot Radar

Free games, better prices and what's coming out, all in one place on your PC.

*Made by **solitary_samurai**.*

Loot Radar finds the games you can keep for free, watches the prices of the games you want, tells you when a game you're waiting for is out, and can collect Twitch drops for you. It doesn't sell anything: it's there to save you money.

![Loot Radar's Home page](docs/screenshot.jpg)

*Home, with example data.*

## What's in it

| Page | What you can do there |
|---|---|
| **Home** | The best of today: what's free, what's cheaper on your wishlist, what's coming out, new trailers and your drops. Search any game to see its price |
| **Discover** | Trailers from the big game shows, for every platform. The **Release radar** gives you one alert on the day a game is out. Official Steam news for your games |
| **Loot** | Every game you can claim for free right now, with player and critic scores, and your wishlist's prices on Steam and at key shops |
| **Drops** | Every Twitch drop campaign, and the drops for your games, collected in the background if you want that |
| **Settings** | Everything is optional. A setup guide helps you the first time |

## The details

| Feature | Details |
|---|---|
| Free games | Everything you can keep from Epic, GOG, Steam, itch.io, IndieGala and more, with the end date and scores. Steam's free weekends have their own block. |
| In-game extras | Free skins, packs and beta keys for games you already have |
| Prices | Your Steam wishlist, and any game you add, with Steam's price and, with a free GG.deals key, the cheapest key shop. Search any game and see every edition, with add-ons listed apart |
| Is it a good price? | **Good price?** compares today's price with the lowest it has ever been. **Set my price** gives you one alert when a game costs that or less. You also see when the next big Steam sale starts |
| Before you buy a key | Key shops are resellers, not official stores. Loot Radar reminds you to check DRM, region, and whether you get a key or an account, and hides prices that look fake |
| Trailers and releases | Buttons under each game to wishlist it on Steam or compare its prices |
| Alerts | Pick what you hear about: in Loot Radar, as a Windows pop-up or in a Discord channel, with quiet hours |
| Your games | Your Steam library plus games installed with Epic, EA app, Battle.net, Ubisoft Connect, Xbox, Rockstar, Riot and GOG, and everything you own in GOG Galaxy and Epic's new launcher (no logins needed) |
| Twitch drops | For each game: **Off**, **Alerts**, **Auto-mine** (collects in the background with the built-in drop miner) or **Muted** (plays a real stream, muted and at the lowest quality, in its own window of Brave, Chrome, Edge or Vivaldi). See what's being mined, how long it still takes, and why a game isn't mining yet |
| On your phone | Optional: scan a QR code to use Loot Radar on your phone, at home or anywhere with Tailscale. Protected with a PIN; the phone never sees your keys or passwords |
| In the background | Runs next to the clock, and can start with Windows. New versions of Loot Radar and the miner install with one click |

## Install (Windows 10 or 11)

1. Download **LootRadarSetup.exe** from the [latest release](https://github.com/Winyshadow/loot-radar/releases/latest).
2. Open it. Windows may say *"Windows protected your PC"* because the installer isn't code-signed: click **More info → Run anyway**.
3. Click through the installer (no admin rights needed). Loot Radar opens in its own window, and the setup guide walks you through the rest.

Loot Radar then lives in the Start menu and in the system tray (the ^ icons next to the clock). Closing its window keeps it running in the tray; double-click the tray icon to open it again. Uninstall it like any app (Settings → Apps); it asks whether to keep your settings.

<details><summary>Other way: the zip with START.bat (needs no installer)</summary>

1. Click the green **Code** button on this page and choose **Download ZIP**.
2. Right-click the zip → **Extract All**, and put the folder somewhere permanent (e.g. `Documents\Loot Radar`).
3. Double-click **START.bat**. The first start installs everything it needs (including Python, if you don't have it) and opens the dashboard in your browser at <http://127.0.0.1:5577>. Double-click the tray icon, or START.bat again, to reopen it.
4. Optional: double-click **Create Desktop Shortcut.bat** for a desktop icon.

Already using the zip? **Settings → Updates → Switch to the installer version** moves you over, with your settings and the miner.
</details>

## Set up (about 10 minutes, once)

The first time Loot Radar starts, a **setup guide** walks you through these steps one at a time. They're all optional: free games, trailers and the Release radar work without any of them. You can run the guide again from the top of **Settings**, or do it all yourself under **Settings → Setup**:

| Step | What it's for | What to do |
|---|---|---|
| Steam | Your wishlist's prices and your games | Get a key at [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey) (domain: `localhost`, click Register **once**, then approve the request in the Steam app on your phone under 🔔 notifications), paste it with your profile link. Your Steam profile's **Game details** must be **Public** |
| GG.deals | Key shop prices and **Good price?** | Get a free key at [gg.deals/api](https://gg.deals/api/) and paste it under **Settings → Game deals** |
| Drop miner | Collecting Twitch drops | Press **Install miner**, then **Log the miner in to Twitch** and sign in |
| Link games | Twitch drops | Link your game accounts at [twitch.tv/drops/campaigns](https://www.twitch.tv/drops/campaigns), or drops never arrive. Then pick your games under **Drops → Browse** or **My games** |
| Discord | Alerts in a Discord channel too | In your server: channel ⚙️ → **Integrations → Webhooks → New Webhook → Copy Webhook URL**. Paste it and press **Send test** |

## Updating

Loot Radar tells you (in the app, and in Discord if you use it) when there's a new version of itself or of the miner. Press the button in **Settings → Updates** and it updates and restarts by itself. Your settings are kept.

## Good to know

- Right-click the tray icon → **Quit Loot Radar** to stop it (or **Quit Loot Radar and the miner**). **Show log** opens its log file.
- Something wrong? Tray icon → **Show log**. (Zip copy: run `START.bat console` from a command prompt to see the log live.)
- Prefer your browser over Loot Radar's own window? Settings → Preferences → **Open the dashboard in my browser instead**.
- Everything personal (Steam key, Discord webhook, Twitch sign-in) stays on your PC: in `%LOCALAPPDATA%\Loot Radar` (zip copy: `app\data`) and `%APPDATA%\TwitchDropsMiner`. It's never uploaded.
- Free games and in-game extras come from [GamerPower.com](https://www.gamerpower.com/) and the Epic store. To find scores, Loot Radar looks up the names of those free games on Steam. [IGDB.com](https://www.igdb.com/) scores, game shows, trailers, release dates and Steam's free weekends come ready-made from this project's GitHub page. Prices come from Steam and [GG.deals](https://gg.deals/): Loot Radar asks them about the games on your list. Pictures of trailers load from IGDB, and a trailer plays from YouTube only after you press **Play**. Nothing about you or your library goes to the maker of Loot Radar, unless you write it in the Feedback form.
- Auto-mine uses [Twitch Drops Miner](https://github.com/SimpliAj/twitchdropsminer), which earns watch time without playing the video. That goes against Twitch's rules on cheating rewards, so there's some risk to the Twitch account you use with it. Muted mode really watches the stream.

## Credits

The drop miner is [Twitch Drops Miner](https://github.com/SimpliAj/twitchdropsminer) by SimpliAj, based on DevilXD's TwitchDropsMiner, used under the MIT licence. Loot Radar downloads it from its official GitHub releases; it isn't included in this repository.

## Licence

Loot Radar © 2026 solitary_samurai. All rights reserved. It's free to download and use for your own personal use; copying, changing, re-uploading or selling its code or artwork needs written permission. See [LICENSE](LICENSE). Want a friend to have it? Send them the link to this page.

## For maintainers: publishing an update

1. Make your changes.
2. Raise the number in `VERSION`: fixes and small tweaks `1.0.0` → `1.0.1`, a new feature → `1.1.0`, a big overhaul → `2.0.0`.
3. Add what changed to the top of `CHANGELOG.md`.
4. Commit and push to `main`, then publish a GitHub Release tagged `1.0.1`. Publishing it starts the **Build installer** workflow (`.github/workflows/release.yml`), which builds `LootRadarSetup.exe` and attaches it to the release a few minutes later.

Installed copies update once the release has its setup file; zip copies update from `main`. Everyone's Loot Radar checks every 6 hours. To build the installer on your own PC: `build\build.ps1` (see the top of that file). The update source is set by `UPDATE_REPO` at the top of `app/updates.py`. See [CHANGELOG.md](CHANGELOG.md) for the version history.
