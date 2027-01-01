# Changelog

All notable changes to Loot Radar. Versions follow `MAJOR.MINOR.PATCH`:

- **Patch** (1.0.0 → 1.0.1): fixes and small tweaks. Most updates.
- **Minor** (1.0.x → 1.1.0): a new feature.
- **Major** (1.x → 2.0.0): a big overhaul.

## 3.0.1 (2027-01-01)

Some free games were hidden under "Already yours" while you didn't have them. That's fixed.

- **Only the store that gives it away counts.** Free on Epic? Then a game is "Already yours" only when you have it on Epic. Having it on Steam, or anywhere else, no longer hides it.
- **Game Pass games aren't yours.** GOG Galaxy lists every Xbox game you ever started as if you own it, also when your Game Pass ended. Loot Radar doesn't count those any more, and the same goes for EA Play. On Drops they now say "Played on Xbox".
- **Did it hide one from you?** It's back at the top of Loot → Free games, and you get the alert you missed, once (if your alerts include that game).
- Free weekends on Steam follow the same rule: they're only left out when you have the game on Steam.

## 3.0.0 (2027-01-01)

Loot Radar has a new look and a new layout. Everything you could do is still there, and your settings, games and reminders stay as they are.

**Where things are now**

| It was | It's now |
|---|---|
| Overview | **Drops** → Overview |
| Browse drops, Library | **Drops** → Browse, and **Drops** → My games |
| Alerts → Free games, and Deals | **Loot** |
| Alerts → News | **Discover**: trailers, the Release radar and Steam news for your games |
| (new) | **Home**: today's best of everything |

- **New: Home.** What's free, what's cheaper on your wishlist, what's coming out, the new trailers and your drops. You can search any game's price there too.
- **New: Set my price.** Loot → Deals: type what you want to pay for a game, and you get one alert when Steam or a key shop goes that low. It replaces "Alert me". Games you marked before keep their alert for every sale until you set a price or press Stop.
- **New: Good price?** Says how today's price compares with the lowest it has ever been. Needs the free GG.deals key.
- **New: In-game extras.** Free skins, packs and beta keys for games you have, with their own heading on Loot. Pop-ups are off until you turn them on in Settings → Alerts.
- **New: the next big Steam sales**, with their dates, so you know when waiting is worth it.
- **The menu stays on screen**, with the status of Steam, Discord, the miner and muted mode. Long pages have a **Top** button.
- **Clearer settings.** Every part says how it's set before you open it. The setup guide now starts with what each page is for.
- **New: K.U.R.A. on Home**, on the PC. Open our game library app from there, or get it if you don't have it yet.
- **Games that are out now always have a button**: Compare prices, or the store you play on.
- **New: an archive for last year's trailers.** From 1 February, the Trailers page starts with this year's shows. Last year's stay together at the bottom of the show menu until the next 1 February.
- **New: games you claim move to "Already yours" by themselves.** After you press Claim, Loot Radar watches your Epic, GOG or Steam library and moves the game as soon as it's there. This needs Epic's new launcher, GOG Galaxy, or Steam connected in Settings. For other stores, press **Got it**.
- **New: your whole Epic library counts**, not only installed games, with Epic's new launcher.
- **Fixed: scanning a big library could take half a minute** and hold up the rest of Loot Radar. Now it takes less than a second.
- **Pre-orders are easier to spot.** When they're open, the trailer or Release radar card has a big **Compare prices** button.
- **Fixed: after an update, the trailers and the Release radar could show the older lists for up to 6 hours.** Now they're fetched as soon as the new version starts.
- **Fixed: prices in rand** could show as "38.70 R". Now they always look like Steam's: R 38.70.

## 2.11.0 (2026-12-30)

- **New: store buttons** under the trailers and on the Release radar. **Wishlist on Steam** opens the game's page on Steam.
- **Compare prices:** Steam isn't always the cheapest. For a game that's out, or that you can pre-order, this looks it up on the Deals page: Steam's price and, with a GG.deals key, the key shops.
- **Every platform is a link:** press PC, PlayStation, Xbox or Nintendo on a card to open that store. If a console game's own page isn't known, you get the store's search for that game.
- **The button follows what you play on**, chosen on the Release radar.
- **See what's on your wishlist:** a game on your Steam wishlist gets a tick, also right after you add it, and the Deals page checks its prices straight away. For that, Steam has to be connected and your wishlist visible.
- **Fixed: a Steam price could now and then show in another country's currency** on the Deals page.

## 2.10.0 (2026-12-30)

- **New: Steam's free weekends**, on Alerts → Free games. Games you can play for free for a few days have their own block, **Play free this weekend**, with the time it ends. They're never mixed with the games you can keep, and games you already have are left out.
- **One alert:** each game once, and all new ones in one Windows pop-up. Discord is optional: **Settings → Alerts → Free weekends**.
- **Free stickers in the Steam Winter Sale:** Alerts → News now says how to get them.
- **Steam Next Fest** is on the list of game events: 14 to 21 June 2027. Steam cancelled the one in February.

## 2.9.1 (2026-12-29)

- **Trailers: a new "Only" button** next to the platforms. Choose Nintendo and press **Only** to see just the games that aren't announced for anything else. It works the same for PC, PlayStation and Xbox. With **All platforms**, it shows every game that's on just one platform.

## 2.9.0 (2026-12-29)

- **New: Release radar**, on Alerts → News. Press **Remind me** on a trailer, or search for a game that's still to come, and Loot Radar tells you once, on the day it's out.
- **Your games by date:** the soonest first, with the days left. Games with only a rough date, like "2027", wait at the bottom until there's a real day.
- **Pick what you play on.** With only PC chosen, you don't get an alert when a game comes out on PlayStation first.
- **Dates that move:** the card shows the new date and what it was before.
- Alerts are a Windows pop-up. Discord is optional: **Settings → Alerts → Releases**.
- What you search for and wait for stays on your PC.

## 2.8.2 (2026-12-29)

- **Clearer trailer list.** **Still to come** and **Already out** are now big titles in the middle, with more space between the two groups.

## 2.8.1 (2026-12-29)

- **Fixed: free games that stayed on the list after the offer ended.** Epic's own free games now leave the list the moment Epic's offer ends.
- **Epic's next free game shows up sooner:** Loot Radar looks again about 5 minutes after an offer ends, instead of up to 3 hours later.
- **Offers that stop early**, in any store, leave the list about 10 minutes after Loot Radar first misses them. If many disappear at once, it waits 3 hours, because then it's usually the source that has a problem.
- **Clearer News page.** **Trailers** and **My games** are now two big buttons in the middle, so it's easy to see where the new posts are. The gold highlight glides from one to the other.
- **Game events** (Steam sales and big shows) are one slim row now. An event that's on now is gold and opens its page. Events still to come are greyed out and can't be clicked.
- **Better-looking trailers.** Games that are also on PC, PlayStation or Xbox now show their normal trailer instead of the Nintendo Switch version, when there is one. Games only on Nintendo keep theirs.

## 2.8.0 (2026-12-28)

- **Feedback button** at the top of the page (on your phone: in Settings). Found a bug or have an idea? Write it down and press **Send**. It sends only what you fill in, your Loot Radar version and a random number for your copy. Your email address is needed to answer you and to keep spam out. You can send 3 messages a day.
- **Loot Radar tells you when Twitch drops your game links.** That can happen after you change your Twitch password: every game suddenly says "Link account". Now you get one pop-up, and the Overview shows which games to link again first and which can wait. Switch the pop-up off in Settings → Alerts → **Twitch sign-in and links**.
- **Check again** now says which games are linked and how many are still to go.
- **Fixed: drops that are only a Twitch badge or emote** said "Link account". They don't need a game account.

## 2.7.1 (2026-12-28)

- **Loot Radar notices when Twitch signs the miner out.** That can happen when you turn on two-factor or change your password. The miner kept saying "Signed in" while it could no longer mine or see new account links. Now you get one pop-up, and a warning on the Overview with a **Sign in again** button. Switch the pop-up off in Settings → Alerts → **Twitch sign-in**.
- **Fixed: the Twitch sign-in window closed by itself** with "Twitch didn't accept that login". It now shows Twitch's sign-in page. **Switch Twitch account** also lets you choose another account.
- **Check again** next to **Link account**: just linked a game account? Loot Radar asks Twitch right away instead of within half an hour.

## 2.7.0 (2026-12-28)

- **Watch the new trailers from the big game shows** in Alerts → **News**: The Game Awards, Summer Game Fest, gamescom Opening Night Live, Nintendo Direct, State of Play and the Xbox shows, for games on every platform. Pick a show or a platform. Games that aren't out yet come first, the most wanted at the top. Trailers play inside Loot Radar, on your phone too. Rather use your own YouTube account (Premium, or trailers with an age limit)? Settings → Alerts → **Play trailers** → **On YouTube, in my browser**.
- **Coming up:** the next big game shows and Steam sales, with one pop-up on the day. Switch it off in Settings → Alerts → **Game events**.
- **Steam news about your own games** moved to the **My games** button on the same page.
- Shows and trailers come from [IGDB.com](https://www.igdb.com/) and play from YouTube.

## 2.6.3 (2026-12-28)

- **Steam and Epic pages open in their own app** if it's installed, otherwise in your browser. This now works for claiming free games too. Prefer the browser? Settings → Alerts → **Open Steam and Epic pages in**. Your phone keeps normal web links.
- **Fixed: "Claim on Steam" that led to another site.** Some giveaways are a Steam key from a site such as Alienware Arena, where you need an account and sometimes points. They now have their own part, **Keys from other sites**, which says what you need. There are no pop-ups about them.
- **Fixed: games that are free only in Epic's phone app** now say "Epic mobile".

## 2.6.2 (2026-12-28)

- **More scores on free games**, now also from [IGDB.com](https://www.igdb.com/): players and critics.
- **A fairer players' score.** Every rating counts equally, so a handful of ratings on one site can't outweigh thousands on another. Scores based on 0 ratings are left out.

## 2.6.1 (2026-12-28)

- **Clearer scores on free games.** Each game has a small **Scores** box with one number for players and one for critics, each the average of the sites that have a score. Point at it or tap it to see which site says what, and how many reviews that's based on.
- **Fixed: missing pictures on newer games**, on free games and Steam news. A game that has no picture anywhere gets a banner with its name.

## 2.6.0 (2026-12-28)

- **New Alerts page** (in Activity's place) with three separate tabs: free games, deals and Steam news.
- **Free games** from Epic, GOG, Steam, itch.io, IndieGala and more, found through [GamerPower.com](https://www.gamerpower.com/) and the Epic store. Every one is listed, and you can pick a store or show only the well-rated ones. Games you already have move to the bottom by themselves (your whole Steam library, GOG Galaxy with the stores linked to it, and anything installed). For the rest, press **Got it**.
- **Scores next to each free game:** what players say on Steam, and what critics say on Metacritic where there's a score.
- **Windows pop-ups** for new free games and deals, and a reminder when a well-rated free game you haven't claimed is about to end. Click one to open it in Loot Radar. Quiet hours are optional.
- **You choose what tells you what:** Settings → Alerts has a box for each kind of alert, on the Alerts page, in Windows and in Discord.
- **Deal alerts are only for games you mark** with **Alert me** on the Deals page, not your whole wishlist any more, also in Discord. Games you added by hand start out marked.
- **Deals page:** sort by newest deals, biggest discount or name.
- **Fixed: the same deal kept coming back.** You now get one alert per sale. It only alerts again when the price drops at least 10% further or a new sale starts.
- **Discord is an extra now.** The setup guide no longer asks for it and nothing reminds you about it. If you connected it, it keeps working.
- **System logs** (Settings) is where the technical messages went, with a "Problems only" button.
- **Open Steam pages in the Steam app** instead of your browser, if you like (Settings → Alerts).

## 2.5.2 (2026-12-28)

- **Browse Drops has a "Not added" filter**, next to Added: every game with drops that you haven't picked yet.
- **New Year no longer has specks falling behind the page.** They looked like the Christmas snow in another colour. The page now keeps its normal background, and the fireworks stay in the banner.

## 2.5.1 (2026-12-28)

A new look. Everything works as before and nothing has moved.

- **Black, bone white and gold** instead of blue and lime, in the dashboard, the window's title bar, the phone's PIN page and the installer. Small grey text is easier to read.
- **New icon:** a gold radar that has found a koban, an old Japanese gold coin.
- **New page icons** in the menu, on the PC and the phone.
- **New pictures on the four Overview cards, and they show something:**
  - Drops claimed: a glittering stack of coins. A new coin lands on it when a drop is claimed.
  - Drops in progress: a sweeping radar, in a ring that fills one mark per drop, up to twelve.
  - Live campaigns: a bonsai with a lit lantern for each live campaign, up to eight.
  - Watch time left: a zodiac clock that winds back as the time runs down. One turn is an hour.
- **The tray icon shows what's going on:** idle, a sweeping radar during a check, a found drop (until you open Loot Radar), or an error when a check fails or the miner keeps crashing. It's also sharper.
- **New Year has a new banner:** a neon city on the water, with fireworks around the year in neon numbers. It stays up all of January, and you can see it any time in Settings → Preferences → Seasonal look.
- The Christmas, Easter and Halloween looks stay.
- If Windows is set to show fewer animations, the cards stay still.

## 2.5.0 (2026-12-22)

- **Search any game on the Deals page.** The box at the top of Game Deals now searches the Steam store by name. Type a name and press **Search** (or Enter) to see up to 10 matching games with:
  - the Steam price and discount, in your own currency;
  - the cheapest key-shop price, its lowest ever and an estimate in rand (with a GG.deals key);
  - a **+ Watch** button that adds the game to your deals list, so it's checked every 6 hours and pinged when it's a good deal.

  Games already on your wishlist or added by you say so. Pasting a Steam store link still works, and finds that one game. **Close** hides the results. It works on your phone too.
- **Every edition, with its own price.** A game sold in more than one edition (Standard, Deluxe, Eclipse Edition…) now shows **"2 editions ▾"** under its name, in search results and on your deals list. Open it to see each edition's Steam price and discount, its key-shop price where GG.deals has one, and a link to that edition on Steam. Loot Radar remembers which games you left open.
- **Add-ons are kept apart.** In search results, DLC and other extra content are listed under **Add-ons and extras**, with the game they belong to, so they aren't mistaken for the full game.
- **"On sale" counts every edition.** A game shows under On sale when any of its editions is discounted. Discord pings still follow the game's main price, as before.
- Editions are looked up once per regular deals check (every 6 hours). A very big wishlist takes turns, 80 games per check. Search only finds games sold on Steam, and the same search within 10 minutes is answered instantly.

## 2.4.0 (2026-12-13)

- **Loot Radar has its own font.** "Loot Radar Display" was drawn just for Loot Radar: wide, geometric capitals with a sharp angled cut. It's used for the logo name, page titles, card headings (now with a glowing lime accent line), the big numbers and the countdown. Small text stays in the easy-to-read font as before.
- **New Year look (all of January).** A big banner above Loot Overview:
  - "Happy New Year" with the year in shining gold, and the message "Wishing you a new year filled with new games, bigger adventures and endless victories";
  - rockets that rise and burst over a city, sweeping searchlights, falling confetti, and two champagne glasses clinking;
  - gold accents and gold glitter.
  The × on the banner hides it until next New Year.
- **Each season keeps to its own month.** Halloween runs 1–31 October and Christmas 1–31 December (it used to run into January). Easter still runs from Palm Sunday to the Sunday after Easter.

## 2.3.0 (2026-12-13)

- **Seasonal looks.** The dashboard dresses up for the time of year by itself, every year, with no update needed:

  | Look | When | What changes |
  |---|---|---|
  | Christmas | 1 December to 6 January | Fairy lights under the menu, pine branches, a present that opens with a golden glow, a wreath turning around a candle, a gold star, a snow globe, candy-cane progress bar, falling snow |
  | Halloween | 1 October to 1 November | Moon and haunted house with bats, a chained chest, a purple portal with a skull, a jack-o'-lantern, a graveyard hourglass, orange accents, rising embers |
  | Easter | Palm Sunday to the Sunday after Easter | Sunrise over three crosses, a golden chest with lilies, a crown of thorns around a glowing cross, an open Bible in rays of light, a golden hourglass, purple and gold accents, rising light |

  Outside those dates everything looks as before.
- **Settings → Preferences → Seasonal look:** keep it automatic, turn it off, or keep one look on all year. The Preview links there show a look without saving anything.
- The decorations never cover text, pause while the window is hidden, and stand still when Windows' "Show animations" is off.

## 2.2.0 (2026-12-13)

- **The drop miner looks after itself.** If the miner stops by itself, Loot Radar now notices within about a minute and:
  - reads the miner's own log to say why it stopped (shown in Activity);
  - sets aside damaged files in the miner's data folder. A power cut can fill one with junk, and the miner then crashes every time it reads it. That's what stopped it on 12 December: its drop history file was damaged, so it crashed each time it claimed a drop. Where the miner keeps a backup copy (its Twitch login does), that copy is put back, so you stay logged in;
  - starts the miner again.
  A miner that is running but hasn't answered for 10 minutes is restarted too.
- **Muted mode stands in when the miner keeps crashing.** After 3 crashes within 30 minutes, Loot Radar stops restarting it and lets muted mode watch your miner games, pings Discord, and shows a banner. It tries the miner again every 30 minutes. Once the miner has run fine for 15 minutes, it takes over again and Discord gets an all-clear. Drops earned in muted mode can be claimed in your Twitch inventory, or the miner claims them once it's back.
- A miner you stop yourself (the Stop button, or closing it from its tray icon) stays stopped. You can switch all of this off in Settings → Preferences.

## 2.1.7 (2026-12-12)

- **Quiet restart, properly.** After `state.json` had to start over (2.1.6), the first check could run while the drop miner was still loading its campaigns. Loot Radar saw an empty list, thought it was done, and then pinged Discord about campaigns that were already running. It now stays quiet until the miner has actually listed its campaigns.

## 2.1.6 (2026-12-12)

- **Loot Radar starts again after a power cut.** A power cut while Loot Radar was saving could leave `state.json` and its backup full of zeros or junk, and Loot Radar then crashed at start ("'utf-8' codec can't decode byte…"). Now it sets the damaged file aside (`state.damaged-….json`) and starts that file over. Your settings, games and mining order live in `config.json` and aren't affected. The activity log and Completed drops start over, and a note in the activity log says so.
- **No repeat pings after starting over.** The first check after that notes the drop campaigns and deals that are already running without pinging Discord about them again. New ones after that ping as usual.
- **Saves survive power cuts.** Each save is now written all the way to the disk before it replaces the old copy, so a power cut leaves either the old or the new file, never junk.

## 2.1.5 (2026-12-05)

- **Long streamer lists fold away.** When a campaign only counts on more than 3 streamers, the line under the game now says "Only counts on 112 specific streamers…" instead of naming them all, so the row stays its normal size. Open the game and click **Streamers it counts on (112) ▾** to see the full list (and click again to hide it); streamers who are live with another game are listed first and marked. With 3 or fewer streamers, their names show as before.

## 2.1.4 (2026-12-01)

- **Channel-only drops say so correctly.** Some campaigns only count on a few streamers (like Once Human's "S5 with Datto and Leopard"). Loot Radar matched those streamers to a game by what they last played, so when they'd last played something else, it counted other people's streams of the game and said "Live streams found; the miner should start on it within a few minutes", which never happened. Now it also recognises the streamers named in the campaign's name, and says **Channels offline: Only counts on Datto or Leopard, both offline (last live …)**. If one of them is live with another game, it says that too.

## 2.1.3 (2026-11-17)

Safety and reliability fixes from a code review.

- **Your settings can't be wiped by a hiccup any more.** If Windows, OneDrive or antivirus briefly blocked `config.json`, or the file got damaged, Loot Radar could carry on with blank settings and save them over your real ones. Now it waits and retries, or uses the previous copy (`config.json.bak`, kept on every save), and never saves blank settings over yours. A damaged file is kept aside as `config.damaged-….json`.
- **Changes you make are no longer undone by background checks.** The daily Steam library refresh could undo a game or settings change made while it ran, and **Clear all** on completed drops could be undone by a check that was running at the same time.
- **Phone PIN lockout really locks.** Many PIN guesses sent at once could get past the "5 wrong tries, then wait 10 minutes" rule.
- **A miner you stopped stays stopped** after an automatic miner update (it used to start again by itself). Pressing Install/Update yourself still starts it.
- **No second Loot Radar** when the miner is stuck and you open Loot Radar again. Before, it could start a second copy (double Discord pings, two tray icons) or stop the running one.
- **Old Steam news isn't sent late.** When a game posted more than 3 news items between checks, the older ones arrived on Discord hours later as "new".
- **Zip-copy updates are all-or-nothing.** If a file is locked halfway, the update is undone and the old version keeps working, instead of a mix of old and new files. Leftover old program files are removed.
- **Less background work.** The dashboard stops refreshing while its window is hidden in the tray, and checks the list of running programs once per refresh instead of three times.
- **Stricter Discord link check.** Only real `https://discord.com/api/webhooks/…` links are accepted, and the test message is never sent anywhere else.

## 2.1.2 (2026-11-17)

- **Share Loot Radar.** Settings → Updates now has the download link to send a friend (github.com/Winyshadow/loot-radar/releases/latest, which always opens the newest version) with a **Copy link** button.

## 2.1.1 (2026-11-16)

- **Fake key-shop prices are filtered out.** Some resellers list games that aren't out yet at a made-up price (about $105, the same on several games). GG.deals passed these on as the cheapest key and the "lowest ever", so Loot Radar showed them and could ping them. Now a key-shop price is hidden and never pinged when it's far above the official store price (more than 1.5×), or when there's no official price yet and it's above any normal launch price (about $80). The Deals page shows **Hidden: looks fake** there; hover it to see the listing and why.
- **"Lowest ever" needs a real price to compare with.** A key for a game no store sells yet no longer counts as "lowest ever" and isn't pinged. Pre-orders that do have an official price (like Fable) still work as before.

## 2.1.0 (2026-11-16)

- **Completed drops, sorted by game.** Instead of one long grid, Completed drops now shows one row per game: its picture, how many rewards you've collected, and the latest one with how long ago. The game with the newest drop is always at the top, so the order follows your latest drops. Click a game to see its rewards (newest first) as the same tiles as before; click again to close it. Loot Radar remembers which games you left open, and **Expand all / Collapse all** opens or closes them all. Clearing works as before.

## 2.0.4 (2026-11-16)

- **Deals cope with a connection hiccup.** If Steam can't be reached for your wishlist, Loot Radar now tries again a few seconds later, keeps showing the games from the last check that worked (instead of an empty list), and says it was a connection problem (it used to blame your Steam privacy settings). It tries again by itself every 30 minutes, and whenever you open the Deals page (on the PC or your phone), instead of waiting 6 hours or for "Check deals now".
- A failed check no longer forgets the last known prices, so a later check doesn't ping Discord about deals it already told you about.

## 2.0.3 (2026-11-12)

- **No more "update available" right after updating.** The installed app kept showing the update it had just installed (until its next check, up to 6 hours later). It now knows straight away that it's up to date.
- **Update files are cleaned up.** Each update downloads a setup file of about 20 MB to Windows' temp folder; Loot Radar now deletes them once the update has finished (including ones left over from earlier updates).

## 2.0.2 (2026-11-12)

- **Uses your whole screen.** The lists on Browse drops and Library, and the Activity log, now reach down to the bottom of the window instead of stopping at a fixed height, so a big monitor shows many more rows at once (and resizing the window resizes them). On wide screens the pages also get wider, up to 1600 pixels of content. Small windows and phones work as before.

## 2.0.1 (2026-11-12)

- **The Loot Radar window now feels like one app.** The title bar has the same colour as the menu bar, so they read as one band. The page fills the window edge to edge (no more rounded card with a gap around it), the menu stays put at the top while only the page below it scrolls, and the scrollbar is slim and in Loot Radar's colours. (Windows 11 colours the title bar; Windows 10 keeps its dark one.) In the browser, the dashboard looks the same as before.

## 2.0.0 (2026-11-12)

- **Loot Radar is now a normal Windows app.** Download **LootRadarSetup.exe** from the release, click through the installer (no admin rights needed) and that's it: no Python, no START.bat. It goes in the Start menu and the Windows apps list, can put a shortcut on your desktop and start with Windows, and uninstalls like any program (it asks whether to keep your settings).
- **Its own window.** The dashboard opens in a Loot Radar window instead of a browser tab. Closing it keeps Loot Radar collecting drops in the tray; double-click the tray icon, or start it again, to bring the window back. Prefer the browser? Settings → Preferences → "Open the dashboard in my browser instead".
- **Updates install themselves.** "Update Loot Radar" downloads the new setup, installs it quietly and opens the new version. Your settings live in their own folder (`%LOCALAPPDATA%\Loot Radar`), so updates and reinstalls never touch them.
- **Using the zip with START.bat?** It keeps working and updating as before. When you're ready: **Settings → Updates → Switch to the installer version**. It copies your settings, games and the drop miner over, opens the installer, and tells you afterwards that the old folder can go.
- The phone-access firewall tips now name the right program (Loot Radar or Python).

## 1.8.0 (2026-11-12)

- New **setup guide**: the first time Loot Radar starts, a step-by-step window walks you through everything, one step at a time: welcome, drop miner (install and Twitch login, with live progress), Steam, Discord, linking your game accounts, extras (start with Windows, game deals, phone access) and picking your games. Optional steps have a **Skip** button, **Back** goes back, and **Finish later** closes it. If you close the page halfway, it carries on where you left off.
- Already set up? You won't see it. You can open it any time from **Settings → Setup → Run the setup guide again**.

## 1.7.3 (2026-11-12)

- Safer: other websites open in your browser can no longer talk to Loot Radar. Before, a malicious page could in theory have sent it commands (like changing your Discord link). Now only Loot Radar's own dashboard, and your phone with its PIN, are accepted. Nothing changes in how you use it.
- Added a licence: Loot Radar is free for personal use, all rights reserved. See the LICENSE file and the line under Settings → Updates.

## 1.7.2 (2026-11-12)

- Tidier Deals page: the **Best official store** column is gone, so it's just **Steam** and the **Key shop**. Steam's own rand price already covers official stores, and the dollar price next to it mostly added clutter. Discord no longer pings for official-store lowest prices either; Steam sales and key-shop lowest prices still ping.
- The key-shop price is calmer too: the "key shop" and "DRM?" tags are gone, and "lowest ever" only shows when the price isn't at its lowest (the **Lowest ever** tag covers that). One line underneath says **⚠️ Check DRM · region · account/key**; hover it for what to check.
- The tips box at the top and the Discord pings list the same three checks in the same order.

## 1.7.1 (2026-11-12)

- Key-shop prices on the Deals page now have a **DRM?** marker. GG.deals doesn't say which platform the cheapest key is for, and it's sometimes an Xbox or other non-Steam key, so check it says Steam before buying. Hover the marker for the explanation.
- The key-shop tips box now lists three checks: Steam key, game key (not an account), and region. Discord deal pings say the same.

## 1.7.0 (2026-11-12)

- **Why isn't it mining?** When a running drop isn't being mined, Loot Radar now says why, under the game in Running drops and in the Now mining card. For example: "Only counts on Warframe or WarframeInternational, both offline (last live 10 h ago)", "Nobody is streaming it with drops on right now", or "Waiting its turn after Apex Legends". The status tag says the same in short: Channels offline, No live stream, Queued, Starting or Mining now.
- You don't have to do anything: the miner already skips a game with no live stream and mines the next one that has one, and it starts by itself the moment a channel goes live.
- New **Twitch button** on every game in Running drops opens its drop campaign on Twitch. Open a game to see **Campaign on Twitch** and links to the channels it counts on (or all of the game's streams).
- The **games waiting for a campaign** are now a tidy A to Z list that folds away under one line ("27 games waiting for a campaign"). Click to open it; it remembers.
- On a phone, a game's buttons now sit on their own line, so the name has room.

## 1.6.6 (2026-11-11)

- Fixed **Completed drops** showing a drop you never got. The drop miner can briefly think a drop is claimed when its own minute count runs ahead of Twitch's, then finds out when it reloads your progress from Twitch (for example 479 of 480 minutes when the campaign ended). Loot Radar now re-checks the Completed list every few minutes and takes off any drop the miner says isn't claimed, lowers the "rewards" count to match, and notes it in Activity.

## 1.6.5 (2026-11-11)

- Fixed muted mode piling up blank tabs in Brave. Brave reopens last time's tabs when it starts, so every start added another blank tab. Loot Radar's window now always opens with just one tab.
- When no stream for the game has drops on right now, the window no longer sits on a blank page. It says it's **waiting for a live drops stream**, that Loot Radar checks again every 10 minutes and opens one by itself, and that you can minimise the window.

## 1.6.4 (2026-11-11)

- GG.deals prices (best official store and key shop) now also show an **estimate in your own currency**, like "$12.49 ≈ R 206", including the "lowest ever" prices and the Discord deal pings. Handy for comparing with the Steam price in rand.
- It uses the latest exchange rate (from Exchange Rate API, with the European Central Bank's rates as a backup), updated every 6 hours. The Deals page shows the rate it used and its date. If you're offline, it uses the last rate it got.
- Settings → Game deals → **Show GG.deals prices in my currency too**: Automatic (your Steam currency, rand for South Africa), pick another currency, or Don't convert.
- It's a guide: the shop's own price and your bank's fees decide what you really pay.

## 1.6.3 (2026-11-11)

- Muted mode and the miner's Twitch sign-in now open in **your default browser** (Brave, Chrome, Edge or Vivaldi) instead of always Edge. If your default is something else (like Firefox), it still uses Edge.
- It's still Loot Radar's own window with its own profile, kept apart from your everyday browser, so Loot Radar can mute it, set the lowest quality and switch streams. The first time it opens in a new browser, sign in to Twitch there once; it remembers you after that.

## 1.6.2 (2026-11-11)

- **Tidier Settings.** Everything is now in five sections you open and close with a click: **Updates**, **Setup** (drop miner, Steam, Discord), **Game deals**, **Phone access** and **Preferences**. Each header shows its status, so you can see what's done without opening it: "Up to date", "Miner ✓ · Steam ✓ · Discord ✓", "On · 16 on sale", "On" / "Off".
- Sections open by themselves when they need you: **Setup** while the drop miner isn't set up, and **Updates** (moved to the top, with a bright "Update available" chip and glow) when a new version is out. Otherwise they stay the way you left them.
- "Start the built-in miner" and "Ping me about drops for games I have" moved to Preferences, next to "Start with Windows".
- Fixed the bottom of the "g" in page titles (like "Settings") being cut off.

## 1.6.1 (2026-11-11)

- Key-shop warnings now also say to buy a **game key** ("Steam Key" / "CD Key"), not an **account** or "gift": accounts aren't yours and can be taken back. GG.deals only shares the cheapest key-shop price (not what kind of offer it is), so the warning shows on every key-shop price, on the Deals page and in Discord pings.
- Green Man Gaming is now named among the safe official stores.

## 1.6.0 (2026-11-11)

- New **Game Deals**: Loot Radar now finds cheap games as well as free loot.
  - Reads your **Steam wishlist** (it must be visible: Steam privacy → Game details: Public), or paste Steam store links to add games by hand.
  - Checks every 6 hours (or **Check deals now**): the **Steam** price in your own currency, plus, with a free **GG.deals** key, the cheapest **official store** and the cheapest **key shop** across dozens of shops, with their all-time lows. Prices by GG.deals.
  - New **Deals** tab: cover, Steam price (−% and the old price struck through), best official store, key shop, "Lowest ever" badges, links to Steam and to every price on GG.deals. Filters: All · On sale · Lowest ever. Upcoming games show "Not out yet".
  - **Discord pings** for deals: when Steam has a game at least 50% off (you choose the %), or a game drops to its lowest price ever. Goes to its own deals channel if you add one. The same deal is never pinged twice; a further drop pings again.
  - **Key shops** (G2A, Kinguin, Eneba…) are shown separately and can be switched off. Each key-shop price reminds you to check the key's region: GLOBAL or ROW keys work in South Africa, region-locked EU/US/UK/Asia/RU keys may not.
  - GG.deals has no South Africa region, so its prices show in US dollars (or EUR/GBP if you pick that region). Steam prices stay in rand.
  - Settings → **Game deals**: on/off, GG.deals key, deals Discord channel, minimum %, region, key shops, **Send test ping**. Your phone sees deals but never the key or the channel link.

## 1.5.2 (2026-11-10)

- The bottom dock stands out more: a glowing lime border, a darker background, and a short lime pulse when it slides in, so it no longer blends into the page behind it. (No pulse on phones, where it's the always-on tab bar, or if Windows is set to reduce animations.)

## 1.5.1 (2026-11-10)

- Phone access now has an **Away from home (Tailscale) checklist** that checks your PC and shows ✓ or ✗ for each step, with the fix next to anything missing: Tailscale installed, signed in on this PC (and its 100.x address), your phone found on your Tailscale, and Windows Firewall letting your phone in. A short note explains what Tailscale does. Press **Check again** after fixing something.
- The firewall check catches a common snag: Python allowed on "Public" networks only, while Tailscale counts as "Private". It only reads the firewall settings and never changes them.
- When everything is ✓, **Show the Tailscale QR code** switches the QR code to the address that works at home and away.

## 1.5.0 (2026-11-10)

- New **bottom dock**: when you scroll down and the top menu goes out of view, the same menu slides up at the bottom of the window (Overview, Browse, Library, Activity, Settings), with one status chip ("All OK" or "1 issue"). Scroll back up and it slides away. You never lose the menu again.
- New **Phone access** (Settings): check your drops on your phone.
  - Tick **Let my phone connect**, scan the QR code with your phone's camera, and you're in. Or open the address shown and type the 6-digit PIN.
  - Works on home Wi-Fi. With **Tailscale** (free) on the PC and the phone, it also works from anywhere, without opening anything to the internet. Settings shows the Tailscale address when it finds one.
  - "Add to Home Screen" on the phone makes it open like an app, with a tab bar at the bottom.
  - Safe by default: it's off until you switch it on, it uses its own separate port (5578), every phone needs the PIN, and 5 wrong PINs lock that device out for 10 minutes. The phone never receives your Steam key, Discord link or passwords, and can't change them, log the miner in, or change phone access. **New PIN** signs every phone out.
  - Windows may ask once whether Python may use the network: allow it on Private networks.

## 1.4.3 (2026-11-10)

- Clearer Steam setup steps: after clicking **Register** on Steam's API key page, you have to approve the request in the **Steam app on your phone** (🔔 notifications). This is now its own highlighted step. It also says to click Register only once, because every extra click sends another request (if there are several, approve the newest).

## 1.4.2 (2026-11-10)

- New warning on the Overview when a game you want mined has a live campaign but its game account isn't linked on Twitch: "⚠️ 1 game can't mine yet". Twitch doesn't count watch time for those, so the miner skips them. Each game gets a **Link** button that opens its account-linking page, and mining starts by itself a few minutes after you link.
- In Running drops, those games now say "skipped until you link your account", and their drops say "Waiting for account link" instead of "Up next".

## 1.4.1 (2026-11-10)

- The Drop miner card in Settings now shows whether the miner is signed in to Twitch, and with which account ("Signed in · Twitch account: yourname"), so you never need to open the miner to check. If it's not signed in, it says so and points to the login button.
- Once you're signed in, the login button reads **Switch Twitch account**. Hovering the Miner dot at the top also shows the account.

## 1.4.0 (2026-11-10)

- Fixed: a fresh setup with no games picked yet (no Steam connected, nothing added) didn't mine at all, even with the miner logged in. Until you pick games, the miner now mines any drop your linked accounts can get. As soon as you set a game to Auto-mine or Muted, it goes back to mining only the games you picked.
- Setup is clearer. The drop miner is now step 1 and marked **Required**. Steam and Discord are marked **Optional**, with a short note on what each one adds.
- New **Skip Steam for now** and **Skip Discord for now** tick boxes. Ticking one hides its setup reminder (and the "!" on Settings); untick any time to bring it back.
- The Overview's reminder now says to start with the drop miner, and turns into a soft "Optional extras" note once the miner works.

## 1.3.0 (2026-11-09)

- New: **Streamers** button on every sub-only drop. It lists the channels streaming that game live with drops on, most viewers first, with their stream title. Each one has **Watch** and **Subscribe** links (Subscribe opens Twitch's subscribe page for that streamer), so you can pick who to sub to for the drop.
- Shows the top 12 streamers, with "Show all" for the rest. There are also links to the drop's campaign page on Twitch (which lists the channels taking part) and to all of the game's streams.

## 1.2.0 (2026-11-09)

- Drops that need a paid sub to a streamer no longer hold up the mining queue. Watching never earns them, so they're left out of the mining order, "Sort by ending soonest", muted mode and the miner's game list. A game whose only live drops need a sub comes off the miner's list until it has a drop you can earn by watching.
- New **Sub-only drops** panel on the Overview, under Running drops. It lists every sub drop for your games, how many subs it needs and when it ends, so you can still see them.
- Running drops now shows only drops you can earn by watching. A campaign that mixes both (like Legion TD 2) shows its watch drops there and notes how many sub drops it has.
- Browse drops marks campaigns where every drop needs a sub with a "Sub only" tag.

## 1.1.0 (2026-11-09)

- New: **Start Loot Radar when I sign in to Windows** tick box (Settings → Preferences). Loot Radar then starts quietly in the system tray when you sign in, without opening the dashboard. It's saved as soon as you tick it, needs no admin rights, and shows up in Windows' Startup apps list as "Loot Radar".
- If you switch it off in Windows' Startup apps list, the tick box shows that. Ticking it again in Loot Radar switches it back on.
- If you move the Loot Radar folder, the startup entry follows it the next time Loot Radar starts.

## 1.0.1 (2026-11-09)

- Fixed first-time setup failing on PCs that only have Python 3.15 ("Failed building wheel for aiohttp" / "Microsoft Visual C++ 14.0 or greater is required"). START.bat now uses Python 3.10 to 3.14 and, if none is installed, offers to install Python 3.12 next to your other Python.
- If an earlier setup was built with a Python that's too new, START.bat rebuilds it automatically.

## 1.0.0 (2026-11-08)

First public release.

- Steam library with hours played, plus a PC scan for games installed with Epic, EA app, Battle.net, Ubisoft Connect, Xbox, Rockstar, Riot and GOG (no logins).
- Browse every Twitch drop campaign and add any game, Steam or not.
- Discord alerts for new drop campaigns, official Steam news, and drops for games you have but haven't set up.
- Built-in drop miner (Twitch Drops Miner), installed and updated from its official GitHub with one click; Twitch sign-in handled by Loot Radar.
- Muted-stream mode that really watches a live drops stream, muted and at the lowest quality.
- Overview with totals, a live "Now mining" card (countdown, channel, channel points), collapsible running drops and a clearable completed-drops list.
- Mining order: sorted by ending soonest at first, then drag or use arrows to reorder; "Sort by ending soonest" and "Keep sorted" options.
- Memory guard for the miner, system tray icon (no console window), and one-click self-updates from GitHub.
